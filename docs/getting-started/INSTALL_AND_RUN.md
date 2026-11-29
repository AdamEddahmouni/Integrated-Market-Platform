# Installing and running IMP

Everything below uses paths relative to the cloned repository. Nothing depends on the author's drives, folders, virtual
environments or API keys. Section 6 says what has actually been verified and where.

## 1. Requirements

| Requirement | Why | Check |
|---|---|---|
| Windows 10 or 11 | The launcher and `.cmd` scripts are Windows-specific (Path A also works on Linux/macOS, not yet verified) | — |
| **CPython 3.11** (python.org installer, with the `py` launcher) | Backend runtime; setup refuses other versions | `py -3.11 --version` |
| **Node.js 24 or newer** with npm (Path B only) | User interface (Vite/React) | `node --version` |
| **Git** | The demo launcher records the source revision with `git rev-parse HEAD`; a ZIP download fails that check | `git --version` |
| Internet access during setup only | `pip install` and `npm ci` download dependencies | — |
| About 1.5 GB free disk | Source, `.venv`, `ui\node_modules` | — |
| A short clone folder (full path under 80 characters, for example `C:\src\Integrated-Market-Platform`) | Some tracked paths are 197 characters long, and the virtual environment adds deep paths of its own; Windows limits a path to 260 characters unless long paths are enabled | — |

No API key, broker account, database or paid AI provider is needed. The demo makes **no** outbound network connections:
both demo backends install a network guard, and the launcher refuses to report READY unless a test connection is
actually denied.

## 2. Get the code

Clone into a short folder. `-c core.longpaths=true` lets Git check out the longest file names on Windows; without it
the clone stops with `Filename too long` unless the folder path is under about 50 characters. The GitHub Desktop
default folder (`C:\Users\<you>\Documents\GitHub\...`) works only with long paths enabled in Git
(`git config --global core.longpaths true` before cloning).

```powershell
mkdir C:\src -Force
```
```powershell
cd C:\src
```
```powershell
git clone -c core.longpaths=true https://github.com/AdamEddahmouni/Integrated-Market-Platform.git
```
```powershell
cd Integrated-Market-Platform\projects\integrated-market-platform
```

Run every later command from `projects\integrated-market-platform`.

## 3. Path A: run the code examples and tests (Python only, about 5 minutes)

```powershell
py -3.11 -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-academic.txt
```
```powershell
.\.venv\Scripts\python.exe examples\ist495\run_all.py
```

Expected: eight sections of output and the final line `All examples passed.` (about 25 seconds; example 6 takes most of
it). What each example shows is in [examples/ist495/README.md](../../projects/integrated-market-platform/examples/ist495/README.md).

Focused tests for each code set (about 90 seconds):

```powershell
$env:PYTHONPATH = "src"; .\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\demo_launcher tests\order_flow\test_order_flow_engine.py tests\trading_correctness\test_cvd_session.py tests\order_flow\test_order_book_sequence.py tests\short_intelligence tests\platform\test_screener_s8.py tests\intelligence\test_action_decision.py tests\trading_correctness\test_paper_exact_boundaries.py tests\execution\test_fill_model_provenance.py tests\portfolio\test_valuation.py
```

Expected: every test passes.

## 4. Path B: the full demonstration with the user interface (about 15 minutes)

1. Set up the environment (creates `.venv`, installs the Python packages, runs `npm ci` in `ui\`):

   ```powershell
   py -3.11 tools\platform\bootstrap.py setup --root .
   ```

2. Check prerequisites. This reports Python, Node, the source revision, the fixture project, free space, the network
   guard and port availability, and changes nothing:

   ```powershell
   .\.venv\Scripts\python.exe tools\demo_session12\launch_demo.py doctor
   ```

3. Start the demo. A fresh start generates the controlled scenario (AAPL win, NVDA loss, MSFT flat, AMD refused) in a
   new local state folder under `projects\.demo-package\`:

   ```powershell
   .\.venv\Scripts\python.exe tools\demo_session12\launch_demo.py start
   ```

4. Open, **using `localhost`** (the UI servers listen on IPv6):
   - `http://localhost:5181/screener`: Screener, market workspace, CVD and Level 2
   - `http://localhost:5182/command`: Paper Command (autonomous controller history)
   - `http://localhost:5182/portfolio`: Portfolio

5. Stop it when finished:

   ```powershell
   .\.venv\Scripts\python.exe tools\demo_session12\launch_demo.py stop
   ```

Ports used: 8791, 8792 (backends, 127.0.0.1 only) and 5181, 5182 (UI). If one is busy, `doctor` says so. Other ports can
be set with `IMP_DEMO_REPLAY_PORT`, `IMP_DEMO_PAPER_PORT`, `IMP_DEMO_REPLAY_UI_PORT` and `IMP_DEMO_PAPER_UI_PORT`.

The `SETUP_PLATFORM.cmd`, `START_PLATFORM.cmd` and `STOP_PLATFORM.cmd` files at the repository root start the full
local platform (not the controlled demo) through `projects\integrated-market-platform`. They are thin wrappers.

## 5. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `Filename too long` and `unable to checkout working tree` during `git clone` | The clone folder's path is too long for Windows. Delete the folder and clone again into `C:\src` with `-c core.longpaths=true` (section 2). |
| `ensurepip ... returned non-zero exit status 1` from `py -3.11 -m venv .venv` | Same cause: pip's own files are too deep for the folder you cloned into. Clone into a folder whose path is under 80 characters. |
| `source identity unavailable` from `doctor` | The folder is not a git checkout. Clone with git instead of downloading a ZIP. |
| `controlled fixture (short-squeeze-project) missing` | `projects\short-squeeze-project\` must sit beside `integrated-market-platform\`. |
| `The Python executable on PATH is not CPython 3.11` | Install Python 3.11 from python.org and use `py -3.11`. |
| `npm is required` | Install Node.js 24+ and reopen PowerShell. |
| `http://127.0.0.1:5181` refuses | Use `http://localhost:5181`. |
| NVDA workspace is empty | Open it from the Screener: click the NVDA row, then **Open Instrument**. |

## 6. Verification status

| Check | Where | Result |
|---|---|---|
| Path A in a fresh clone with a brand-new `.venv` | Author's workstation, isolated folder, no API keys | PASS on 2026-11-29: all 8 examples OK; the pytest command above 273 passed. Details in [LIMITATIONS.md](../LIMITATIONS.md) |
| Clone folder length (Windows long paths off, as by default) | Author's workstation, fresh clones | 50-character folder: PASS without the flag. 61 characters without the flag: the clone fails (`Filename too long`). 65 characters with `-c core.longpaths=true`: Path A PASS. 106 characters with the flag: the clone works but `venv` fails in `ensurepip` |
| Path B, full demo | Author's workstation (the recorded demonstration, 2026-11-25) | PASS on the recording build |
| Path A and Path B on a GitHub-hosted `windows-2025` runner | [Windows Clean Install](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890563), commit `b2f6d65db49a655fdf811872e2f01afbb7d7a459` | PASS on 2026-11-29. Path A created a fresh virtual environment, installed the academic requirements, checked the synthetic replay, ran all eight examples, and ran the focused tests. Path B installed Python and Node.js, ran bootstrap, `doctor`, demo start, HTTP probes of `localhost:5181` and `localhost:5182`, and demo stop. No personal API keys were used. The probes are not a person using the browser |
| Path A or B by a separate person on their own computer | — | Not demonstrated. The hosted runner is a separate machine. It is not a professor or assistant following this page by hand |
