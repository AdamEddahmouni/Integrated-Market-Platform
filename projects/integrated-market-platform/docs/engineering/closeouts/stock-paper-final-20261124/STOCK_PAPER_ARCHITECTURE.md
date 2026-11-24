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

## Authority and runtime diagnostics

Arming is intent, not execution authority. Controller start re-evaluates the existing execution gate, then checks the independent Paper environment, ledger authority, execution-mode, and restored-session conditions. Status/cycle/intent receipts name the failed gate; none grants authority. A configured local engine is `UNVERIFIED` until a managed admission receipt exists, and a failed artifact receipt remains visible.

Local artifact trust is anchored in the pinned runtime archive and adjacent executable/DLL hashes. Required paths are checked before weights are read, then the archive and runtime binaries are authenticated before the model hash. A missing archive is reported as `LOCAL_RUNTIME_ARCHIVE_NOT_FOUND`; a corrupt archive cannot trigger a needless multi-gigabyte model read. Integrity enforcement is unchanged.

Provider health preserves connected-degraded state and fails closed for transitional, entitlement-missing, degraded, unknown, or silent states. Connection state and fresh-event evidence remain separate.

## Reporting read snapshot and clocks

One report request builds one order projection, one position projection, and one immutable ledger replay, then shares them across trade filtering, valuation, exposure, and short-margin accounting. There is no cross-request cache. Order intents and symbols are indexed once rather than resolved per fill/order.

Report clocks are explicit: market event, market receive, market available, portfolio valuation, controller cycle, report generation, and client-owned UI refresh. A newly generated report never changes the source time of its marks. Decision and universe-run totals are exact; reason/origin and per-run breakdowns are explicitly scoped to the latest 200 records.

The application shell mounts the Paper Command overview above the existing Screener only in Paper mode. The bridge lazy-loads only `PaperNowPage`, not the unused Demo/Live desk graph. The overview links to the same stock-discovery surface; it does not create a second navigation system. Failed status/report reads hide retained data, and failed automation-control polls hide stale controls until a fresh read succeeds.

## Conditional CVD/L2

Canonical producers, formulas, freshness, sequence-gap handling, replay fixtures, and UI panels remain. The Screener now forwards qualified ORDER_FLOW, CVD, and LEVEL2 observations into candidate evidence without creating subscriptions. ORDER_FLOW and CVD carry the same `TRADE_TAPE` correlation group; fallback routing counts independent groups, preventing one classified tape from satisfying two lanes. LEVEL2 requires a fresh, valid, two-sided canonical book and carries its venue/update semantics.

Fixture tests prove candidate transport and fallback behavior. Live entitlement, venue coverage, regular-session freshness, and actual live decision effect remain unverified. No dashboard label is treated as proof of live integration.
