# Start the isolated Session 12 demo via the ownership-safe orchestrator.
#
# This wrapper does NOT terminate listeners by port. All process identity,
# network-isolation, state-reset and readiness checks live in launch_demo.py.
#
# Execution policy: invoking a .ps1 file may require a process-scoped override,
# e.g.  powershell.exe -NoProfile -ExecutionPolicy Bypass -File start_demo.ps1
# That flag affects only that single process; it never changes machine or user
# policy. Callers who want no PowerShell policy involvement may run the
# equivalent directly:
#   python tools/demo_session12/launch_demo.py start
[CmdletBinding()]
param([string[]] $Extra = @())

$ErrorActionPreference = 'Stop'
$tools = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = $env:IMP_DEMO_PYTHON
if (-not $py) { $py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source }
if (-not $py) { throw 'Set IMP_DEMO_PYTHON to the project interpreter (no global policy change required).' }

& $py -B (Join-Path $tools 'launch_demo.py') start @Extra
exit $LASTEXITCODE
