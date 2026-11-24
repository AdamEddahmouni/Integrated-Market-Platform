# STOCK_PAPER_ARCHITECTURE — final product path

## Product boundary

US-listed common stocks only; internal simulated money only. The model may propose, but cannot grant execution authority. CVD/L2 are conditional evidence inputs, never authority.

## Functional chain

```text
Finviz US_EQUITIES catalog
  -> ui_api/screener_multi.py + screener_universes.py
  -> ui_api/screener_ai_coverage.py (full-universe run)
  -> intelligence/inference/reevaluation.py
  -> ui_api/screener_action.py + intelligence/inference/action_decision.py
  -> ui_api/paper_automation.py (armed controller/adapter)
  -> canonical identity admission: ui_api/paper_projections._admit_focus_instrument()
  -> NEW stock-only gate: intelligence/inference/paper_automation.automation_instrument_refusal()
  -> preview_paper_order -> pre-trade risk -> submit_paper_order
  -> paper/execution.py -> internal simulator
  -> paper/ledger.py append-only events
  -> paper/ledger.project_trades()/project_positions()/project_valuation()
  -> ui_api/paper_automation.report() + React Paper surfaces
```

## Authority checkpoints

| Checkpoint | Authority |
|---|---|
| Candidate identity | `register_catalog_equity()` accepts only an admitted `US_EQUITIES` catalog row with `EQUITY` / `TRADABLE_SECURITY` |
| Policy permission | `decision_permitted()` applies owner entries/exits/directions/allowed universes |
| Canonical order admission | XA-01 resolution; unknown/non-executable identities fail closed |
| Stock-only product gate | For a `US_EQUITIES`-only policy, require canonical `EQUITY`, `TRADABLE_SECURITY`, `US_EQUITY` before sizing/preview/submit and before deterministic closes |
| Preview binding | Server preview ID, portfolio/source-time/instrument claims, expiry and revalidation |
| Risk | Existing BUILD 22/pre-trade risk may only reduce quantity; stale/missing inputs fail closed |
| Submit | `paper_projections.submit_paper_order()` under the controller submit lock; `INTERNAL_SIMULATION` + `PAPER_ONLY` and env gates |
| Ledger | Append-only order/fill events; one automation intent per Action Decision |
| Reporting | Simulated fills are explicitly not market truth or profitability proof |

## Deterministic closes

EOD flatten, unplanned-carry close, and maintenance-margin cover use the same canonical preview/submit path. Their immutable reason codes now project as `DETERMINISTIC_RISK_CONTROL`, not `MANUAL_TEST`.

## Legacy non-stock positions

The stock-only gate prevents automation from opening or closing ETFs, crypto, options, futures, bonds, unknown identities, or wrong-venue aliases. Existing non-stock positions remain readable in status/accounting. Resolution requires a separate owner-approved procedure; the controller never silently disposes of them.

## Conditional CVD/L2

Existing producers, formulas, replay fixtures, and UI panels remain. Live entitlement, gap-safe depth reconstruction, freshness, and actual consumption by the autonomous decision gate are not established by this closeout. No dashboard label is treated as proof of decision integration.
