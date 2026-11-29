# Integrated Market Platform

![Penn State Research Internship](https://img.shields.io/badge/Penn%20State-Research%20Internship-1E407C)
![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)
![Python 3.11](https://img.shields.io/badge/python-3.11-3776AB)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6)
![React 18](https://img.shields.io/badge/React-18-61DAFB)
![Quantitative Research](https://img.shields.io/badge/quantitative-research-6A1B9A)
![Paper Trading](https://img.shields.io/badge/paper-trading-2E7D32)

An integrated market intelligence, quantitative research and AI-assisted paper trading platform developed during my
Penn State research internship. It began as short-squeeze research and grew into a local system for market data,
evidence-checked analysis, order flow, risk checks, and simulated trading. The short-squeeze engine remains in
[`projects/short-squeeze-project`](projects/short-squeeze-project/).

![Paper Command page in the controlled demo](projects/integrated-market-platform/docs/demo-assets/session12/DEMO-PAPER-COMMAND-SESSION12.jpeg)

*Paper Command page, captured from the controlled demo on 2026-11-25 with the recorded BIYA replay data, no real
money. This public repository replays a labelled synthetic stand-in for those bars instead
([why](docs/reproducibility/BRING_YOUR_OWN_DATA.md)), so prices in your own run will differ. This 2026-11-25
capture does not include the 2026-11-27 Paper layout changes. The 2026-11-29 captures further down show the
controlled-fixture workspace and a saved simulated execution trace. More
captures are in [the demo assets folder](projects/integrated-market-platform/docs/demo-assets/session12/).*

Nothing here places real trades. Paper mode only simulates fills, and Live mode only observes. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for what is unfinished, what a hosted Windows runner has already executed, and what still needs a person at a browser. Limits recorded outside that page are in [docs/history/PRESERVED-CONSTRAINTS.md](docs/history/PRESERVED-CONSTRAINTS.md).

## Quick Start

You need CPython 3.11 and Git. The commands below are for Windows PowerShell, the only platform I have tested. The
quickest check runs the eight examples documented in
[examples/ist495/README.md](projects/integrated-market-platform/examples/ist495/README.md). They use
the real application code on small, fixed inputs, with no network, server, account or API key.

Clone into a short folder such as `C:\src`. A few data files have paths of nearly 200 characters, and Windows limits
a full path to 260 characters unless long paths are enabled, so keep the clone's folder path under 80 characters and
keep `-c core.longpaths=true` in the clone command.

```powershell
mkdir C:\src -Force
cd C:\src
git clone -c core.longpaths=true https://github.com/AdamEddahmouni/Integrated-Market-Platform.git
cd Integrated-Market-Platform\projects\integrated-market-platform
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-academic.txt
.\.venv\Scripts\python.exe examples\ist495\run_all.py
```

All eight should print `OK`. On the fixed inputs, example 6 should end with realized P&L $8.00 and equity $100,008.00.

To run the focused tests and the full browser demo, follow
[docs/getting-started/INSTALL_AND_RUN.md](docs/getting-started/INSTALL_AND_RUN.md). The eight examples need only
Python 3.11. The browser demo also needs Node.js 24. A GitHub-hosted Windows runner has completed both the example
path and the controlled demo startup, including HTTP checks of the two UI servers. That run is not a person clicking
through the browser. The workflow is
[Windows Clean Install](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890563).

## Features

Each item below is backed by code in this repository and by a runnable example or a recorded demo scenario.

- **Stock screener.** Filter and sort a US equity universe, with relative volume, float, short float and other
  columns. Example 1 runs the screener fixture.
- **Short-squeeze research.** A state model (`BASELINE`, `ARMED`, `IGNITION_WATCH`, `UNEVALUABLE`) that reports
  which rules passed and refuses to invent a probability when evidence is missing. Example 2.
- **Order flow and CVD.** Trades are classified buy or sell by the Lee-Ready and tick rules, with a confidence for
  each, and summed into cumulative volume delta. Example 3.
- **Level 2 order book.** A book engine that rebuilds depth from updates and invalidates itself on a sequence gap
  instead of showing a wrong book. Example 4.
- **AI decision gate.** Model proposals are checked against the evidence they cite. Unknown evidence, dollar amounts,
  invented state and stale quotes are refused. Example 5.
- **Autonomous Paper trading.** A controller that enters, holds and exits Paper positions on its own, within limits.
  Example 6 re-runs the scenario the demo account was built from.
- **Risk checks.** Orders that exceed the position or cash on hand are refused, and Paper orders can't reach a Live
  ledger. Example 7.
- **Portfolio accounting.** Exact decimal P&L and equity, with binary float prices refused. Example 8.
- **Research workstation UI.** A React app with Demo, Paper and Live modes, instrument workspaces, charts, CVD, Level 2
  and order flow panels. The navigation wraps at split-screen widths. Paper decisions and execution traces put
  the saved reasoning and order stages first, with identifiers and JSON under Technical details.

| Screener | CVD and order flow |
|---|---|
| ![Stock screener](projects/integrated-market-platform/docs/demo-assets/session12/DEMO-STOCK-DISCOVERY-SESSION12.jpeg) | ![CVD and order flow panels](projects/integrated-market-platform/docs/demo-assets/session12/DEMO-CVD-ORDERFLOW-SESSION12.jpeg) |

*Both captured from the controlled demo on 2026-11-25. The demo serves fixture data, so some panels show
"unavailable" on purpose.*

| Split-screen Workspace | Simulated execution trace |
|---|---|
| ![Controlled-fixture Workspace at 824 px](projects/integrated-market-platform/docs/demo-assets/session12/RECORDING-20261129-WORKSPACE-824.png) | ![Saved simulated fill with seven trace stages and no broker submission](projects/integrated-market-platform/docs/demo-assets/session12/RECORDING-20261129-EXECUTION-TRACE.png) |

*Captured on 2026-11-29 in a read-only recording preview with controlled market inputs and a saved simulation.
The public build includes the layout and trace changes. The preview's cross-service links, market archive and saved
Paper account were local to the recording. Example 6 regenerates the six simulated fills and $8.00 realized P&L
from fixed inputs. Live-provider operation is unverified for this release.*

## Architecture

The platform is local-first. A Python 3.11 backend (`projects/integrated-market-platform/src/market_platform_foundation/`)
exposes a UI API, and a React and Vite front end (`projects/integrated-market-platform/ui/`) talks to it. The session
mode decides what is allowed: Demo replays fixtures and can't trade, Paper simulates fills, and Live is observe-only.
The backend enforces the mode; the front end only displays it.

| Folder | What it is |
|---|---|
| `projects/integrated-market-platform/` | The platform: backend, UI, tests, examples, tools and its own docs |
| `projects/short-squeeze-project/` | The short-squeeze research engine the project started from (MIT). The [standalone Research Screener guide](projects/short-squeeze-project/short-squeeze-core/apps/research_screener/README.md) covers its separately served frozen demo. |
| `projects/equity-data-v1-worktree/` | Equity data work imported as a snapshot |
| `projects/governed-ticker-metadata-enrichment/` | Ticker metadata work imported as a snapshot |
| `docs/` | Top-level guides, data catalog, development history |
| `tools/`, `tests/` | Monorepo tooling and its tests |

The full design is in [ARCHITECTURE.md](projects/integrated-market-platform/docs/architecture/ARCHITECTURE.md).

## Research

The short-squeeze work defines its evidence rules before any result is scored. Its methodologies, field semantics and
limitations are documented in
[METHODOLOGIES.md](projects/short-squeeze-project/short-squeeze-core/docs/METHODOLOGIES.md) and
[LIMITATIONS.md](projects/short-squeeze-project/short-squeeze-core/docs/LIMITATIONS.md). Formulas used by the platform
are listed in the [formula ledger](projects/integrated-market-platform/docs/research/FORMULA_LEDGER.md).

Every data file in the repository is listed with its source and SHA-256 in the
[data catalog](docs/reproducibility/DATA-CATALOG.md). Third-party market data is not included:
[BRING_YOUR_OWN_DATA.md](docs/reproducibility/BRING_YOUR_OWN_DATA.md) lists what was removed, describes the
synthetic replay stand-in and explains how to use your own licensed copies.

## Documentation

- [Documentation index](docs/README.md): every guide by topic
- [Install and run](docs/getting-started/INSTALL_AND_RUN.md)
- [Examples](projects/integrated-market-platform/examples/ist495/README.md)
- [Research](#research)
- [Limitations](docs/LIMITATIONS.md)
- [Preserved constraints](docs/history/PRESERVED-CONSTRAINTS.md)
- [License](#license)
- [Development history and provenance](docs/development-history/PROVENANCE.md)
- [Changelog](CHANGELOG.md), [Contributing](CONTRIBUTING.md), [Security](SECURITY.md)

The repository keeps the project's full history from 2026-08-14 onward, about 2,500 commits. Older documents inside
`projects/` were written as internal working notes and refer to my workstation; they are kept as history.

## License

Apache License 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). The short-squeeze project keeps its MIT license.
Third-party components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
