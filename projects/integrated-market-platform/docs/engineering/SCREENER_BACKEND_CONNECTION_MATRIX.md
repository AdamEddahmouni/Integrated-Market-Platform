# Screener backend connection matrix

**Status:** Connection inventory for the Lane A v1.4 shell (`fix/lane-a-v14-visual-qa`, PR #512).
**Scope:** Existing capabilities only. No provider, endpoint, schema, or execution-policy change is proposed here.
**Baseline revision:** `84544089` (pushed) → `7ee8c4db` (assistant repair, this branch).
**Last runtime verification:** 2026-11-11, isolated replay API on `127.0.0.1:8792`.

The success criterion for this surface is not that a panel renders. It is that each
capability reaches its real contract, presents truthful data, obeys the operating
mode, and fails closed. This document records what actually reaches what, what was
measured, and what remains blocked.

## Evidence classes

| Class | Meaning |
|---|---|
| **R1** | Isolated replay HTTP measured 2026-11-11 on a dedicated process (`8792`), disposable state, cleared provider env |
| **R0** | Earlier isolated replay HTTP recorded 2026-11-10 (`LANE_A_ISOLATED_BACKEND_VALIDATION.md`) |
| **T** | Automated test executed for this branch (service and HTTP response guard) |
| **C** | Contract traced in source: client schema → server handler → service → source |
| **U** | Not exercised |

A stub-provider pass is never recorded as provider connectivity. A fixture response is
never recorded as live data. A static API mapping is never recorded as a runtime connection.

## Status vocabulary

`WORKING_REAL` · `WORKING_FIXTURE` · `WORKING_PARTIAL` · `NOT_CONFIGURED` ·
`UNAVAILABLE` · `BROKEN` · `UNVERIFIED`

## Runtime verification receipt (2026-11-11)

Isolated launcher: `D:\IMP\lane-a-isolated-runtime-8357\isolated_serve.py`, run from this
worktree with `PYTHONPATH=<worktree>/src`.

| Control | Observed |
|---|---|
| API port | `127.0.0.1:8792` (PID 20676); production `8766`/`8767`/`11111` untouched |
| State + provider env | `.local/lane-a-verify-20261111/state`, `providers.env` (empty), `finviz-secrets` (empty) |
| Preflight | `isolation_preflight` with `live_observational=0`, `moomoo_live=0`, `paper_execution=0`, `finviz_live=0`, `label=NOT_REAL_PROVIDER_VERIFICATION` |
| Startup | `paper_automation_startup resumed=false reason=NOT_ARMED`; forecast corpus `DISABLED` |
| Provider/network activity | 9 log lines total; no provider, Finviz, Moomoo or OpenD event; no socket from PID 20676 to `11111` |
| Assistant audit writes | `.local/lane-a-verify-20261111/assistant-audit/`; production `evidence/ui1/assistant-audit/` retained its 2026-11-10 13:51 mtime |

### Assistant contract — the repaired connection, measured

| Request | Result |
|---|---|
| `GET /assistant/status` | **200** `grounded.evidence` / `deterministic.v1`, `llm_configured=false` |
| `POST /assistant/conversations` | **200**, conversation `5DC94AA98C633027` |
| `POST /assistant/conversations/{id}/prompt` | **200**, assistant answer 224 characters, `provenance.tokens_prompt=8`, `tokens_completion=31` (both `int`), no `UI_SECRET_LEAK_BLOCKED` |
| `GET /assistant/conversations/{id}/messages` | **200**, 2 messages, no `UI_SECRET_LEAK_BLOCKED` |

Pre-fix, the same two endpoints returned `500 UI_SECRET_LEAK_BLOCKED` (R0). Negative
controls are enforced by `tests/assistant/test_service.py` (`T`), because the running
service exposes no endpoint that reflects operator-supplied values: a credential string
under either counter name and a fractional counter are both still refused, and the
existing leak-audit parity/prefilter suite still passes.

### Read-only contract sweep on the same isolated process

| Endpoint | Status | Note |
|---|---|---|
| `GET /context` | **200** | `execution_authority=BLOCKED` |
| `GET /context` with foreign `Origin` | **403** | `ORIGIN_NOT_ALLOWED` |
| `GET /auth/status` | **200** | Loopback trust |
| `GET /screener?refresh=1` | **403** | `MODE_BLOCKED` (replay refusal) |
| `GET /screener/preview?instrument=BIYA` | **403** | `MODE_BLOCKED` |
| `GET /screener/order-flow`, `/screener/connectivity` | **403** | `MODE_BLOCKED` |
| `GET /screener/config`, `GET /screener/setup` | **403** | `MODE_BLOCKED`; not requested by the replay surface, which does not mount the config query |
| `GET /screener/history?universe=US_EQUITIES` | **200** | 1 row (admitted BIYA projection) |
| `GET /screener/history?universe=US_ETFS\|FUTURES\|BONDS\|CRYPTO` | **200** | 0 rows each at this cursor |
| `GET /research/analytics`, `/models`, `/simulation` | **200** | Fixture projections |
| `GET /paper/portfolio?view_mode=DEMO` | **200** | `cash_minor=100000000` ($1,000,000 fixture account) |
| `GET /provider/health` | **200** | `data_mode=FIXTURE_REPLAY`, no provider probed |
| `GET /operator/diagnostics`, `/readiness`, `/config`, `/lifecycle/status`, `/security/readiness` | **200** | Real operator projections in replay |

## The operating-mode gate decides most of this matrix

`UiApiHandler._authorize_request` refuses every current-market Screener and discovery
route before any import, cache, provider demand, or mutation unless the store is
`LIVE_OBSERVATIONAL`/`BROKER_DELAYED` and not controlled replay:

```
current_market_route = (/screener or /screener/* except GET /screener/history) or /discover/*
→ 403 MODE_BLOCKED
```

So in the only runtime this worktree can reach (admitted replay) the honest status of
the current-market grid, preview, config, setup, and all fourteen provider panels is
**UNAVAILABLE by design**, not "broken" — measured as `403 MODE_BLOCKED`, not a failure.
`GET /screener/history` is the single replay projection and reads admitted bars only.

## A. Session, shell, and authority

| Capability | Frontend | Endpoint → handler | Source | Status | Evidence |
|---|---|---|---|---|---|
| Session facts / replay cursor | `ScreenerEntry`, session ribbon | `GET /context` → `build_context_payload` | Replay store (`FIXTURE_REPLAY`, as-of, authority) | `WORKING_REAL` | R1, R0 |
| Auth status | `OperatorLoginGate` | `GET /auth/status` | Loopback trust | `WORKING_REAL` (local dev only) | R1, R0 |
| Auth session | shell admission | `GET /auth/session` | Loopback principal | `WORKING_REAL` (local dev only) | R0 |
| Foreign-origin refusal | all API calls | exact `Origin` check | — | `WORKING_REAL` | R1 |
| Controlled replay scrub | replay controls | `POST /replay/scrub`, `GET /replay/session` | Controlled replay (`IMP_CONTROLLED_REPLAY=0` here) | `UNVERIFIED` | C |
| Capability chips / detached windows | `CapabilityDock`, `DetachedWindow` | `GET /context` only | browser-local presentation | `WORKING_REAL` | C, UI tests |
| Security readiness | Diagnostics drawer | `GET /security/readiness` | P5 model-only posture | `WORKING_REAL` | R1 |

## B. Main Screener — five universes

Registry is exactly five universes (`ui_api/screener_universes.py`), pinned by
`tests/platform/test_screener_s9.py` / `test_screener_s10.py` / `test_screener_s11.py`
(86 tests, pass). Each universe runs the one canonical query (`screener_query.py`).

| Universe | Membership source | Quote source | Real-provider status here | Replay projection (R1) |
|---|---|---|---|---|
| `US_EQUITIES` | Finviz Elite `geo_usa`, non-ETF reference | Moomoo OpenD BBO/trades | `NOT_CONFIGURED` — `FINVIZ_API_KEY` `NEEDS_SETUP`; no OpenD attach | **1 row** (admitted BIYA) |
| `US_ETFS` | provider type `ETF` **and** reference ETF classification | Moomoo OpenD | `NOT_CONFIGURED` | 0 rows |
| `FUTURES` | current dated lead contract per provider alias | Moomoo OpenD / IBKR (both `EXTERNAL`) | `NOT_CONFIGURED` | 0 rows |
| `BONDS` | CUSIP-identified marketable Treasuries (XA-01) | XA-01 reference; `treasury` `OFF` | `NOT_CONFIGURED` | 0 rows |
| `CRYPTO` | venue-qualified spot pairs (XA-01) | `kraken` `OFF` | `NOT_CONFIGURED` | 0 rows |

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Current market grid | `ScreenerPage`, `ScreenerToolbar` | `GET /screener` → `read_screener` → `multi_screener_service` | `UNAVAILABLE` (replay, fail-closed) | R1 (403) |
| Historical replay grid | `ScreenerReplaySurface` | `GET /screener/history` → `build_screener_history` | `WORKING_FIXTURE` | R1 (200, 1 row), R0 |
| Replay empty universes | `ScreenerReplaySurface` | `GET /screener/history` | `WORKING_FIXTURE` | R1 (four universes, 0 rows, HTTP 200) |
| Saved screens / views / layout | `useScreenerScreenCommands` | `GET|POST /screener/config` → `read_config` | `UNAVAILABLE` in replay (`403 MODE_BLOCKED`); replay surface does not request it | R1, C |
| Quick preview | `QuickPreview`, `PreviewChart` | `GET /screener/preview` → `read_preview` | `UNAVAILABLE` (replay) | R1 (403) |
| Quote window (≤32, released on unload) | `ScreenerDock` | `POST /screener/window[/release]` | `UNAVAILABLE` (replay) | C (cap preserved in schema) |
| Panel demand lifecycle | `ScreenerDock` | `POST /screener/panels[/release]` | `UNAVAILABLE` (replay) | C |

## C. The fourteen specialist panels

`PANEL_IDS` and `/screener/config` version 1 are unchanged. Every panel keeps its own
clock/state (`screener-specialist/1.0.0`), guards instrument identity client-side, and is
gated by demand while open. Measured on the isolated runtime: `order_flow` and
`connectivity` return `403 MODE_BLOCKED`; the remaining twelve share the same
`/screener/*` gate, so no panel is reachable in replay.

| # | Panel | Frontend | Endpoint → handler | Provider/source | Status |
|---|---|---|---|---|---|
| 1 | Cross-Asset | `ConnectivityPanel` | `GET /screener/connectivity` → `ConnectivityService.read` | XA-01 identities + relations | `UNAVAILABLE` (replay 403); contract `C` |
| 2 | Order Flow | `OrderFlowPanel` | `GET /screener/order-flow` → `specialist_service().order_flow` | Moomoo trades | `UNAVAILABLE`; `NOT_CONFIGURED` live |
| 3 | CVD | `CvdPanel` | `GET /screener/cvd` → `.cvd` | IMP-derived (`DERIVED`) | `UNAVAILABLE` |
| 4 | Level 2 | `Level2Panel` | `GET /screener/depth` → `.depth` | Moomoo L2 entitlement | `UNAVAILABLE` |
| 5 | Charts | `ChartsPanel` | `GET /screener/chart` → `preview_service().chart` | provider bars | `UNAVAILABLE` |
| 6 | Futures Context | `FuturesContextPanel` | `GET /screener/futures-context` | futures mapping | `UNAVAILABLE` |
| 7 | Options | `OptionsPanel` | `GET /screener/options` → `read_options` | option chain provider | `UNAVAILABLE` |
| 8 | Short Squeeze | `ShortSqueezePanel` | `GET /screener/squeeze` → `read_squeeze` | FINRA/Reg SHO + SEC FTD | `UNAVAILABLE` |
| 9 | Rates & Curve | `RatesCurvePanel` | `GET /screener/rates-curve` → `bond_screener_service()` | XA-01 + FRED (`NEEDS_SETUP`) | `UNAVAILABLE` |
| 10 | News & Analysis | `NewsAnalysisPanel` | `GET /screener/news[/instrument|/activity]` | news providers + FinBERT | `UNAVAILABLE`; providers `NEEDS_SETUP` |
| 11 | AI Screener | `AiScreenerPanel` | `GET /screener/ai-screener/preview`, `POST /screener/ai-screener` | inference boundary | `UNAVAILABLE`; explicit action only |
| 12 | Institutional & Whale | `InstitutionalPanel` | `GET /screener/participants/*` | Form 4/13D/13G/13F, CFTC | `UNAVAILABLE` |
| 13 | Congress & Government | `CongressGovPanel` | `GET /screener/participants/congress` | House PTR, awards, lobbying | `UNAVAILABLE`; `senate_efd` `EXTERNAL` |
| 14 | Setup | `SetupPanel` | `GET /screener/setup`, `/screener/setup/ai` | capability remedies | `UNAVAILABLE` in replay (403); contract `C` |

Adjacent read paths confirmed present: `/screener/trade-lifecycles[/{id}]`,
`/screener/next-session[/{id}]`, `/screener/reevaluation/{status,history}`,
`/screener/action-decisions`, `/paper/risk-control/sma-stop[/{config,history,evaluation}]`.

## D. AI, sentiment, assistant

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Assistant status | `AssistantSidecar` | `GET /assistant/status` | `WORKING_REAL` (grounded, no LLM configured) | R1 (200) |
| Conversation create | `AssistantSidecar` | `POST /assistant/conversations` | `WORKING_FIXTURE` | R1 (200) |
| Prompt + answer | `AssistantSidecar` | `POST .../prompt` | **repaired** — `WORKING_PARTIAL` (grounded answer delivered; no LLM configured) | R1 (200, 224 chars, counters 8/31) |
| Message history | `AssistantHistoryPage` | `GET .../messages` | **repaired** — `WORKING_PARTIAL` | R1 (200, 2 messages) |
| Counter/credential negative controls | response guard | `_send_json` audit | `WORKING_REAL` (fail-closed preserved) | T |
| News sentiment (FinBERT) | `NewsAnalysisPanel` | `/screener/news*` | `UNAVAILABLE` in replay; model status `C` | C |
| News synthesis | `NewsAnalysisPanel` | `POST /screener/news/synthesis` | explicit action only; `UNAVAILABLE` | C |
| AI Screener runs | `AiScreenerPanel` | `/screener/ai-screener/runs/*` | explicit action only; `UNAVAILABLE` | C |

## E. Research (integrated dock panel)

| Capability | Frontend | Endpoint | Status | Evidence |
|---|---|---|---|---|
| Evidence analytics | `ResearchOverviewSection`, `ResearchEvidenceSection` | `GET /research/analytics` | `WORKING_FIXTURE` | R1 (200) |
| Walk-forward models | `ResearchValidationSection` | `GET /research/models` | `WORKING_FIXTURE` | R1 (200) |
| Simulation ledger | `ResearchSimulationSection`, `SimulationHarnessMetricsPanel` | `GET /research/simulation` | `WORKING_FIXTURE` | R1 (200) |
| Chart Lab | `lab-shared` | none (local synthetic) | `WORKING_REAL` (local) | C |
| Paper performance reports | evaluation surfaces | `GET /evaluation/paper-performance/*` | `UNVERIFIED` | C |
| Prospective evaluation | evaluation surfaces | `GET /evaluation/prospective/*` | `UNVERIFIED` | C |
| Stored evidence review | evidence surfaces | `GET /evaluation/evidence/*` | `UNVERIFIED` | C |

## F. Opportunities, investigations, workspace

| Capability | Frontend | Endpoint | Status | Evidence |
|---|---|---|---|---|
| Ranked opportunity queue | Radar dock panel | `GET /opportunities/summary`, `/opportunities/{id}*` | `UNVERIFIED` | C |
| Attention signals | `AttentionFeed` | `GET /attention` | `UNVERIFIED` | C |
| Investigation views | `WorkspaceIndex` | `GET /operator/investigations[/{id}]` | `UNVERIFIED` | C |
| Instrument investigation | Workspace lanes | `GET /workspace/{symbol}/*` (11 contracts) | `UNVERIFIED` | C |
| Instrument identity/search | `instrument-selector` | `/instruments/*`, `/symbols/search`, `/market-state/{id}` | `UNVERIFIED` | C |
| Opportunity acknowledgement | `radarOperatorActions` | `POST /opportunities/...` | mutation; not exercised | C |

## G. Paper trading and Portfolio

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Account / positions / P&L | `PaperPortfolioPage`, `PaperPortfolioObservability` | `GET /paper/portfolio?view_mode=` | `WORKING_FIXTURE` | R1 (200, `$1,000,000` fixture) |
| Equity history | Portfolio | `GET /paper/equity-history` | `UNVERIFIED` | C |
| Order history | `PaperOrderHistory` | `GET /paper/order-history` | `UNVERIFIED` | C |
| Trades | `PaperExperimentPanel` | `GET /paper/trades` | `UNVERIFIED` | C |
| Preview → submit → cancel | `PaperDecisionCockpit` | `POST /paper/orders/preview|/paper/orders|/cancel` | `NOT_CONFIGURED` — needs `IMP_PAPER_EXECUTION=1` + `INTERNAL_SIMULATION` + `PAPER_ONLY` | C (gate disabled in isolation) |
| Session lifecycle | cockpit | `POST /paper/sessions[/close]` | same authority gate | C |
| Trace / strategy profitability | cockpit | `GET /paper/trace`, `/paper/strategy-profitability` | `UNVERIFIED` | C |
| Risk context | cockpit | `GET /paper/risk`, `/paper/risk-control/sma-stop*` | `UNVERIFIED` | C |
| Automation controller | `PaperAutomationPanel` | `GET /paper/automation/{status,report,history}` | `NOT_CONFIGURED` (`NOT_ARMED`) | R1 startup log |
| Forward tests | Research/portfolio bridge | `GET /paper/forward-tests*` | `UNVERIFIED` | C |
| Broker paper (Tradier sandbox) | not surfaced | `/paper/broker/*` | `NOT_CONFIGURED` (`tradier` `NEEDS_SETUP`) | R1 config |
| Live canary | Live mode only | `/canary/*` | `NOT_CONFIGURED` (requires Live mode) | C |

No Paper order, experiment creation, arming, or execution-state change was performed.
`evaluateModeContext`, `canUsePaperActions`, the preview requirement, and the
Workspace-only submit boundary are unchanged.

## H. Settings and Diagnostics

| Capability | Frontend | Endpoint | Status | Evidence |
|---|---|---|---|---|
| Provider health | Diagnostics drawer | `GET /provider/health` | `WORKING_REAL` (honest `FIXTURE_REPLAY`, nothing probed) | R1 (200) |
| Finviz diagnostics | Diagnostics | `GET /provider/finviz/health` | `UNVERIFIED` | C |
| Operator diagnostics | Diagnostics | `GET /operator/diagnostics` | `WORKING_REAL` | R1 (200) |
| Readiness | Diagnostics | `GET /operator/readiness` | `WORKING_REAL` | R1 (200) |
| Lifecycle status | Settings | `GET /operator/lifecycle/status` | `WORKING_REAL` | R1 (200) |
| Masked configuration | `OperatorSettingsPage` | `GET /operator/config` | `WORKING_REAL` (`operator-config/1.1`, `secrets_included=false`) | R1 (200) |
| Provider credential write | Settings | `POST /operator/config/provider` | mutation; not exercised | C |
| Refresh provider | Control panel | `POST /operator/providers/{id}/refresh` | not exercised | C |
| Lifecycle action | Control panel | `POST /operator/lifecycle/actions` | not exercised | C |

### Provider configuration actually present (value-blind, R1)

`GET /operator/config` returned state only, never a secret value. No provider credential is
configured in this worktree:

| Provider | State | Credential field (name only) |
|---|---|---|
| `finviz` | `NEEDS_SETUP` | `FINVIZ_API_KEY` |
| `fred`, `eia`, `finra`, `sec`, `newsapi`, `finnhub` | `NEEDS_SETUP` | `FRED_API_KEY`, `EIA_API_KEY`, `FINRA_CLIENT_ID/SECRET`, `SEC_USER_AGENT`, `NEWSAPI_API_KEY`, `FINNHUB_API_KEY` |
| `anthropic`, `openai`, `gemini`, `paid_ai` | `NEEDS_SETUP` | `*_API_KEY`, `IMP_PAID_AI_DAILY_USD/MONTHLY_USD` |
| `tradier` | `NEEDS_SETUP` | `IMP_TRADIER_TOKEN`, `IMP_TRADIER_ACCOUNT_ID` |
| `openfigi`, `noaa` | `OPTIONAL` | `OPENFIGI_API_KEY`, `NOAA_CDO_TOKEN` |
| `treasury`, `kraken`, `public_records`, `rss` | `OFF` | — |
| `opend`, `ibkr`, `senate_efd` | `EXTERNAL` | — |

`opend` is the only provider whose gateway is actually running on this machine
(`127.0.0.1:11111`, a production process). The isolated runtime was pointed at the closed
port `11112` with `IMP_MOOMOO_LIVE=0` and `IMP_LIVE_OBSERVATIONAL=0`, so it never attached
to that gateway. Attaching a second client to the production quote gateway is not
authorized here: it risks entitlement/session contention with the production stack and
needs a separate decision.

## Defect found and repaired

**Assistant message contract — `BROKEN` → repaired and measured.**

- **Defect:** every grounded assistant response and message read returned
  `500 UI_SECRET_LEAK_BLOCKED`. A valid answer was stored; the response guard refused its
  own payload.
- **Affected contract:** `assistant.service._message_payload` publishes
  `provenance.tokens_prompt` / `tokens_completion` as whole-number counters.
  `assert_no_secrets_in_payload` classifies any key containing `token` as credential-shaped
  and only allows numeric values for an explicit counter allowlist.
- **Fix (commit `7ee8c4db`):** the two exact counter names were added to
  `_MODEL_TOKEN_COUNT_KEYS` (`platform/security/leak_audit.py`). Whole numbers only.
- **Regression tests** (`tests/assistant/test_service.py`): message-read payload passes the
  guard; prompt-response payload passes; a credential *string* under either name is still
  blocked; a fractional counter is still blocked; the message body is served over HTTP
  instead of `500`. 27 focused tests pass with the existing parity/prefilter suite.
- **Runtime result (R1):** prompt and message endpoints return `200` with integer counters
  `8`/`31` and a 224-character grounded answer.

No other endpoint mismatch was found. 92 UI API paths were compared with the server route
table and every provider-independent path resolves; `/paper/automation/*` resolves through
`PAPER_AUTOMATION_READ_PATHS` rather than a literal route. The measured `403`s under
`/screener/*` are the documented replay refusal, not defects: the replay surface
(`ScreenerReplaySurface`) never mounts the current-market config query.

## Verification boundary — what this document does not claim

- No external provider was contacted. Every provider credential is absent from this
  worktree (`NEEDS_SETUP`/`OFF`/`EXTERNAL`), so real-provider connectivity for all five
  universes is `NOT_CONFIGURED` here, not "working" and not "broken".
- The current-market grid, config/setup, the fourteen panels, and the AI/news paths are
  `UNAVAILABLE` in replay by the documented gate. Their contracts are traced, not proven at
  the provider wire.
- Paper mutations, opportunity acknowledgements, credential writes, refresh, and lifecycle
  actions were deliberately not exercised.
- The browser gate was not re-run: no frontend file changed in this work, so the committed
  Lane A browser evidence still stands.
- Every `UNVERIFIED` row above needs an explicit read-only probe before it may be described
  as working.

## Required corrective work / authorization

1. **Live-provider verification** needs an authorized route with real provider credentials
   and a decision about attaching to the production OpenD gateway (`11111`). Until then the
   five universes stay `NOT_CONFIGURED` for real data.
2. **Isolated HTTP re-verification of Paper read paths** (`/paper/equity-history`,
   `/paper/order-history`, `/paper/trades`, `/paper/trace`) and the opportunity/workspace
   read paths would close the remaining `UNVERIFIED` rows. No mutation is involved.3. **CI:** on head `a5ca9557` (run `43083345158`) `validate-python` passed in 29 s and `validate-workflows` in 12 s, while `validate-ui` (job `130741309076`) and `validate-docs` (job `130741308521`) both failed within 8-9 s with `Process completed with exit code 128`. That signature matches the canonical workflow's changed-path selection, which runs `git fetch origin "$BASE_SHA"` under `persist-credentials: false` and reports `could not read Username for 'https://github.com'`. `validate-python-changed` was still pending at that observation. The workflow file is at the monorepo root, outside this worktree, and needs separate authorization; it was not modified here.
