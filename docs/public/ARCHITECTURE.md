# Public architecture

[Documentation](../README.md) · [Project overview](../../README.md) · [Research](RESEARCH.md)

Integrated Market Platform (IMP) runs locally. A browser workstation calls a Python API to read market data and research projections, review evidence and inspect the simulated Paper ledger. The API evaluates session context and execution authority in the backend. [Implementation architecture](../../projects/integrated-market-platform/docs/architecture/ARCHITECTURE.md) · [Mode authority](../../projects/integrated-market-platform/docs/architecture/MODE_AUTHORITY.md)

## System context

```mermaid
flowchart TB
    Operator[Browser workstation] <-->|Local HTTP| API[Python UI API]
    Fixture[Public fixtures and synthetic replay] --> Data[Source adapters and data contracts]
    Provider[Optional external providers] --> Data
    Data --> Research[Research and market projections]
    Research --> API
    Research --> Evidence[Admitted evidence]
    Evidence --> Decision[Evidence-checked proposal]
    Decision --> API
    API --> Authority{Session and Paper risk checks}
    Authority -->|Paper permits simulation| Ledger[Simulator and Paper ledger]
    Ledger -->|Trace and portfolio projections| API
    Authority -->|Demo, Live or refused| Block[No order submission]
```

Public fixtures and optional provider reads enter through data contracts. Research services project evidence to the API. A candidate proposal can reach a Paper preview only after validation and an authority check. The simulator records permitted Paper orders and fills in the ledger, from which the UI derives the execution trace and portfolio views. [Data contracts](../../projects/integrated-market-platform/docs/architecture/DATA_CONTRACTS.md) · [Paper decision lifecycle](../../projects/integrated-market-platform/docs/architecture/PAPER_DECISION_LIFECYCLE.md)

| Session | Public use | Execution authority |
|---|---|---|
| Demo | Read-only replay and exploration of fixtures | No order submission |
| Paper | Internal fills, controlled automation, risk and accounting | Simulation only when enabled by the backend |
| Live | Observe separately configured market-data providers | Read-only observation |

The controlled browser demo opens a replay workspace and a separate Paper service. External accounts, proprietary gateways and optional AI runtimes have their own setup and validation boundaries. [Install and run](../getting-started/INSTALL_AND_RUN.md) · [Known limitations](../LIMITATIONS.md)

## Evidence and order lifecycle

### Data provenance

```mermaid
flowchart LR
    Input[Fixture, replay or provider observation] --> Contract[Normalize fields, source and clocks]
    Contract --> Check{Admissible for this rule?}
    Check -->|Yes| Admit[Point-in-time evidence]
    Check -->|Missing, stale or conflicted| Status[Preserve unavailable or conflicted state]
    Admit --> Output[Research result with supporting references]
    Status --> Output
```

A rule receives evidence on its own units, time basis and source requirements. A value may remain visible for context while being withheld from scoring. The public data catalog records fixture classes, sources and checksums. [Data contracts](../../projects/integrated-market-platform/docs/architecture/DATA_CONTRACTS.md) · [Data catalog](../reproducibility/DATA-CATALOG.md)

### Proposal checks

```mermaid
flowchart LR
    Facts[Candidate evidence and position context] --> Proposal[Bounded model proposal]
    Proposal --> Gate{Schema, evidence and allowed state}
    Gate -->|Pass| Decision[Accepted action assessment]
    Gate -->|Fail| Refused[Refusal or revalidation required]
    Decision --> Fresh{Quote and Paper context still valid?}
    Fresh -->|Yes, eligible action| Preview[Paper preview can proceed]
    Fresh -->|No| Refused
```

The proposal service freezes the candidate’s admitted evidence and account context. The server checks references, permitted states and freshness before a preview can proceed. A fixture proposal can exercise these checks without model inference. [Screener action decision contract](../../projects/integrated-market-platform/docs/architecture/SCREENER_ACTION_DECISION.md) · [Runnable decision-gate example](../../projects/integrated-market-platform/examples/ist495/ex05_decision_gate.py)

### Simulated order

```mermaid
flowchart LR
    Draft[Paper draft with source references] --> Preview[Preview and risk assessment]
    Preview --> Submit[Paper submit request]
    Submit --> Recheck{Revalidate authority, risk and freshness}
    Recheck -->|Approved| Sim[Internal fill simulator]
    Recheck -->|Blocked| Refusal[Refusal or fresh preview required]
    Sim --> Ledger[Append-only Paper events]
    Ledger --> View[Order trace and portfolio accounting]
```

On submission the backend reevaluates authority and the preview context. The simulated fill path records events for audit and projection. Portfolio accounting uses exact decimal values. The controlled automation example and risk-refusal example exercise both outcomes on fixed inputs. [Paper lifecycle](../../projects/integrated-market-platform/docs/architecture/PAPER_DECISION_LIFECYCLE.md) · [Runnable examples](../../projects/integrated-market-platform/examples/ist495/README.md)

## Source map and stack

| Area | Implementation |
|---|---|
| Market workstation | React, TypeScript and Vite in [UI source](../../projects/integrated-market-platform/ui). Node.js 24+ is needed for the browser demo. |
| API and domain services | CPython 3.11 in [platform source](../../projects/integrated-market-platform/src/market_platform_foundation), including UI API, market research, execution policy and Paper simulation. |
| Local state and accounting | SQLite-backed state, event ledger and exact-decimal accounting. See [storage](../../projects/integrated-market-platform/src/market_platform_foundation/storage), [Paper ledger](../../projects/integrated-market-platform/src/market_platform_foundation/paper/ledger.py) and [portfolio accounting](../../projects/integrated-market-platform/src/market_platform_foundation/portfolio/accounting.py). |
| Research lineage | Separately licensed [short-squeeze project](../../projects/short-squeeze-project/README.md), with [equity data](../../projects/equity-data-v1-worktree/README.md) and [ticker metadata](../../projects/governed-ticker-metadata-enrichment/README.md) preserved as imports. |
| Verification | Manifest-driven pytest, TypeScript typecheck, Vitest and GitHub Actions. [Validation status](VALIDATION.md) |

[Documentation](../README.md) · [Research](RESEARCH.md) · [Validation](VALIDATION.md)
