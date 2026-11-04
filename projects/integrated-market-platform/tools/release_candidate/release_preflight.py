"""Planned-release preflight gates (Sprint 04: REL-13 receipts, REL-8 per-stream readiness, resource and I/O safety,
and the combined release contract). Pure decisions over evidence the caller collects; nothing here stops, starts,
verifies or writes anything, and nothing here is used by the keeper's emergency recovery.

Every gate returns ``{'pass': bool, 'problems': [codes], ...evidence}``. A gate that cannot establish its evidence
fails: a missing receipt, an unreadable status, an unavailable process list or an unmeasured required resource is a
refusal, never a pass. ``evaluate`` combines the gates into one decision (``GO`` only when every gate passes).

Authorities reused, not redefined:
* receipts - ``local_state.integrity_receipt`` of the application being released from (``receipt_problem`` with
  its own max age, boot and identity rules; ``read_status`` / ``verification_in_progress``);
* stream health - the collector's own per-target states in ``/provider/health`` ``market_supply.targets``
  (``headless_supply.py``: COLLECTING, SESSION_CLOSED, STALE, ACTIVE_NO_DATA, BLOCKED, REFUSED, UNKNOWN) and its
  ``stale_after_seconds``;
* disk limits - deploy_chain.py's ``LOW_DISK`` thresholds; account flatness - the existing flat-only release rule.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

# deploy_chain.py LOW_DISK: C: and D: free bytes below which a release does not start.
MIN_FREE_BYTES = {'C': 1_500_000_000, 'D': 5_000_000_000}
# A release copies pre-images and writes evidence beside the tree; it needs this multiple of the bytes it replaces.
SCRATCH_MULTIPLE = 2
# Sprint 04 gate value (owner-adjustable): physical memory that must be free while the release runs.
MIN_AVAILABLE_MEMORY_BYTES = 1 << 30
# The integrity receipt module's own status tolerance, used for "a verification started after this receipt".
BOOT_TOLERANCE_SECONDS = 120
# Command-line fragments of work that competes for the store's disk or holds it (lower case, '\\' separators).
COMPETING_IO = (
    ('verify_state_store.py', 'STORE_VERIFICATION'), ('split_stream_store.py', 'STORE_SPLIT'),
    ('compact_coverage_ledger.py', 'STORE_COMPACTION'), ('measure_store.py', 'STORE_MEASUREMENT'),
    ('backup_state.py', 'STATE_BACKUP'), ('migrate_state.py', 'STATE_MIGRATION'),
    ('imp.py validate', 'VALIDATION'), ('imp.py test', 'VALIDATION'), ('release_validation', 'VALIDATION'),
    ('canonical_suite', 'VALIDATION'), ('guarded_test', 'VALIDATION'), ('fullval', 'VALIDATION'),
    (' -m pytest', 'TEST_RUN'), (' -m unittest', 'TEST_RUN'), ('robocopy', 'BULK_COPY'), ('xcopy', 'BULK_COPY'),
    ('git clone', 'GIT_HEAVY'), ('git gc', 'GIT_HEAVY'), ('git fsck', 'GIT_HEAVY'), ('git archive', 'GIT_HEAVY'),
    ('git repack', 'GIT_HEAVY'), ('git worktree add', 'GIT_HEAVY'),
)
READY, IDLE_EXPECTED, NOT_READY, UNKNOWN = 'READY', 'IDLE_EXPECTED', 'NOT_READY', 'UNKNOWN'
_CONNECTED = frozenset({'CONNECTED', 'CONNECTED_DEGRADED'})


def _gate(problems: list[str], **evidence: Any) -> dict[str, Any]:
    return {'pass': not problems, 'problems': problems, **evidence}


# ---------------------------------------------------------------------------------------------------- REL-13
def receipt_gate(stores: dict[str, Path], *, receipts: Any, window_seconds: float, now: float | None = None,
                 boot: float | None = None, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Each store's verified receipt must hold now and for the whole release window, under the receipt module's
    own rules; the last verification must not have failed, been killed or be running; no age override may apply.

    ``receipts`` is the application's ``integrity_receipt`` module. ``window_seconds`` is the release's own longest
    bounded duration: a receipt that would expire inside it means the restart scans the whole store.
    """
    now = time.time() if now is None else now
    boot = receipts.boot_epoch() if boot is None else boot
    env = dict(os.environ) if env is None else env
    problems, per_store = [], {}
    if env.get('IMP_STATE_VERIFY_MAX_AGE_HOURS'):
        problems.append('RECEIPT_AGE_OVERRIDE_PRESENT')
    if not stores:
        problems.append('NO_STORES_NAMED')
    for label, store in sorted(stores.items()):
        store = Path(store)
        found: list[str] = []
        receipt = None
        if not store.is_file():
            found.append('STORE_MISSING')
        else:
            receipt = receipts.read_receipt(store)
            problem = receipts.receipt_problem(store, now=now, boot=boot, receipt=receipt)
            if problem == 'NO_RECEIPT' and receipts.receipt_path(store).exists():
                problem = 'RECEIPT_MALFORMED'
            if problem:
                found.append(problem)
            elif receipts.receipt_problem(store, now=now + float(window_seconds), boot=boot, receipt=receipt):
                found.append('RECEIPT_EXPIRES_DURING_RELEASE_WINDOW')
            if receipt is not None and os.path.normcase(str(receipt.get('store') or '')) != os.path.normcase(str(store)):
                found.append('RECEIPT_NAMES_ANOTHER_STORE')
            status = receipts.read_status(store)
            if receipts.verification_in_progress(store, now=now) is not None:
                found.append('COMPETING_VERIFICATION_ACTIVE')
            elif status is not None and receipt is not None:
                found.extend(_after_receipt(status, receipt))
            elif status is None and receipts.status_path(store).exists():
                found.append('VERIFY_STATUS_UNREADABLE')
        per_store[label] = {'store': str(store), 'problems': found,
                            'checked_at': None if receipt is None else receipt.get('checked_at'),
                            'checked_at_epoch': None if receipt is None else receipt.get('checked_at_epoch'),
                            'result': None if receipt is None else receipt.get('result')}
        problems.extend(f'{label}:{code}' for code in found)
    return _gate(problems, stores=per_store, window_seconds=window_seconds, evaluated_at=now)


def _after_receipt(status: dict[str, Any], receipt: dict[str, Any]) -> list[str]:
    """A verification that started after the receipt and did not end ``ok`` is the latest evidence: it wins."""
    try:
        started, checked = float(status.get('started_epoch')), float(receipt.get('checked_at_epoch'))
    except (TypeError, ValueError):
        return ['VERIFY_STATUS_UNREADABLE']
    if started <= checked + BOOT_TOLERANCE_SECONDS:
        return []
    if status.get('state') == 'VERIFYING':
        return ['LAST_VERIFICATION_INTERRUPTED']  # killed or timed out: the heartbeat stopped mid-check
    if status.get('state') == 'DONE' and status.get('result') != 'ok':
        return [f"LAST_VERIFICATION_FAILED:{str(status.get('result'))[:60]}"]
    if status.get('state') == 'DONE':
        return ['VERIFIED_OK_WITHOUT_RECEIPT']  # an ok check always writes its receipt first: inconsistent evidence
    return ['VERIFY_STATUS_UNKNOWN']


# ---------------------------------------------------------------------------------------------------- REL-8
def stream_readiness(supply: dict[str, Any] | None, *, required: list[tuple[str, str, str]] | None = None,
                     optional: list[tuple[str, str, str]] | None = None, observed_at: float | None = None,
                     baseline: dict[str, Any] | None = None) -> dict[str, Any]:
    """Per-stream release readiness from ``market_supply`` (the collector's own evidence).

    ``required``: (source, capability, symbol) streams the release-readiness policy needs; None means every stream
    the collector itself was asked for. ``baseline``: an earlier ``market_supply`` from the same collector run; known
    gaps counted since then are an unexpected capture gap. ``observed_at``: the wall clock when ``supply`` was read
    (epoch s, default now); a snapshot whose own ``updated_at`` is older than the stale limit by then is not evidence.
    """
    problems: list[str] = []
    if not isinstance(supply, dict) or not isinstance(supply.get('targets'), list):
        return _gate(['MARKET_SUPPLY_STATUS_MISSING'], streams={}, aggregate=None)
    read_at = time.time() if observed_at is None else float(observed_at)
    try:
        updated = float(supply['updated_at']) if supply.get('updated_at') is not None else None
    except (TypeError, ValueError):
        updated = None
        problems.append('SUPPLY_UPDATED_AT_UNREADABLE')
    observed = updated or None
    stale_after = supply.get('stale_after_seconds')
    providers = supply.get('providers') if isinstance(supply.get('providers'), dict) else {}
    writer = supply.get('writer') if isinstance(supply.get('writer'), dict) else None
    if not isinstance(stale_after, (int, float)) or stale_after <= 0:
        problems.append('STALE_THRESHOLD_UNKNOWN')
    if observed is None:
        problems.append('OBSERVATION_TIME_UNKNOWN')
    elif isinstance(stale_after, (int, float)) and stale_after > 0 and read_at - observed > stale_after:
        problems.append('SUPPLY_STATUS_STALE')  # a frozen or cached snapshot: its streams' freshness is its own
    if supply.get('reported_by') == 'HEADLESS_CHILD_EVIDENCE' and supply.get('reason') == 'SUPPLY_STATUS_EXPIRED':
        problems.append('SUPPLY_STATUS_EXPIRED')
    ingestion = _writer_problems(writer, baseline)
    problems.extend(ingestion)
    targets = {}
    for target in supply['targets']:
        key = (str(target.get('source')), str(target.get('capability')), str(target.get('symbol')))
        targets[key] = target
    wanted = [k for k, t in targets.items() if t.get('subscription_requested')] if required is None else list(map(tuple, required))
    optional_keys = set(map(tuple, optional or []))
    streams = {}
    for key in sorted(set(wanted) | optional_keys | set(targets)):
        is_required = key in wanted
        status, why = _stream(targets.get(key), providers.get(key[0]) if isinstance(providers, dict) else None,
                              stale_after, observed)
        if ingestion and status == READY:
            status, why = NOT_READY, 'INGESTION_FAILURE'
        streams[':'.join(key)] = {'source': key[0], 'capability': key[1], 'symbol': key[2], 'required': is_required,
                                  'status': status, 'reason': why, **_stream_evidence(targets.get(key), providers.get(key[0]), observed)}
        if is_required and status in (NOT_READY, UNKNOWN):
            problems.append(f"{':'.join(key)}:{status}:{why}")
    if not wanted:
        problems.append('NO_REQUIRED_STREAMS')
    return _gate(problems, streams=streams, aggregate=supply.get('state'), stale_after_seconds=stale_after,
                 observed_at=observed, writer={k: (writer or {}).get(k) for k in ('state', 'error', 'backlog', 'peak_backlog',
                                                                                   'known_gaps', 'unreconciled', 'ownership')},
                 ready=sum(1 for s in streams.values() if s['status'] == READY),
                 idle_expected=sum(1 for s in streams.values() if s['status'] == IDLE_EXPECTED))


def _writer_problems(writer: dict[str, Any] | None, baseline: dict[str, Any] | None) -> list[str]:
    if writer is None:
        return ['WRITER_STATUS_MISSING']
    found = []
    if writer.get('error'):
        found.append('WRITER_ERROR')
    if writer.get('state') != 'READY':
        found.append(f"WRITER_{writer.get('state') or 'STATE_UNKNOWN'}")
    if writer.get('ownership') not in (None, 'HELD'):
        found.append(f"WRITER_OWNERSHIP_{writer.get('ownership')}")
    if writer.get('unreconciled'):
        found.append('WRITER_UNRECONCILED_ROWS')
    base = (baseline or {}).get('writer') if isinstance(baseline, dict) else None
    if isinstance(base, dict):
        try:
            if int(writer.get('known_gaps')) > int(base.get('known_gaps')):
                found.append('UNEXPECTED_CAPTURE_GAP')
        except (TypeError, ValueError):
            found.append('CAPTURE_GAP_EVIDENCE_UNREADABLE')
    return found


def _stream(target: dict[str, Any] | None, provider: dict[str, Any] | None, stale_after: Any,
            observed: float | None) -> tuple[str, str | None]:
    if target is None:
        return UNKNOWN, 'STREAM_STATUS_MISSING'
    if not isinstance(provider, dict):
        return UNKNOWN, 'PROVIDER_STATUS_MISSING'
    session = provider.get('session') if isinstance(provider.get('session'), dict) else {}
    state = target.get('state')
    connected = provider.get('connection') in _CONNECTED and provider.get('available') is not False
    if not connected or provider.get('recovery_pending') or provider.get('maintenance'):
        return NOT_READY, f"PROVIDER_{provider.get('connection') or 'UNKNOWN'}"
    commit = target.get('last_commit_ns')
    received = target.get('last_received_ns')
    if observed is not None:
        for name, value in (('COMMIT', commit), ('RECEIVED', received)):
            if isinstance(value, (int, float)) and value / 1e9 > observed:
                return UNKNOWN, f'CONFLICTING_TIMESTAMPS:{name}_AFTER_OBSERVATION'
    if state == 'COLLECTING':
        if not target.get('committed_recently') or not isinstance(commit, (int, float)):
            return UNKNOWN, 'CONFLICTING_EVIDENCE:COLLECTING_WITHOUT_RECENT_COMMIT'
        if not isinstance(stale_after, (int, float)) or observed is None:
            return UNKNOWN, 'FRESHNESS_UNMEASURABLE'
        if observed - commit / 1e9 > stale_after:
            return UNKNOWN, 'CONFLICTING_EVIDENCE:COLLECTING_BUT_OLDER_THAN_STALE_LIMIT'
        if not target.get('subscription_active'):
            return UNKNOWN, 'CONFLICTING_EVIDENCE:COLLECTING_WITHOUT_SUBSCRIPTION'
        return READY, None
    if state == 'SESSION_CLOSED':
        # Legitimately idle, not healthy: allowed only with a live subscription, a connected provider, no
        # refusal reason, and a session that itself says no data is expected.
        if session.get('data_expected') is False and target.get('subscription_active') and not target.get('reason'):
            return IDLE_EXPECTED, f"MARKET_CLOSED:{session.get('label')}"
        return NOT_READY, 'SESSION_CLOSED_WITHOUT_IDLE_EVIDENCE'
    if state == 'STALE':
        return NOT_READY, 'STALE'
    if state == 'ACTIVE_NO_DATA':
        return (UNKNOWN, 'CALENDAR_UNAVAILABLE') if session.get('label') == 'CALENDAR_UNAVAILABLE' else (NOT_READY, 'NO_DATA')
    if state in ('BLOCKED', 'REFUSED'):
        return NOT_READY, f"{state}:{target.get('reason')}"
    return UNKNOWN, f'STATE_{state}'


def _stream_evidence(target: dict[str, Any] | None, provider: dict[str, Any] | None, observed: float | None) -> dict[str, Any]:
    target = target or {}
    provider = provider if isinstance(provider, dict) else {}
    commit = target.get('last_commit_ns')
    return {'collector_state': target.get('state'), 'collector_reason': target.get('reason'),
            'last_commit_ns': commit, 'last_received_ns': target.get('last_received_ns'),
            'commit_age_seconds': None if observed is None or not isinstance(commit, (int, float)) else round(observed - commit / 1e9, 3),
            'committed_recently': target.get('committed_recently'), 'subscription_active': target.get('subscription_active'),
            'provider_connection': provider.get('connection'), 'session': provider.get('session')}


# ---------------------------------------------------------------------------------------------------- resources
def resource_gate(processes: list[dict[str, Any]] | None, *, disk_free: dict[str, int | None], replaced_bytes: int,
                  memory_available: int | None, own_pid: int | None = None) -> dict[str, Any]:
    """No competing heavy disk work, enough free disk for pre-images and evidence, and enough free memory.

    ``processes``: [{'pid', 'command'}] from the process inventory; None when the inventory failed. Disk throughput
    is not measured on this machine: it is reported as a measurement gap and never assumed healthy; the gate relies
    on the absence of known competing I/O instead.
    """
    problems, competing = [], []
    if processes is None:
        problems.append('PROCESS_INVENTORY_UNAVAILABLE')
    else:
        for row in processes:
            if own_pid is not None and row.get('pid') == own_pid:
                continue
            command = ' ' + str(row.get('command') or '').lower().replace('/', '\\').replace('"', '')
            for needle, kind in COMPETING_IO:
                if needle in command:
                    competing.append({'pid': row.get('pid'), 'kind': kind, 'command': command.strip()[:160]})
                    break
        problems.extend(sorted({f"COMPETING_IO:{c['kind']}" for c in competing}))
    for drive, minimum in MIN_FREE_BYTES.items():
        free = disk_free.get(drive)
        if free is None:
            problems.append(f'DISK_{drive}_FREE_UNMEASURED')
        elif free < minimum + (SCRATCH_MULTIPLE * replaced_bytes if drive == 'D' else 0):
            problems.append(f'LOW_DISK_{drive}')
    if memory_available is None:
        problems.append('MEMORY_UNMEASURED')
    elif memory_available < MIN_AVAILABLE_MEMORY_BYTES:
        problems.append('LOW_MEMORY')
    return _gate(problems, competing=competing, disk_free=disk_free, scratch_needed_bytes=SCRATCH_MULTIPLE * replaced_bytes,
                 memory_available=memory_available, disk_throughput='NOT_MEASURED_NO_COUNTER_SOURCE')


def available_memory() -> int | None:
    """Free physical memory (Windows GlobalMemoryStatusEx), or None when it cannot be read."""
    if os.name != 'nt':
        return None
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong), ('total_phys', ctypes.c_ulonglong),
                    ('avail_phys', ctypes.c_ulonglong), ('total_page', ctypes.c_ulonglong), ('avail_page', ctypes.c_ulonglong),
                    ('total_virtual', ctypes.c_ulonglong), ('avail_virtual', ctypes.c_ulonglong),
                    ('avail_extended', ctypes.c_ulonglong)]
    status = Status()
    status.length = ctypes.sizeof(Status)
    try:
        return int(status.avail_phys) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else None
    except (AttributeError, OSError):
        return None


# ---------------------------------------------------------------------------------------------------- identity
def candidate_gate(*, serving_expected: str, serving_build: dict[str, Any] | None,
                   packages: list[dict[str, Any]]) -> dict[str, Any]:
    """The serving tree is the expected revision and unchanged since its build; the packages form one chain from it.

    ``packages``: [{'name', 'manifest': RC_MANIFEST dict, 'manifest_sha256', 'verify': apply_release.verify problems
    for the first package (None for later ones, which are verified against the tree the previous one leaves)}]."""
    problems = []
    if not isinstance(serving_build, dict) or serving_build.get('status') != 'MATCH':
        problems.append(f"SERVING_TREE_NOT_VERIFIED:{(serving_build or {}).get('status')}")
    elif serving_build.get('source_revision') != serving_expected:
        problems.append('SERVING_REVISION_CHANGED')
    if not packages:
        problems.append('NO_PACKAGES')
    previous = serving_expected
    for index, package in enumerate(packages):
        manifest = package.get('manifest') or {}
        if not re.fullmatch(r'[0-9a-f]{40}', str(manifest.get('commit') or '')):
            problems.append(f"{package.get('name')}:COMMIT_INVALID")
        if manifest.get('baseline_commit') not in (None, previous):
            problems.append(f"{package.get('name')}:BASELINE_IS_NOT_{previous[:8]}")
        if manifest.get('conflicts'):
            problems.append(f"{package.get('name')}:UNRESOLVED_CONFLICTS")
        if index == 0 and package.get('verify'):
            problems.append(f"{package.get('name')}:TARGET_DOES_NOT_MATCH_PREIMAGES")
        previous = manifest.get('commit') or previous
    return _gate(problems, serving_expected=serving_expected, final_revision=previous)


def acceptance_gate(record: dict[str, Any] | None, *, final_revision: str, harness_identity_sha256: str) -> dict[str, Any]:
    """Canonical acceptance evidence for the exact final revision under the active harness identity."""
    if not isinstance(record, dict):
        return _gate(['ACCEPTANCE_RECORD_MISSING'])
    problems = []
    if record.get('candidate_revision') != final_revision:
        problems.append('ACCEPTANCE_FOR_ANOTHER_REVISION')
    if record.get('accepted') is not True:
        problems.append('CANDIDATE_NOT_ACCEPTED')
    if record.get('harness_identity_sha256') != harness_identity_sha256:
        problems.append('ACCEPTANCE_UNDER_ANOTHER_HARNESS_IDENTITY')
    return _gate(problems, record=record)


def rollback_plan_gate(manifests: list[dict[str, Any]], *, backup_verified: bool) -> dict[str, Any]:
    """Before installing: every package declares its schema compatibility, and a schema-changing release has a
    verified state backup (backup_state.py) because its rollback may be refused (apply_release.rollback_eligibility)."""
    problems, migrating = [], False
    for manifest in manifests:
        declaration = manifest.get('schema_compatibility')
        if not isinstance(declaration, dict):
            problems.append(f"{manifest.get('release')}:SCHEMA_COMPATIBILITY_UNDECLARED")
            continue
        if declaration.get('migrations') or declaration.get('store_schema_after') != declaration.get('store_schema_before'):
            migrating = True
        if declaration.get('older_reader_compatible') is not True:
            migrating = True
    if migrating and not backup_verified:
        problems.append('SCHEMA_RELEASE_NEEDS_VERIFIED_BACKUP')
    return _gate(problems, schema_changing=migrating)


def keeper_gate(keeper_state: dict[str, Any] | None, *, now: float, task: dict[str, Any] | None) -> dict[str, Any]:
    """The independent keeper is supervising (resume_paper.py's rule) and its scheduled task exists and is enabled."""
    problems = []
    if not isinstance(keeper_state, dict):
        problems.append('KEEPER_STATE_UNREADABLE')
    else:
        try:
            age = now - float(keeper_state['heartbeat_epoch'])
        except (KeyError, TypeError, ValueError):
            age = None
        if age is None or age >= 120:
            problems.append('KEEPER_HEARTBEAT_STALE')
        if keeper_state.get('paused'):
            problems.append('KEEPER_ALREADY_PAUSED')
    if not isinstance(task, dict) or task.get('enabled') is not True:
        problems.append('KEEPER_TASK_NOT_ENABLED')
    return _gate(problems)


def account_gate(checkpoint: dict[str, Any] | None, paper: dict[str, Any] | None, *, account_id: str, policy_id: str,
                 flat_problems: Callable[[dict[str, Any]], list[str]]) -> dict[str, Any]:
    """Paused by the established procedure, flat, no working order or unresolved intent, the known policy."""
    problems = []
    if not isinstance(checkpoint, dict) or checkpoint.get('status') != 'COMPLETE':
        problems.append('FINANCIAL_CHECKPOINT_INCOMPLETE')
    else:
        if checkpoint.get('account_id') != account_id:
            problems.append('ACCOUNT_CHANGED')
        problems.extend(flat_problems(checkpoint))
        if (checkpoint.get('controller') or {}).get('policy_id') != policy_id:
            problems.append('PAPER_POLICY_CHANGED')
    if not isinstance(paper, dict):
        problems.append('PAPER_STATUS_UNREADABLE')
    else:
        if paper.get('desired_state') != 'STOPPED' or paper.get('status') != 'STOPPED' or paper.get('worker_alive'):
            problems.append('PAPER_NOT_PAUSED')
        if paper.get('open_positions') or paper.get('positions') or paper.get('working_orders') or paper.get('carry_pending'):
            problems.append('PAPER_NOT_FLAT')
        if paper.get('emergency'):
            problems.append('EMERGENCY_LATCHED')
        if paper.get('policy_id') != policy_id:
            problems.append('PAPER_POLICY_CHANGED')
    return _gate(sorted(set(problems)))


def hold_gate(hold_record: Path | None) -> dict[str, Any]:
    """The H-1a hold is lifted only by the founder editing its record's first ``Status:`` line to say LIFTED. ACTIVE,
    any other wording, an unreadable record or no record named refuses."""
    if hold_record is None:
        return _gate(['HOLD_RECORD_NOT_NAMED'])
    try:
        text = Path(hold_record).read_text(encoding='utf-8')
    except OSError:
        return _gate(['HOLD_RECORD_UNREADABLE'])
    found = re.search(r'^[\s*_>#-]*Status[*_\s]*:[*_\s]*([A-Za-z]+)', text, re.MULTILINE | re.IGNORECASE)
    status = found.group(1).upper() if found else None
    if status == 'LIFTED':
        return _gate([], hold='LIFTED')
    if status == 'ACTIVE':
        return _gate(['HOLD_H1A_ACTIVE'], hold='ACTIVE')
    return _gate([f'HOLD_STATUS_UNRECOGNISED:{status}'], hold=status)


GATE_ORDER = ('candidate', 'acceptance', 'receipts', 'streams', 'account', 'resources', 'rollback_plan', 'keeper', 'hold')


def evaluate(gates: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """GO only when every named gate is present and passes; a missing gate is a refusal."""
    missing = [name for name in GATE_ORDER if name not in gates]
    failed = [name for name in GATE_ORDER if name in gates and not gates[name].get('pass')]
    decision = 'GO' if not missing and not failed else 'REFUSED'
    record = {'schema': 'imp-release-preflight/1', 'decision': decision, 'failed': failed, 'missing': missing,
              'problems': {name: gates[name].get('problems') for name in failed}, 'gates': gates}
    record['sha256'] = hashlib.sha256(json.dumps(record, sort_keys=True, default=str).encode('utf-8')).hexdigest()
    return record
