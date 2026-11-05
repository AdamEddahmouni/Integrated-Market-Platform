"""Sealed-guard script payload for real process-kill rehearsals. No production inputs.

S04_MODE: install, rollback, recover, candidate, incompatible, financial. The supervising shell kills only this guarded
rehearsal process after BOUNDARY.json is durable; no signal handler simulates a kill.
"""
import json
import os
from pathlib import Path
import tempfile
import time
import shutil
from unittest import mock

from tests.platform.test_sprint04_operational_binding import Fixture, save
from tools.release_candidate import apply_release as A, financial_checkpoint as F, release_journal as J
from tools.release_candidate.sprint04_v1.binding import Operations


def boundary(f, mode):
    journal = J.read_journal(f.chain.app)
    J.durable_write(f.root / 'BOUNDARY.json', {'pid': os.getpid(), 'mode': mode, 'at': time.time(),
         'journal': journal, 'keeper': J.inspect(f.chain.app),
         'marker': json.loads(J.apply_marker_path(f.chain.app).read_text()),
         'completed_rollbacks': [p['name'] for p in f.chain.packages
                                 if (Path(p['preimage_dir']) / 'ROLLED_BACK.json').exists()]})
    print(json.dumps({'boundary': str(f.root / 'BOUNDARY.json'), 'pid': os.getpid()}), flush=True)
    while True:
        time.sleep(0.25)


mode = os.environ['S04_MODE']
if mode in ('incompatible', 'financial'):
    root = Path(tempfile.gettempdir()) / ('s04-' + mode + '-rehearsal')
    root.mkdir(exist_ok=False)
    f = Fixture(root)
    before = f.store.take()
    save(root / 'BEFORE.json', before)
    def post_install_failure(ops):
        if mode == 'incompatible':
            f.store.sql("INSERT INTO schema_meta(schema_version, applied_at) VALUES (14, 'synthetic-incompatible')")
        else:
            f.store.sql('UPDATE paper_sessions SET starting_cash_minor=starting_cash_minor+1')
        raise RuntimeError('synthetic-post-install-failure')
    with mock.patch.object(Operations, 'bring_up', post_install_failure):
        code, result = f.command()
    assert code == 2 and result['outcome'] == J.FAILED_UNCERTAIN, result
    assert not J.inspect(f.chain.app)['may_start_services']
    after = f.store.take()
    parity = F.compare(before, after)
    if mode == 'incompatible':
        assert A.store_schema(f.store.path)['version'] == 14
        assert not any((Path(p['preimage_dir']) / A.ROLLED_BACK_RECORD).exists() for p in f.chain.packages)
        assert parity['classification'] == 'EXACT', parity
    else:
        assert not parity['acceptable'], parity
    assert f.command('resume_paper.py')[0] == 2
    save(root / 'REFUSAL-RESULT.json', {'mode': mode, 'deploy_exit': code, 'result': result, 'parity': parity,
         'journal': J.read_journal(f.chain.app), 'store_schema': A.store_schema(f.store.path),
         'financial_state_not_repaired': True})
elif mode == 'candidate':
    root = Path(tempfile.gettempdir()) / 's04-candidate-rehearsal'
    root.mkdir(exist_ok=False)
    f = Fixture(root)
    rc = root / 'actual-s04-candidate'
    shutil.copytree(Path(os.environ['S04_CANDIDATE_DIR']), rc)
    manifest = json.loads((rc / 'RC_MANIFEST.json').read_text())
    for baseline in (rc / 'baseline-support').rglob('*.py'):
        dest = f.chain.app / baseline.relative_to(rc / 'baseline-support')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(baseline.read_bytes())
    for item in manifest['files']:
        dest = f.chain.app / item['path']
        baseline = rc / 'baseline' / item['path']
        if baseline.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(baseline.read_bytes())
        else:
            dest.unlink(missing_ok=True)
    from tools.release.write_build_identity import write, verify
    write(f.chain.app, revision=manifest['baseline_commit'], release='synthetic-C3-preimage', replace=True)
    f.config['plan']['from_revision'] = manifest['baseline_commit']
    f.config['plan']['packages'] = [{'name': 's04-actual', 'rc': str(rc), 'commit': manifest['commit'],
          'manifest_sha256': A.sha(rc / 'RC_MANIFEST.json'), 'preimage_dir': str(root / 'undo-actual')}]
    save(f.acceptance, {'candidate_revision': manifest['commit'], 'accepted': True, 'synthetic_fixture_only': True,
                       'harness_identity_sha256': f.config['harness_identity_sha256']})
    f.write()
    before = f.store.take()
    code, result = f.command()
    assert code == 0 and result['outcome'] == 'COMMITTED', result
    build = verify(f.chain.app)
    assert build['status'] == 'MATCH' and build['source_revision'] == manifest['commit'], build
    eligible, readiness = f.command('resume_paper.py')
    assert eligible == 0 and readiness['outcome'] == 'ELIGIBLE', readiness
    parity = F.compare(before, f.store.take())
    assert parity['classification'] == 'EXACT', parity
    save(root / 'ACTUAL-CANDIDATE-RESULT.json', {'deploy_exit': code, 'resume_readiness_exit': eligible,
         'outcome': result, 'build': build, 'parity': parity, 'journal': J.read_journal(f.chain.app),
         'synthetic_acceptance_only': True, 'production_deployed': False,
         'paper': json.loads(f.machine.read_text())['paper']})
elif mode in ('install', 'rollback'):
    root = Path(tempfile.gettempdir()) / 's04-process-rehearsal'
    root.mkdir(exist_ok=False)
    f = Fixture(root)
    save(root / 'BEFORE.json', f.store.take())
    if mode == 'install':
        original = A.shutil.copyfile
        def copyfile(source, dest, *args, **kw):
            result = original(source, dest, *args, **kw)
            if Path(source).is_relative_to(f.chain.packages[1]['rc'] / 'delta'):
                boundary(f, mode)
            return result
        with mock.patch.object(A.shutil, 'copyfile', copyfile):
            f.command()
    else:
        with mock.patch.object(Operations, 'bring_up', side_effect=KeyboardInterrupt):
            try:
                f.command()
            except KeyboardInterrupt:
                pass
        original = A.shutil.copy2
        def copy2(source, dest, *args, **kw):
            result = original(source, dest, *args, **kw)
            if Path(source).is_relative_to(Path(f.chain.packages[0]['preimage_dir']) / 'files'):
                boundary(f, mode)
            return result
        with mock.patch.object(A.shutil, 'copy2', copy2):
            f.command('deploy_chain.py', '--recover')
else:
    assert mode == 'recover'
    # Explicit prior disposable root from the killed run; never a live root or DB.
    root = Path(os.environ['S04_RECOVERY_ROOT']).resolve()
    config = root / 'config.json'
    from tools.release_candidate.sprint04_v1.binding import deploy_main, load_config, resume_main
    cfg = load_config(config)
    before = json.loads((root / 'BEFORE.json').read_text())
    held = J.inspect(Path(cfg['target']))
    assert not held['may_start_services'] and not held['may_resume_paper'], held
    completed_before = {p: p.read_bytes() for p in root.rglob('ROLLED_BACK.json')}
    first = deploy_main(['--config', str(config), '--recover'])
    assert first == 0
    assert completed_before == {p: p.read_bytes() for p in completed_before}, 'completed package rolled back twice'
    journal = J.read_journal(Path(cfg['target']))
    assert journal['phase'] == J.ROLLED_BACK, journal
    files = {p: p.read_bytes() for p in root.rglob('APPLIED.json')}
    second = deploy_main(['--config', str(config), '--recover'])
    third = deploy_main(['--config', str(config), '--recover'])
    assert (second, third) == (0, 0)
    assert files == {p: p.read_bytes() for p in files}
    parity = F.compare(before, F.take(Path(cfg['state_db']), cfg['account_id']))
    assert parity['classification'] == 'EXACT', parity
    assert resume_main(['--config', str(config)]) == 2
    save(root / 'RECOVERY-RESULT.json', {'exit_codes': [first, second, third], 'keeper_before': held,
         'keeper_after': J.inspect(Path(cfg['target'])), 'parity': parity, 'journal': journal,
         'financial_events_unchanged': True, 'duplicate_operations': False})
