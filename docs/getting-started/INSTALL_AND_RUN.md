# Installing and running IMP

[Documentation](../README.md) · [Validation status](../public/VALIDATION.md) · [Product gallery](../media/showcase/README.md)

Choose **Path A** for eight runnable research examples using Python only, or **Path B** for the interactive workstation demonstration. Both use a Git checkout and controlled inputs without personal API keys, a broker account or a paid AI provider.

The commands on this page use Windows PowerShell. The examples and manually launched browser demo were also verified on Debian 13. Follow the [Linux examples and manual demo](LINUX_DEMO.md) for that setup. macOS remains unverified.

## 1. Requirements

| Requirement | Why | Check |
|---|---|---|
| Windows 10 or 11 | The bundled one-command launcher and `.cmd` wrappers use Windows process ownership. The hosted check ran on Windows Server 2025. | — |
| **CPython 3.11** (python.org installer, with the `py` launcher) | Backend runtime; setup refuses other versions | `py -3.11 --version` |
| **Node.js 24 or newer** with npm (Path B only) | User interface (Vite/React) | `node --version` |
| **Git** | The demo launcher records the revision from a Git checkout using `git rev-parse HEAD`. | `git --version` |
| Internet access during setup only | `pip install` and `npm ci` download dependencies | — |
| About 1.5 GB free disk | Source, `.venv`, `ui\node_modules` | — |
| A short clone folder (full path under 80 characters, for example `C:\src\Integrated-Market-Platform`) | Some tracked paths are 197 characters long, and the virtual environment adds deep paths of its own; Windows limits a path to 260 characters unless long paths are enabled | — |

Both controlled demo backends install a network guard. The Windows launcher reports `READY` only after a probe confirms that the guard denied an outbound connection.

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

Expect eight sections of output followed by `All examples passed.` The examples took about 25 seconds on the author’s workstation, with most of the time spent on the controller scenario. [Example guide and expected results](../../projects/integrated-market-platform/examples/ist495/README.md)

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

The root `SETUP_PLATFORM.cmd`, `START_PLATFORM.cmd` and `STOP_PLATFORM.cmd` files operate the general local platform. For a manual launch, use the [tested Debian procedure](LINUX_DEMO.md). The [demonstration engineering runbook](../../projects/integrated-market-platform/tools/demo_session12/README.md#manual-fallback-four-terminals) records the original manual launch design and its development-workstation paths.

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

| Environment | Verified behavior |
|---|---|
| GitHub-hosted `windows-2025`, 2026-11-29 | Path A passed the synthetic replay check, eight examples and focused tests. Path B passed setup, startup, HTTP endpoint probes and shutdown. [Release tag run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890563) · [Audited main run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46282370150) |
| Author’s Windows workstation | Eight examples and 273 focused tests passed on November 29. A November 25 recording covered an interactive walkthrough. [Run scope and Windows constraints](../LIMITATIONS.md#what-has-been-verified-and-where) |
| Debian 13 cloud workspace, source `fedad100` | Eight examples passed. The manual demo rendered Screener, Paper Command and Portfolio in Chromium. Some Windows-specific tests require Windows process ownership behavior. [Linux setup](LINUX_DEMO.md) · [Validation details](../public/VALIDATION.md#debian-cloud-check) |

Hosted Windows startup used HTTP probes. An independent manual walkthrough on a separate computer remains unverified. [Revision-specific results and limitations](../public/VALIDATION.md)
