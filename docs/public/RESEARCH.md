# IMP research overview

[Documentation](../README.md) · [Architecture](ARCHITECTURE.md) · [Validation](VALIDATION.md)

IMP grew out of a Penn State IST 495 internship project on short-squeeze detection. The original question was whether a candidate could be classified from the evidence available at the time, given gaps and conflicts in short interest, float, market activity and catalyst data. The platform extended that work to market microstructure, evidence-checked proposals and a simulated portfolio with an inspectable decision trail. [Repository provenance](../development-history/PROVENANCE.md) · [Development milestones](../../CHANGELOG.md)

## Short-squeeze methodology

A point-in-time candidate is evaluated against the method’s rules and data requirements. The evidence gate checks whether a field has the right meaning, units, source and time basis. An unavailable or incompatible field stays unknown, and materially conflicting evidence is preserved as a conflict. Only eligible values contribute to the relevant dimension. [Methodologies](../../projects/short-squeeze-project/short-squeeze-core/docs/METHODOLOGIES.md) · [Provider field semantics](../../projects/short-squeeze-project/short-squeeze-core/docs/PROVIDERS.md)

```mermaid
flowchart LR
    Candidate[Candidate at a known time] --> Inputs[Collect field values and provenance]
    Inputs --> Review{Evidence meets rule requirements?}
    Review -->|Yes| Rules[Evaluate supported rules]
    Review -->|Missing or conflicting| Unknown[Preserve unknown or conflict]
    Rules --> State[Report rules and candidate state]
    Unknown --> State
    State -.-> Followup[Separate outcome study on historical data]
```

The rules can characterize a setup, including cases with insufficient evidence. Outcome confirmation and predictive calibration require a separate study. One documented finding was that lowering the Evidence-Gated Prime coverage floor to 50% or 55% made a partial pressure profile rank as `SUBPRIME` without float evidence. A 70% floor made the core provider profile unevaluable. The method kept 65% for these tested profiles. That finding concerns the scanner’s evidence requirements, while predictive validation remains incomplete. [Coverage-floor study](../../projects/short-squeeze-project/short-squeeze-core/docs/adr/0069-adam-evidence-gated-prime-calibration-findings.md) · [Research limitations](../../projects/short-squeeze-project/short-squeeze-core/docs/LIMITATIONS.md)

## From research to testable software

| Topic | What you can reproduce without an account |
|---|---|
| Evidence-aware short-squeeze states | Evaluate fixed snapshots with supported and missing inputs. The state model leaves probability and score unset. [Short-squeeze example](../../projects/integrated-market-platform/examples/ist495/ex02_short_squeeze.py) |
| Market microstructure | Inspect aggressor classifications and cumulative volume delta. See a Level 2 book reject updates after a sequence gap and clear on reset for reseeding. [Volume delta example](../../projects/integrated-market-platform/examples/ist495/ex03_cvd.py) · [Level 2 example](../../projects/integrated-market-platform/examples/ist495/ex04_level2.py) |
| Evidence-checked decisions | Replay accepted and rejected fixture proposals and see a stale quote require revalidation. [Decision-gate example](../../projects/integrated-market-platform/examples/ist495/ex05_decision_gate.py) |
| Simulation and accounting | Run the controlled Paper controller and risk refusals, then trace the simulated ledger into exact-decimal balances. [Simulation example](../../projects/integrated-market-platform/examples/ist495/ex06_autonomous_controller.py) · [Risk example](../../projects/integrated-market-platform/examples/ist495/ex07_risk_refusal.py) · [Accounting example](../../projects/integrated-market-platform/examples/ist495/ex08_accounting.py) |

The formula ledger identifies exact metrics, research baselines and unfitted heuristics and records their units, lookback windows and failure conditions. For example, the canonical squeeze return uses decimal close-to-close completed bars, while ignition acceleration uses open-to-close percentage changes. Keeping their definitions visible prevents invalid comparisons. [Formula ledger](../../projects/integrated-market-platform/docs/research/FORMULA_LEDGER.md)

## Evidence and data availability

The runnable examples use fixed inputs. The public BIYA replay uses a labeled synthetic replacement for licensed bars. Some preserved historical studies still require the original vendor inputs or equivalent licensed access. The data catalog links each included set to its source and checksum, and the short-squeeze reproducibility guide describes the experimental scope. [Runnable examples](../../projects/integrated-market-platform/examples/ist495/README.md) · [Data catalog](../reproducibility/DATA-CATALOG.md) · [Bring your own data](../reproducibility/BRING_YOUR_OWN_DATA.md) · [Short-squeeze reproducibility guide](../../projects/short-squeeze-project/short-squeeze-core/docs/reproducibility.md)

## Authorship and citation

Adam Eddahmouni led the project’s research direction and platform development during the internship. The repository records AI-assisted contributions in its preserved commit history. It also preserves the short-squeeze project’s separate MIT license and the applicable notices for dependencies and third-party components. [Author profile](https://github.com/AdamEddahmouni) · [Provenance](../development-history/PROVENANCE.md) · [Project notice](../../NOTICE) · [Third-party notices](../../THIRD_PARTY_NOTICES.md)

Cite the project using the citation metadata and include the tag or commit used to reproduce an observation. [Citation metadata](../../CITATION.cff) · [Release guide](RELEASES.md)
