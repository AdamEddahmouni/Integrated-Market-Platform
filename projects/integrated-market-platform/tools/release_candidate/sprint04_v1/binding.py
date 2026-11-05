"""Operational binding, shared by the staged deploy and resume entrypoints.

All paths must be contained in an explicitly marked disposable root. The offline machine
implements the service-control boundary; all release decisions, database reconstruction,
file installation, rollback, source identity and journal transitions use the existing tools.
This version is deliberately incapable of addressing the installed production services.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from types import ModuleType

from tools.platform.imp_keeper import InstanceLock
from tools.release.write_build_identity import verify as identity_verify
from tools.release_candidate import apply_release as A, controlled_release as C
from tools.release_candidate import financial_checkpoint as F, release_journal as J, release_preflight as P

HARNESS = '4097c775990008675c0e3fade96b3a5197c280a429c9af1edba7a3905e83de4b'
ACK = 'ARM_PAPER_ONLY_AUTOMATION'
BINDING = 'OPERATIONAL.json'
PRODUCTION = Path(r'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57')


def read(path):
    body = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(body, dict):
        raise ValueError('OBJECT_REQUIRED')
    return body


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def gate(problems):
    return {'pass': not problems, 'problems': problems}


def checkpoint_valid(body, expected):
    return (body.get('checkpoint_sha256') == expected and
            F._sha({k: v for k, v in body.items() if k != 'checkpoint_sha256'}) == expected)


def installation_problems(target, package, manifest):
    preimage = Path(package['preimage_dir'])
    record = A.read_record(preimage)
    if (not isinstance(record, dict) or record.get('complete') is not True
            or record.get('release') != manifest['release'] or record.get('commit') != manifest['commit']
            or Path(record.get('target', '')).resolve() != Path(target).resolve()
            or (preimage / A.ROLLED_BACK_RECORD).exists()):
        return ['INSTALLATION_RECORD_INVALID:' + package['commit']]
    return []


def contained(root, value):
    path = Path(value).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError('PATH_OUTSIDE_DISPOSABLE_ROOT')
    for protected in ('projects', 'state-normal', 'collector', 'runtime'):
        if path.is_relative_to((PRODUCTION / protected).resolve()):
            raise ValueError('PRODUCTION_PATH_FORBIDDEN')
    return path


def load_config(path):
    cfg = read(path)
    if cfg.get('schema') != 'imp-operational-release/1':
        raise ValueError('CONFIG_SCHEMA_UNKNOWN')
    root = Path(cfg['isolation_root']).resolve()
    marker = read(root / 'ISOLATED-RELEASE.json')
    if marker.get('schema') != 'imp-isolated-release/1' or Path(marker['root']).resolve() != root:
        raise ValueError('DISPOSABLE_ROOT_NOT_VERIFIED')
    contained(root, path)
    cfg = copy.deepcopy(cfg)
    for key in ('target', 'state_db', 'hold_record', 'acceptance_record', 'evidence_dir'):
        cfg[key] = str(contained(root, cfg[key]))
    if cfg['machine'].get('kind') != 'offline':
        raise ValueError('ONLY_ISOLATED_OFFLINE_SERVICE_CONTROL_IS_AUTHORIZED')
    cfg['machine']['path'] = str(contained(root, cfg['machine']['path']))
    cfg['stores'] = {k: str(contained(root, v)) for k, v in cfg['stores'].items()}
    override = os.environ.get('IMP_COLLECTOR_RELEASE_MANIFEST')
    if override:
        try:
            contained(root, override)
        except ValueError as exc:
            raise ValueError('COLLECTOR_MANIFEST_OUTSIDE_DISPOSABLE_ROOT') from exc
    # An explicit contained missing path means no collector manifest. Never use installer auto-discovery.
    cfg['collector_manifest'] = str(contained(root, cfg.get('collector_manifest') or root / 'collector/RELEASE_MANIFEST.json'))
    if not {'state', 'stream'} <= set(cfg['stores']) or cfg['stores'].get('state') != cfg['state_db']:
        raise ValueError('STATE_AND_STREAM_STORES_REQUIRED')
    if cfg.get('harness_identity_sha256') != HARNESS:
        raise ValueError('SEALED_HARNESS_IDENTITY_MISMATCH')
    if not isinstance(cfg.get('window_seconds'), (int, float)) or not 0 < cfg['window_seconds'] <= 14400:
        raise ValueError('BOUNDED_RELEASE_WINDOW_REQUIRED')
    plan = cfg['plan']
    if plan.get('account_id') != cfg['account_id'] or plan.get('policy_id') != cfg['policy_id']:
        raise ValueError('PLAN_ACCOUNT_POLICY_MISMATCH')
    if not re.fullmatch('[0-9a-f]{40}', plan.get('from_revision', '')) or not plan['packages']:
        raise ValueError('PLAN_REVISION_INVALID')
    names, preimages = set(), set()
    for package in plan['packages']:
        name = package['name']
        if not re.fullmatch('[a-zA-Z0-9_-]+', name) or name in names:
            raise ValueError('PACKAGE_NAME_INVALID_OR_DUPLICATE')
        names.add(name)
        for key in ('rc', 'preimage_dir'):
            package[key] = str(contained(root, package[key]))
        if package['preimage_dir'] in preimages:
            raise ValueError('DUPLICATE_PREIMAGE')
        preimages.add(package['preimage_dir'])
        if not re.fullmatch('[0-9a-f]{64}', package['manifest_sha256']):
            raise ValueError('MANIFEST_HASH_REQUIRED')
    cfg['_root'] = str(root)
    return cfg


class Owner:
    """The keeper's OS byte-lock primitive, with a release-specific path and durable owner identity."""
    def __init__(self, target):
        self.target = Path(target)
        self.lock = InstanceLock(J.release_dir(self.target) / 'OWNER.lock')
        self.token = uuid.uuid4().hex

    def __enter__(self):
        if not self.lock.acquire():
            raise C.ReleaseStop('RELEASE_OWNER_LOCK_BUSY')
        try:
            J.durable_write(J.release_dir(self.target) / 'OWNER.json',
                            {'token': self.token, 'pid': os.getpid(), 'created_epoch': time.time()})
        except BaseException:
            self.lock.release()
            raise
        return self

    def verify(self):
        return self.lock.handle is not None and read(J.release_dir(self.target) / 'OWNER.json').get('token') == self.token

    def __exit__(self, *args):
        self.lock.release()


class OfflineMachine:
    """File-backed synthetic service control. No subprocesses, sockets, scheduler or financial writes."""
    def __init__(self, path, target):
        self.path, self.target = Path(path), Path(target)

    def observe(self):
        return read(self.path)

    def shutdown(self):
        body = self.observe()
        body['running'] = False
        J.durable_write(self.path, body)

    def bring_up(self):
        verdict = J.inspect(self.target)
        if not verdict['may_start_services']:
            raise C.ReleaseStop('KEEPER_WITHHELD:' + verdict['status'])
        body = self.observe()
        body['running'] = True
        J.durable_write(self.path, body)

    def services_stopped(self):
        body = self.observe()
        return body.get('running') is False and not any(r.get('ledger_writer') or r.get('target_process')
                                                       for r in body['processes'])

    def conditional_resume(self, observed):
        body = self.observe()
        if body != observed:
            raise C.ReleaseStop('MACHINE_OBSERVATION_CHANGED')
        body['paper'].update(desired_state='RUNNING', status='RUNNING', worker_alive=True)
        J.durable_write(self.path, body)
        return body['paper']


class Operations:
    def __init__(self, cfg, owner, machine=None):
        self.cfg, self.owner = cfg, owner
        self.target = Path(cfg['target'])
        self.machine = machine or OfflineMachine(cfg['machine']['path'], self.target)
        self.out = Path(cfg['evidence_dir']) / uuid.uuid4().hex
        self.baseline = None
        self.before = None
        self.started = time.monotonic()

    def save(self, name, body):
        J.durable_write(self.out / name, body)
        if name == '01-journal-prepared.json':
            J.durable_write(J.release_dir(self.target) / BINDING,
                            {'schema': 'imp-operational-binding/1', 'release_id': body['release_id'],
                             'owner_token': self.owner.token, 'plan': self.cfg['plan'],
                             'from_build': self.build_verify(), 'checkpoint': str(self.out / '00-before.json'),
                             'checkpoint_sha256': self.before['checkpoint_sha256']})

    def checkpoint(self, label):
        # Reconstruct through a fresh target-only module graph, not the launcher's cached application.
        # The supported offline adapter is single-threaded; original application modules are restored afterward.
        prefix = 'market_platform_foundation'
        cached = {k: v for k, v in sys.modules.items() if k == prefix or k.startswith(prefix + '.')}
        paths = list(sys.path)
        old_cache_prefix = sys.pycache_prefix
        runtime = self.target / 'src'
        try:
            for key in cached:
                del sys.modules[key]
            sys.path[:] = [str(runtime)] + [p for p in paths if not (Path(p or '.') / prefix).exists()]
            sys.pycache_prefix = str(self.out / 'replay-cache' / uuid.uuid4().hex)
            importlib.invalidate_caches()
            result = F.take(Path(self.cfg['state_db']), self.cfg['account_id'])
            origins = {}
            for name, module in list(sys.modules.items()):
                if name == prefix or name.startswith(prefix + '.'):
                    filename = getattr(module, '__file__', None)
                    for location in ([filename] if filename else list(getattr(module, '__path__', []))):
                        if not Path(location).resolve().is_relative_to(runtime.resolve()):
                            raise C.ReleaseStop('CHECKPOINT_RUNTIME_ORIGIN_INVALID:' + name)
                    if filename:
                        origins[Path(filename).relative_to(runtime).as_posix()] = sha(filename)
            result['replay_runtime'] = {'root': str(runtime), 'fresh_module_graph': True, 'files': origins}
            result['checkpoint_sha256'] = F._sha({k: v for k, v in result.items() if k != 'checkpoint_sha256'})
        finally:
            for key in list(sys.modules):
                if key == prefix or key.startswith(prefix + '.'):
                    del sys.modules[key]
            sys.modules.update(cached)
            sys.path[:] = paths
            sys.pycache_prefix = old_cache_prefix
            importlib.invalidate_caches()
        self.save(label + '.json', result)
        if label == '00-before':
            self.before = result
        return result

    def paper_summary(self):
        return self.machine.observe()['paper']

    def _manifest(self, p):
        path = Path(p['rc']) / 'RC_MANIFEST.json'
        if sha(path) != p['manifest_sha256']:
            raise C.ReleaseStop('PACKAGE_MANIFEST_CHANGED:' + p['name'])
        manifest = read(path)
        if manifest['commit'] != p['commit']:
            raise C.ReleaseStop('PACKAGE_COMMIT_CHANGED:' + p['name'])
        return manifest

    def _payload_problems(self, p):
        manifest = self._manifest(p)
        problems, seen = [], set()
        for item in manifest['files'] + manifest['preserve']:
            relative = Path(item['path'])
            if (relative.is_absolute() or '..' in relative.parts or item['path'] in seen
                    or not relative.parts or relative.parts[0] not in ('src', 'tools')):
                raise C.ReleaseStop('UNSAFE_OR_DUPLICATE_MANIFEST_PATH')
            seen.add(item['path'])
            contained(Path(self.cfg['_root']), self.target / relative)
        for item in manifest['files']:
            path = Path(p['rc']) / 'delta' / item['path']
            contained(Path(p['rc']).resolve(), path)
            if not path.is_file() or sha(path) != item['sha256']:
                problems.append('PACKAGE_PAYLOAD_CHANGED:' + item['path'])
        if not manifest['files']:
            problems.append('EMPTY_PACKAGE')
        return problems

    def _packages(self):
        problems = []
        for p in self.cfg['plan']['packages']:
            problems.extend(self._payload_problems(p))
        return gate(problems)

    def schema_gate(self, packages=None):
        observed = A.store_schema(Path(self.cfg['state_db']))
        problems = []
        reader = A.reader_schema_version(self.target / A.SCHEMA_SOURCE)
        version = observed['version']
        for p in self.cfg['plan']['packages'] if packages is None else packages:
            manifest = self._manifest(p)
            d = manifest.get('schema_compatibility') or {}
            new_reader = (A.reader_schema_version(Path(p['rc']) / 'delta' / A.SCHEMA_SOURCE)
                          if any(f['path'] == A.SCHEMA_SOURCE for f in manifest['files']) else reader)
            # This successor is the approved no-migration Sprint 04 release. A different schema needs a separately
            # verified backup/migration workflow; no declaration alone authorizes it.
            valid = (isinstance(version, int) and isinstance(reader, int) and isinstance(new_reader, int)
                     and type(d.get('store_schema_before')) is int and type(d.get('store_schema_after')) is int
                     and d['store_schema_before'] == d['store_schema_after'] == version
                     and d.get('ddl') is False and d.get('migrations') == []
                     and d.get('older_reader_compatible') is True and version <= min(reader, new_reader))
            if not valid:
                problems.append('SCHEMA_NOT_ESTABLISHED_COMPATIBLE:' + p['name'])
            reader = new_reader
        return {**gate(problems), 'observed': observed}

    def _receipts(self):
        # The authority is the target's existing stdlib-only receipt reader. Load its source directly so a clean
        # controller bundle needs no developer src path, cached application package or stale bytecode.
        path = contained(Path(self.cfg['_root']), self.target / 'src/market_platform_foundation/local_state/integrity_receipt.py')
        source = path.read_bytes()
        reader = ModuleType('s04_target_integrity_receipt')
        reader.__file__ = str(path)
        exec(compile(source, str(path), 'exec'), reader.__dict__)
        result = P.receipt_gate({k: Path(v) for k, v in self.cfg['stores'].items()}, receipts=reader,
                               window_seconds=self.cfg['window_seconds'])
        result['reader'] = {'path': str(path), 'sha256': hashlib.sha256(source).hexdigest()}
        return result

    def _resources(self, body):
        size = sum((Path(p['rc']) / 'delta' / f['path']).stat().st_size
                   for p in self.cfg['plan']['packages'] for f in self._manifest(p)['files'])
        return P.resource_gate(body.get('processes'), disk_free=body.get('disk_free', {}), replaced_bytes=size,
                               memory_available=body.get('memory_available'), own_pid=os.getpid())

    def preflight_gates(self, *, checkpoint, paper):
        body = self.machine.observe()
        self.baseline = copy.deepcopy(body.get('market_supply'))
        package_gate = self._packages()
        packages = [{'name': p['name'], 'manifest': self._manifest(p),
                     'verify': A.verify(self.target, self._manifest(p), Path(self.cfg['collector_manifest'])) if i == 0 else None}
                    for i, p in enumerate(self.cfg['plan']['packages'])]
        candidate = P.candidate_gate(serving_expected=self.cfg['plan']['from_revision'],
                                     serving_build=self.build_verify(), packages=packages)
        candidate['problems'].extend(package_gate['problems'])
        candidate['pass'] = not candidate['problems']
        try:
            acceptance = read(self.cfg['acceptance_record'])
        except (OSError, ValueError):
            acceptance = None
        rollback = P.rollback_plan_gate([self._manifest(p) for p in self.cfg['plan']['packages']], backup_verified=False)
        rollback['problems'].extend(self.schema_gate()['problems'])
        rollback['pass'] = not rollback['problems']
        return {'candidate': candidate,
                'acceptance': P.acceptance_gate(acceptance, final_revision=self.cfg['plan']['packages'][-1]['commit'],
                                                harness_identity_sha256=HARNESS),
                'receipts': self._receipts(), 'streams': P.stream_readiness(body.get('market_supply')),
                'account': P.account_gate(checkpoint, paper, account_id=self.cfg['account_id'], policy_id=self.cfg['policy_id'],
                                           flat_problems=F.flat_problems),
                'resources': self._resources(body),
                'rollback_plan': rollback,
                'keeper': P.keeper_gate(body.get('keeper'), now=time.time(), task=body.get('task')),
                'hold': P.hold_gate(Path(self.cfg['hold_record']))}

    def recheck_gates(self):
        body = self.machine.observe()
        checkpoint = self.checkpoint('11-final-checkpoint')
        parity = F.compare(self.before, checkpoint)
        return {'owner': gate([] if self.owner.verify() else ['OWNER_CHANGED']),
                'deadline': gate([] if time.monotonic() - self.started < self.cfg['window_seconds'] else ['RELEASE_WINDOW_EXCEEDED']),
                'hold': P.hold_gate(Path(self.cfg['hold_record'])), 'receipts': self._receipts(),
                'resources': self._resources(body), 'packages': self._packages(),
                'schema': self.schema_gate(),
                'ledger': {'pass': parity['classification'] == 'EXACT', 'parity': parity},
                'account': P.account_gate(checkpoint, self.paper_summary(), account_id=self.cfg['account_id'],
                                           policy_id=self.cfg['policy_id'], flat_problems=F.flat_problems),
                'processes': gate([] if self.machine.services_stopped() else ['SERVICES_NOT_STOPPED'])}

    def shutdown(self):
        self.machine.shutdown()

    def bring_up(self):
        self.machine.bring_up()
        body = self.machine.observe()
        problems = []
        if body.get('running') is not True:
            problems.append('SERVICES_NOT_RUNNING')
        if body.get('paper', {}).get('desired_state') != 'STOPPED' or body.get('paper', {}).get('worker_alive'):
            problems.append('PAPER_NOT_STOPPED')
        problems.extend(self._receipts()['problems'])
        problems.extend(self._packages()['problems'])
        problems.extend(P.stream_readiness(body.get('market_supply'), baseline=self.baseline)['problems'])
        if problems:
            raise C.ReleaseStop('POST_INSTALL:' + ','.join(problems))

    def services_stopped(self):
        return self.machine.services_stopped()

    def verify_package(self, p):
        if not self.owner.verify() or not self.services_stopped():
            return ['OWNER_OR_QUIESCENCE_LOST']
        if not P.hold_gate(Path(self.cfg['hold_record']))['pass'] or not self._receipts()['pass']:
            return ['HOLD_OR_RECEIPTS_CHANGED']
        return (self._payload_problems(p) + self.schema_gate([p])['problems']
                + A.verify(self.target, self._manifest(p), Path(self.cfg['collector_manifest'])))

    def apply_package(self, p):
        problems = self.verify_package(p)
        if problems:
            raise C.ReleaseStop(','.join(problems))
        manifest = self._manifest(p)
        record = A.apply(self.target, Path(p['preimage_dir']), manifest, rc=Path(p['rc']), state_db=Path(self.cfg['state_db']),
                         collector_manifest=Path(self.cfg['collector_manifest']))
        wrong = A.applied_state(self.target, manifest)
        return {'applied': record['complete'] and not wrong, 'record': record, 'files_not_equal_to_release': wrong}

    def rollback_eligibility(self, p):
        self._payload_problems(p)
        record = A.read_record(Path(p['preimage_dir']))
        collector = (record or {}).get('collector_manifest')
        if collector:
            contained(Path(self.cfg['_root']), collector['path'])
            if Path(collector['path']).resolve() != Path(self.cfg['collector_manifest']).resolve():
                raise C.ReleaseStop('UNDO_COLLECTOR_TARGET_CHANGED')
        if record and Path(record.get('target', '')).resolve() != self.target.resolve():
            raise C.ReleaseStop('UNDO_TARGET_CHANGED')
        return A.rollback_eligibility(self.target, Path(p['preimage_dir']), self._manifest(p), Path(self.cfg['state_db']))

    def rollback_package(self, p):
        if not self.owner.verify() or not self.services_stopped():
            raise C.ReleaseStop('OWNER_OR_QUIESCENCE_LOST')
        eligibility = self.rollback_eligibility(p)
        if not eligibility['eligible']:
            raise C.ReleaseStop('ROLLBACK_NOT_ESTABLISHED_SAFE')
        return A.rollback(self.target, Path(p['preimage_dir']), self._manifest(p))

    def build_verify(self):
        return identity_verify(self.target)


def deploy_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--recover', action='store_true')
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    with Owner(cfg['target']) as owner:
        ops = Operations(cfg, owner)
        if args.recover and not P.hold_gate(Path(cfg['hold_record']))['pass']:
            raise C.ReleaseStop('PLANNED_RECOVERY_HOLD_ACTIVE_OR_UNKNOWN')
        if args.recover:
            binding = read(J.release_dir(Path(cfg['target'])) / BINDING)
            journal = J.read_journal(Path(cfg['target']))
            reference = read(contained(Path(cfg['_root']), binding['checkpoint']))
            if (journal is None or binding['release_id'] != journal['release_id'] or binding['plan'] != cfg['plan']
                    or not checkpoint_valid(reference, journal['financial_checkpoint_sha256'])):
                raise C.ReleaseStop('RECOVERY_CHECKPOINT_OR_PLAN_INVALID')
            result = C.recover(Path(cfg['target']), ops, plan=cfg['plan'], reference=reference)
        else:
            result = C.run(Path(cfg['target']), ops, plan=cfg['plan'])
        result['evidence_dir'] = str(ops.out)
        ops.save('RESULT.json', result)
    print(json.dumps(result, default=str))
    success = ('NOTHING_TO_RECOVER', 'ROLLED_BACK', 'ABANDONED') if args.recover else ('COMMITTED',)
    return 0 if result['outcome'] in success else 2


def resume_main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--activate', action='store_true')
    parser.add_argument('--acknowledgement')
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    with Owner(cfg['target']) as owner:
        ops = Operations(cfg, owner)
        target = Path(cfg['target'])
        problems = []
        binding = read(J.release_dir(target) / BINDING)
        journal = J.read_journal(target)
        if journal is None:
            problems.append('RELEASE_JOURNAL_MISSING')
        elif journal['phase'] != J.COMMITTED or journal['release_id'] != binding['release_id']:
            problems.append('RELEASE_NOT_COMMITTED_OR_IDENTITY_INVALID')
        if binding['plan'] != cfg['plan']:
            problems.append('PLAN_DOES_NOT_MATCH_JOURNAL')
        reference_path = contained(Path(cfg['_root']), binding['checkpoint'])
        reference = read(reference_path)
        if not checkpoint_valid(reference, binding['checkpoint_sha256']) or (journal and
                reference.get('checkpoint_sha256') != journal['financial_checkpoint_sha256']):
            problems.append('CHECKPOINT_IDENTITY_INVALID')
        checkpoint = ops.checkpoint('resume-current')
        parity = F.compare(reference, checkpoint)
        body = ops.machine.observe()
        readiness = P.stream_readiness(body.get('market_supply'))
        release = C.resume_gate(target, readiness=readiness, parity=parity)
        problems.extend(release['problems'])
        for g in (P.hold_gate(Path(cfg['hold_record'])), ops._receipts(), ops._packages(),
                  P.keeper_gate(body.get('keeper'), now=time.time(), task=body.get('task')),
                  P.account_gate(checkpoint, ops.paper_summary(), account_id=cfg['account_id'],
                                  policy_id=cfg['policy_id'], flat_problems=F.flat_problems)):
            problems.extend(g['problems'])
        identity = ops.build_verify()
        committed = next((e for e in reversed((journal or {}).get('phases', [])) if e['phase'] == J.VERIFIED), {})
        if (identity.get('status') != 'MATCH' or identity.get('source_revision') != cfg['plan']['packages'][-1]['commit']
                or identity.get('build_id') != committed.get('detail', {}).get('build_id')):
            problems.append('INSTALLED_SOURCE_BUILD_IDENTITY_MISMATCH')
        # Later packages may intentionally replace an earlier package's file: verify the projected final inventory.
        final_files = {}
        for p in cfg['plan']['packages']:
            problems.extend(installation_problems(target, p, ops._manifest(p)))
            final_files.update({f['path']: f['sha256'] for f in ops._manifest(p)['files']})
        if any(not (target / rel).is_file() or sha(target / rel) != h for rel, h in final_files.items()):
            problems.append('INSTALLED_PACKAGE_INTEGRITY_MISMATCH')
        paper = body['paper']
        if (paper.get('armed') is not True or paper.get('acknowledgement') != ACK or paper.get('live_capital') is not False
                or paper.get('allow_paid_inference') is not False or paper.get('account_id') != cfg['account_id']
                or paper.get('execution_mode') != 'INTERNAL_SIMULATION' or paper.get('execution_authority') != 'PAPER_ONLY'
                or paper.get('execution_provider') != 'INTERNAL' or not body.get('running')
                or not body.get('keeper', {}).get('opend', {}).get('healthy')
                or any(p.get('ledger_writer') for p in body.get('processes', []))):
            problems.append('PAPER_AUTHORIZATION_OR_SUPERVISION_INVALID')
        if args.activate and args.acknowledgement != ACK:
            problems.append('OPERATOR_ACKNOWLEDGEMENT_REQUIRED')
        result = {'outcome': 'REFUSED' if problems else 'ELIGIBLE', 'problems': problems,
                  'release': release, 'parity': parity, 'evidence_dir': str(ops.out)}
        ops.save('resume-readiness.json', result)
        if not problems and args.activate:
            if not owner.verify():
                raise C.ReleaseStop('OWNER_CHANGED')
            # Re-run the complete read-only readiness path after hashing and evidence writes, immediately before
            # the conditional machine update. The owner lock remains held; no nested owner is acquired.
            fresh = ops.machine.observe()
            final_cp = ops.checkpoint('resume-final')
            final_problems = []
            for g in (P.hold_gate(Path(cfg['hold_record'])), ops._receipts(), ops._packages(),
                      P.stream_readiness(fresh.get('market_supply')),
                      P.keeper_gate(fresh.get('keeper'), now=time.time(), task=fresh.get('task'))):
                final_problems.extend(g['problems'])
            if (fresh != body or not F.compare(checkpoint, final_cp)['acceptable']
                    or J.read_journal(target) != journal or ops.build_verify() != identity):
                final_problems.append('RESUME_OBSERVATION_CHANGED')
            final_problems.extend(C.resume_gate(target, readiness=P.stream_readiness(fresh.get('market_supply')),
                                                parity=F.compare(reference, final_cp))['problems'])
            if not owner.verify():
                final_problems.append('OWNER_CHANGED')
            if final_problems:
                raise C.ReleaseStop('RESUME_RECHECK:' + ','.join(final_problems))
            after = ops.machine.conditional_resume(fresh)
            if (after.get('status') != 'RUNNING' or not after.get('worker_alive') or
                    after.get('policy_id') != paper['policy_id'] or after.get('arming_id') != paper.get('arming_id')):
                raise C.ReleaseStop('PAPER_DID_NOT_RESUME_UNCHANGED')
            result['outcome'] = 'RESUMED'
        ops.save('RESULT.json', result)
    print(json.dumps(result, default=str))
    return 2 if problems else 0
