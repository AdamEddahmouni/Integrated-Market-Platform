# IST 495 runnable examples

Eight short scripts that run IMP's real application code on small, deterministic inputs and print what it computes.
They are the "run the code" part of the technical recording. None of them opens a network connection, starts a
server, or touches an existing IMP account or database. Example 6 creates a temporary state folder and deletes it.

Run from `projects/integrated-market-platform` with a CPython 3.11 environment that has
`requirements-academic.txt` installed:

```powershell
.\.venv\Scripts\python.exe examples\ist495\run_all.py
```
```powershell
.\.venv\Scripts\python.exe examples\ist495\ex04_level2.py
```

| # | Script | Code it runs | What you should see | Time |
|---|---|---|---|---|
| 1 | `ex01_market_fixture.py` | `tools/demo_session12/controlled_market.py` | 8 screener rows; a filter/sort (`NVDA, AMD, AAPL, META`); 120 NVDA 5-minute bars with `session=CONTROLLED_FIXTURE`; an unknown symbol returns `UNAVAILABLE` | ~1.5 s |
| 2 | `ex02_short_squeeze.py` | `short_intelligence/squeeze_state.py` → `evaluate_snapshot` | `BASELINE`, `ARMED`, `IGNITION_WATCH`, `UNEVALUABLE`, each with the rules that passed; `probability=None, score=None` | <1 s |
| 3 | `ex03_cvd.py` | `order_flow/aggressor.py`, `order_flow/cvd.py` | Trades at the ask/bid classified buy/sell by `lee_ready` (0.75), an uptick by `tick_rule` (0.55), an unclassifiable trade `unknown` (0.0); CVD series `[200, 50, 350, 350]`; bar CVD `session_cvd 500`, `cvd_confidence 0.625` | <1 s |
| 4 | `ex04_level2.py` | `order_flow/order_book/engine.py` | 3×3 book, best bid 187.50 × 300, best ask 187.52 × 200, spread 0.02; a sequence gap (106 → 109) gives `INVALIDATED`, later updates `REJECTED`, valid only after reset | <1 s |
| 5 | `ex05_decision_gate.py` | `intelligence/inference/action_decision.py` | A valid proposal `ACCEPTED`; unknown evidence → `UNKNOWN_EVIDENCE_REF`; a dollar amount → `UNSUPPORTED_EXECUTION_OR_LEVEL`; invented state → `STATE_OR_DIRECTION_INVALID`; fresh quote → `ENTER / PREVIEW_ALLOWED`; stale quote → `REVALIDATION_REQUIRED` with `QUOTE_STALE_OR_UNAVAILABLE` | <1 s |
| 6 | `ex06_autonomous_controller.py` | `ui_api/paper_automation.py` → `PaperAutomationService` | AAPL 6 sh ENTER → HOLD → EXIT; NVDA 10 sh; MSFT 5 sh; AMD `REVALIDATION_REQUIRED` with no order; report: 6 fills, realized **$8.00**, equity **$100,008.00**, `return_bps 0` | ~18 s |
| 7 | `ex07_risk_refusal.py` | `paper/execution.py` → `submit_interactive_order` | Buy 10 fills at 101.00 (bar high); sell 15 refused `INSUFFICIENT_POSITION`; buy 5,000 refused `INSUFFICIENT_CASH`; sell 10 fills at 99.00 (bar low); LIVE ledger refused `PAPER_EXECUTION_NOT_AUTHORIZED` | <1 s |
| 8 | `ex08_accounting.py` | `portfolio/accounting.py` | +18, −10, 0 = **+8**; equity $100,008.00; exact return 0.008% → stored `return_bps 0` → displayed 0.00%; a binary float price refused | <1 s |

Example 6 is the same controller scenario the recorded demo account was built from, re-run from scratch, so its
totals match the demo's Portfolio page.
