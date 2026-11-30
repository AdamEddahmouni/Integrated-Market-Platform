# Integrated Market Platform

![IMP public research project. Market intelligence, quantitative research, and simulated execution.](docs/media/brand/hero.png)

Integrated Market Platform (IMP) is a local research workstation that connects market screening, order-flow analysis, and short-squeeze research to evidence-checked decisions and simulated execution. It records the inputs, checks, and fill assumptions behind each Paper decision so researchers can replay and inspect the result.

[Demo](#product-showcase) · [Website](https://adameddahmouni.github.io/Integrated-Market-Platform/) · [Architecture](#architecture) · [Research](#research) · [Validation](#validation-and-status) · [Quick start](#quick-start) · [Documentation](docs/README.md)

**Research and simulation only.** Demo replays fixtures. Paper simulates orders and fills internally. Live mode is designed for observation. The public demo requires no API keys and uses controlled fixtures or labeled synthetic data.

## Product showcase

![Paper Command showing the simulated controller and decision history from the controlled demo](docs/media/showcase/paper-command.png)

| Market screener | Instrument workspace |
| --- | --- |
| ![Screener populated with controlled equity fixtures](docs/media/showcase/market-screener.png) | ![Instrument workspace with chart and market context](docs/media/showcase/instrument-workspace.png) |

Captured in Chromium on November 30 from the controlled demo at `fedad100`. The screen values come from fixtures and internal simulation.

[Watch the overview](docs/media/showcase/product-overview.mp4) · [Browse all screens and capture provenance](docs/media/showcase/README.md)

## What IMP does

| Capability | What you can inspect |
| --- | --- |
| **Market discovery** | Filter equities by relative volume, float, or short float. Inspect the source and availability of each field. |
| **Market microstructure** | Classify the aggressor side of trades, aggregate cumulative volume delta (CVD), and rebuild Level 2 depth. A sequence gap invalidates the order book until it can be rebuilt. |
| **Short-squeeze research** | Follow the rules that lead to `BASELINE`, `ARMED`, `IGNITION_WATCH`, or `UNEVALUABLE`. Missing evidence remains visible at the point of evaluation. |
| **Evidence-checked decisions** | Trace a model proposal to its cited inputs. The decision gate rejects unknown evidence, stale quotes, invented state, and model-supplied dollar amounts. |
| **Simulated execution** | Follow a decision through risk checks, simulated fills, and a ledger that uses exact decimal accounting. The supplied scenario records three round trips and a quote-freshness refusal. |

## Architecture

```mermaid
flowchart LR
    input["Market fixtures"] --> analysis["Screener and research engines"]
    analysis --> gate["Evidence and decision gate"]
    gate --> risk["Paper risk checks"]
    risk --> fills["Fill simulator"]
    fills --> ledger["SQLite state and Paper ledger"]
    analysis --> api["Python UI API"]
    ledger --> api
    api --> ui["React workstation"]
```

The [main platform](projects/integrated-market-platform/) contains the Python backend, React/TypeScript UI, tests, and developer tools. The [original short-squeeze engine](projects/short-squeeze-project/) remains a separate research project. The other project directories preserve equity-data and metadata snapshots. See the [public architecture guide](docs/public/ARCHITECTURE.md) and [repository map](docs/README.md).

## Research

The project began with a short-squeeze question. As the scope grew, the same principles shaped the rest of the system. Record what was available at decision time, expose the checks a signal passed, and preserve enough evidence to replay its outcome.

- [Research guide](docs/public/RESEARCH.md) explains the questions, evaluation rules, and reproducible examples.
- [Short-squeeze methodology](projects/short-squeeze-project/short-squeeze-core/docs/METHODOLOGIES.md) and the [formula ledger](projects/integrated-market-platform/docs/research/FORMULA_LEDGER.md) document the calculations and interpretation limits.
- The [data catalog](docs/reproducibility/DATA-CATALOG.md) records dataset origins and hashes. The [bring-your-own-data guide](docs/reproducibility/BRING_YOUR_OWN_DATA.md) explains the synthetic BIYA stand-in and requirements for using independently licensed data.

## Validation and status

[![Windows Clean Install workflow](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/workflows/windows-clean-install.yml/badge.svg?branch=main)](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/workflows/windows-clean-install.yml) [![IMP Validation workflow](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/workflows/imp-validate.yml/badge.svg?branch=main)](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/workflows/imp-validate.yml)

IMP is a public research snapshot. The November 30 presentation merge `1ea9c90a` passed hosted Windows Clean Install and Public Guardrails, but its changed Python job failed on three checks that depend on material the public history does not contain. The test-only revision `8c5b0f91` passes all three workflows: a passing check confirms the approval record and the other recorded authority bindings still match and pins the rejection to the history rewrite, the Phase 0 active-specification assertion is an expected failure, the two unpublished `.cursor` checks are documented skips, and no assertion was removed and no recorded hash was edited. See the [revision-specific validation matrix](docs/public/VALIDATION.md), [known limitations](docs/LIMITATIONS.md), and [public roadmap](docs/public/ROADMAP.md).

## Quick start

On Windows with Git and CPython 3.11, run the eight deterministic examples from the checkout. They use the real research code on fixed inputs and need no server or account.

```powershell
cd projects\integrated-market-platform
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-academic.txt
.\.venv\Scripts\python.exe examples\ist495\run_all.py
```

See the [install and run guide](docs/getting-started/INSTALL_AND_RUN.md) for clone instructions, focused tests, and the full browser demo with Node.js 24. The [example catalog](projects/integrated-market-platform/examples/ist495/README.md) explains what each scenario verifies.

## Documentation

[Start here](docs/README.md) · [Architecture](docs/public/ARCHITECTURE.md) · [Research](docs/public/RESEARCH.md) · [Validation](docs/public/VALIDATION.md) · [Release notes](docs/public/RELEASES.md) · [Contributing](CONTRIBUTING.md)

## Authorship and license

[Adam Eddahmouni](https://github.com/AdamEddahmouni) developed IMP during a Penn State IST 495 research internship, extending the short-squeeze work into the integrated research and simulation platform. The [development history](docs/development-history/PROVENANCE.md) records how the public repository was assembled. Download the [one-page project brief](docs/media/project-brief.pdf), or use the [citation metadata](CITATION.cff) and [third-party notices](THIRD_PARTY_NOTICES.md) for attribution.

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE) IMP is licensed under [Apache 2.0](LICENSE). The original short-squeeze project retains its MIT license. See [NOTICE](NOTICE).
