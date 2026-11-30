# Integrated Market Platform

**Market intelligence, quantitative research, and simulated execution**

Adam Eddahmouni developed IMP during a Penn State IST 495 research internship. It grew from a short-squeeze screener into a local workstation for following market evidence from a screened instrument through a proposed decision, risk checks, and a simulated fill.

## Engineering highlights

- **Market microstructure.** The order-flow engine classifies the aggressor side of trades and accumulates volume delta. The Level 2 book invalidates its depth on a sequence gap.
- **Evidence-checked decisions.** The gate checks cited inputs and rejects stale quotes, unknown evidence references, and unsupported proposed amounts.
- **Replay and simulation.** Controlled scenarios exercise approval, refusal, internal fills, and ledger accounting. The sample controller run records six simulated fills across three round trips.

## How to evaluate it

Start with the controlled demo or run eight deterministic Python examples. The demo uses labeled synthetic or controlled data and needs no market-data or broker account. Paper results demonstrate software behavior. Live mode is observational.

The public release and subsequent validation runs identify their source commits. Review the validation matrix for the test scope, known failures, and reproducibility limits.

[Source repository](https://github.com/AdamEddahmouni/Integrated-Market-Platform) · [Install and run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/blob/main/docs/getting-started/INSTALL_AND_RUN.md) · [Hosted validation](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions) · [Initial public snapshot](https://github.com/AdamEddahmouni/Integrated-Market-Platform/releases/tag/release-2026.11.29)
