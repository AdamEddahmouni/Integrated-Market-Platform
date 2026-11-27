"""Launcher-owned process tracking for the isolated product demonstration.

This module is the safety boundary between the demo launcher and the host
machine.  It never terminates a process unless its identity is positively
established against a record written by this launcher in this session.

Identity is proved with four independent signals (all of which must match):

* PID,
* Windows creation FILETIME (defeats PID reuse),
* resolved executable path, and
* command line containing the launcher's unique session token.

A listener's port is recorded as an *expected* attribute, never as the basis
for ownership.  Occupied ports owned by anything else are reported, not
killed.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MANIFEST_SCHEMA = "imp-demo-ownership/1.0.0"

_QUERY_PS = r"""
$ErrorActionPreference = 'Stop'
$target = [int]$env:IMP_DEMO_QUERY_PID
$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$target" -ErrorAction SilentlyContinue
if (-not $proc) { Write-Output '{}'; exit 0 }
$ports = @(Get-NetTCPConnection -OwningProcess $target -State Listen -ErrorAction SilentlyContinue |
           ForEach-Object { [int]$_.LocalPort })
$out = [pscustomobject]@{
  pid      = [int]$proc.ProcessId
  filetime = [string]$proc.CreationDate.ToFileTimeUtc()
  exe      = [string]$proc.ExecutablePath
  cmd      = [string]$proc.CommandLine
  ports    = @($ports)
}
$out | ConvertTo-Json -Compress -Depth 4
"""

_STOP_PS = r"""
$ErrorActionPreference = 'Stop'
$target = [int]$env:IMP_DEMO_QUERY_PID
$force = $env:IMP_DEMO_STOP_FORCE -eq '1'
Stop-Process -Id $target -Force:$force -ErrorAction SilentlyContinue
if (Get-Process -Id $target -ErrorAction SilentlyContinue) { exit 2 }
exit 0
"""

_LISTENERS_PS = r"""
$ErrorActionPreference = 'Stop'
$target = [int]$env:IMP_DEMO_QUERY_PORT
@(Get-NetTCPConnection -LocalPort $target -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { [int]$_.OwningProcess }) | ConvertTo-Json -Compress
"""


class OwnershipError(RuntimeError):
    """Base class for a refused ownership operation."""


class PortConflictError(OwnershipError):
    """An expected port is occupied by a process we do not own."""


class OwnershipVerificationError(OwnershipError):
    """A recorded process no longer matches its recorded identity."""


@dataclass
class ProcessRecord:
    role: str
    pid: int
    filetime: str
    exe: str
    command_line: str
    launcher_session: str
    expected_port: int
    working_directory: str = ""
    state_dir: str = ""
    fingerprint: str = ""

    def canonical(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "pid": int(self.pid),
            "filetime": str(self.filetime),
            "exe": str(self.exe),
            "command_line": self.command_line,
            "launcher_session": self.launcher_session,
            "expected_port": int(self.expected_port),
        }

    def compute_fingerprint(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    def seal(self) -> "ProcessRecord":
        self.fingerprint = self.compute_fingerprint()
        return self


@dataclass
class OwnershipManifest:
    path: Path
    schema: str = MANIFEST_SCHEMA
    session: str = ""
    started_utc: str = ""
    source_head: str = ""
    package_root: str = ""
    state_dir: str = ""
    records: list[ProcessRecord] = field(default_factory=list)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": self.schema,
            "session": self.session,
            "started_utc": self.started_utc,
            "source_head": self.source_head,
            "package_root": self.package_root,
            "state_dir": self.state_dir,
            "records": [asdict(r) for r in self.records],
        }
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    @classmethod
    def load(cls, path: Path) -> "OwnershipManifest":
        if not path.is_file():
            return cls(path=path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema") != MANIFEST_SCHEMA:
            raise OwnershipError(f"unsupported ownership manifest schema at {path}")
        records = [ProcessRecord(**r) for r in payload.get("records", [])]
        return cls(
            path=path,
            session=payload.get("session", ""),
            started_utc=payload.get("started_utc", ""),
            source_head=payload.get("source_head", ""),
            package_root=payload.get("package_root", ""),
            state_dir=payload.get("state_dir", ""),
            records=records,
        )

    def record_for(self, role: str) -> ProcessRecord | None:
        return next((r for r in self.records if r.role == role), None)

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()


def new_session_id() -> str:
    return uuid.uuid4().hex


def _run_powershell(script: str, *, env: dict[str, str] | None = None) -> str:
    child_env = os.environ.copy()
    child_env.update(env or {})
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=child_env,
        capture_output=True,
        text=True,
        timeout=45,
        check=False,
    )
    if completed.returncode != 0:
        raise OwnershipError(f"process introspection failed: {completed.stderr.strip()[:400]}")
    return completed.stdout.strip()


def query_process(pid: int) -> dict[str, Any] | None:
    """Return live identity for *pid* or None when it no longer exists."""
    raw = _run_powershell(_QUERY_PS, env={"IMP_DEMO_QUERY_PID": str(int(pid))})
    if not raw or raw == "{}":
        return None
    data = json.loads(raw)
    return data if data.get("pid") else None


def listening_pids(port: int) -> list[int]:
    raw = _run_powershell(_LISTENERS_PS, env={"IMP_DEMO_QUERY_PORT": str(int(port))})
    if not raw:
        return []
    parsed = json.loads(raw)
    if isinstance(parsed, int):
        parsed = [parsed]
    return [int(p) for p in parsed]


def record_process(
    *,
    role: str,
    pid: int,
    launcher_session: str,
    expected_port: int,
    working_directory: str = "",
    state_dir: str = "",
    source_head: str = "",
    package_root: str = "",
) -> ProcessRecord:
    """Capture and verify the identity of a process just launched by us."""
    # A freshly spawned process can briefly report incomplete WMI fields on
    # Windows; retry briefly before declaring the launch unrecordable.
    live = None
    for _attempt in range(10):
        live = query_process(pid)
        if live and live.get("filetime") and live.get("exe") and launcher_session in str(live.get("cmd", "") or ""):
            break
        time.sleep(0.25)
    if live is None:
        raise OwnershipError(f"{role}: process {pid} exited before it could be recorded")
    record = ProcessRecord(
        role=role,
        pid=int(pid),
        filetime=str(live.get("filetime", "")),
        exe=str(live.get("exe", "") or ""),
        command_line=str(live.get("cmd", "") or ""),
        launcher_session=launcher_session,
        expected_port=int(expected_port),
        working_directory=str(working_directory),
        state_dir=str(state_dir),
    )
    if launcher_session not in record.command_line:
        raise OwnershipError(f"{role}: launched process does not carry the session token")
    if not record.filetime or not record.exe:
        raise OwnershipError(f"{role}: unable to establish process identity")
    return record.seal()


def verify(record: ProcessRecord, *, check_port: bool = True) -> tuple[bool, str]:
    """Positively establish that the recorded process is still the same one."""
    if record.fingerprint and record.fingerprint != record.compute_fingerprint():
        return False, "record fingerprint mismatch (tampered or stale manifest)"
    live = query_process(record.pid)
    if live is None:
        return False, f"pid {record.pid} is no longer running"
    if str(live.get("filetime", "")) != record.filetime:
        return False, f"pid {record.pid} creation time differs (PID reuse)"
    live_exe = str(live.get("exe", "") or "")
    if live_exe.casefold() != record.exe.casefold():
        return False, f"pid {record.pid} executable differs: {live_exe!r}"
    live_cmd = str(live.get("cmd", "") or "")
    if live_cmd != record.command_line:
        return False, f"pid {record.pid} command line differs"
    if record.launcher_session not in live_cmd:
        return False, f"pid {record.pid} is missing launcher session token"
    if check_port:
        # The listener's owning PID can differ from the PID returned by the
        # process launcher on some Windows sandboxes.  Ownership of the *port*
        # is therefore proved by the unique launcher session token in the
        # listener's command line, not by a raw PID comparison.
        owners = listening_pids(record.expected_port)
        if not owners:
            return False, f"no listener on expected loopback port {record.expected_port}"
        token_owners = []
        for owner_pid in owners:
            owner = query_process(owner_pid)
            if owner and record.launcher_session in str(owner.get("cmd", "") or ""):
                token_owners.append(owner_pid)
        if not token_owners:
            return False, (
                f"listener on port {record.expected_port} does not carry launcher session token"
            )
    return True, "verified"


def assert_port_free_for_launch(port: int, manifest: OwnershipManifest) -> None:
    """Refuse to touch any listener we cannot positively attribute to ourselves."""
    for pid in listening_pids(port):
        owned = False
        listener = query_process(pid)
        listener_cmd = str((listener or {}).get("cmd", "") or "")
        for record in manifest.records:
            if record.expected_port != port:
                continue
            ok, _reason = verify(record)
            if ok and record.launcher_session and record.launcher_session in listener_cmd:
                owned = True
                break
        if not owned:
            raise PortConflictError(
                f"port {port} is occupied by pid {pid}, which is not an owned demo process; "
                "refusing to stop it (configure an alternative port or stop it explicitly)"
            )


def terminate_owned(record: ProcessRecord, *, timeout_seconds: float = 8.0) -> tuple[bool, str]:
    """Terminate a process only after positively re-establishing ownership."""
    ok, reason = verify(record, check_port=False)
    if not ok:
        return False, f"refusing to stop {record.role}: {reason}"
    try:
        _run_powershell(_STOP_PS, env={"IMP_DEMO_QUERY_PID": str(record.pid), "IMP_DEMO_STOP_FORCE": "0"})
    except OwnershipError:
        pass
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if query_process(record.pid) is None:
            return True, f"{record.role} pid {record.pid} stopped"
        time.sleep(0.2)
    # Re-verify before escalating to a forced stop.
    ok, reason = verify(record, check_port=False)
    if not ok:
        return False, f"refusing forced stop of {record.role}: {reason}"
    _run_powershell(_STOP_PS, env={"IMP_DEMO_QUERY_PID": str(record.pid), "IMP_DEMO_STOP_FORCE": "1"})
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if query_process(record.pid) is None:
            return True, f"{record.role} pid {record.pid} stopped (forced)"
        time.sleep(0.2)
    return False, f"{record.role} pid {record.pid} did not exit"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
