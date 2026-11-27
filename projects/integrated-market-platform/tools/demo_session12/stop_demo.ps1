# Stop ONLY processes positively recorded by this launcher in this session.
#
# Port numbers are never used as an ownership signal. Every termination is
# preceded by a re-verification of PID + creation FILETIME + executable path +
# command-line session token. Unrelated listeners are reported and left running.
#
# Execution policy: see start_demo.ps1. The direct equivalent is:
#   python tools/demo_session12/launch_demo.py stop
[CmdletBinding()]
param([string[]] $Extra = @())

$ErrorActionPreference = 'Stop'
$tools = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = $env:IMP_DEMO_PYTHON
if (-not $py) { $py = (Get-Command python.exe -ErrorAction SilentlyContinue).Source }
if (-not $py) { throw 'Set IMP_DEMO_PYTHON to the project interpreter (no global policy change required).' }

& $py -B (Join-Path $tools 'launch_demo.py') stop @Extra
exit $LASTEXITCODE
