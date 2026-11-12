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
| 6 | Futures Context | `FuturesContextPanel` | `GET /screener/futures-context` | equity→futures mapping (`FUTURES_CONTEXT_MAP_V1`); futures→contract terms (`FUTURES_CONTRACT_SPEC_V1`) | `WORKING_PARTIAL`: relationship map `WORKING_REAL` for equities; contract terms `WORKING_REAL` for futures, quotes `NOT_ENTITLED_OR_UNVERIFIED`; other universes `UNAVAILABLE` |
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

- The isolated runtime contacted no external provider and holds no credential
  (`NEEDS_SETUP`/`OFF`/`EXTERNAL`). The installed environment does have credentials, and a
  separate read-only probe of its own API is recorded under "Second verification pass"
  below; that probe is the only real-provider evidence in this document.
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
   read paths would close the remaining `UNVERIFIED` rows. No mutation is involved.3. **CI item selection — repaired (see "Second verification pass"):** the repair replaces the unauthenticated manual fetch with full-history checkout in `.github/workflows/imp-validate.yml`; the remaining check is a green GitHub Actions run on the pushed head.
## Second verification pass — 2026-11-11

Isolated API `127.0.0.1:8792` on a disposable state directory (`.local/lane-a-verify-b`,
`.local/lane-a-verify-c`), plus a read-only probe of the installed API on `127.0.0.1:8766`
(masked status only, no refresh, no subscription, no order).

### Defect repaired: the disclosure lane refused its own payload

| Field | Value |
|---|---|
| Failing request | `GET /workspace/BIYA/disclosure` → `500 UI_SECRET_LEAK_BLOCKED` |
| Audit finding | 28 × `participant_skill_summary.*.skill_group_key:SECRET_SHAPED_KEY_WITH_LIVE_VALUE` |
| Cause | The PI5 grouping id is `display_name.upper()` or a participant id (`participant/skill.py:135`); the response guard treats any `key`-shaped name as credential-shaped |
| Fix | Shape-checked allowlist `_is_public_skill_group_key`: only that exact field, only an all-caps participant-name shape. Lower-case, mixed-case and non-string values under the same name still fail closed |
| Result | **200**, `available=true`, `event_count=8`, 7 participant groups (`ACTIVIST CAPITAL LP`, `ALPHA FUND LP`, `FUTURE INSIDER`, `GRANT EXECUTIVE`, `JANE OFFICER`, `JOHN DIRECTOR`, `PASSIVE INDEX FUND LLC`) |
| Tests | 4 new cases (upper-case passes; credential-like, non-string and other field names blocked); 32 focused tests pass |

### Read-only family sweep (isolated, R1)

| Family | Result |
|---|---|
| Paper reads | 13/13 **200**: `/paper/portfolio?view_mode=PAPER` and `DEMO`, `/paper/account`, `/paper/positions`, `/paper/risk`, `/paper/journal`, `/paper/equity-history`, `/paper/order-history`, `/paper/trades`, `/paper/experiments/current` (`NO_ACTIVE_PAPER_EXPERIMENT`), `/paper/strategy-profitability`, `/paper/forward-tests`, `/paper/fills` |
| Opportunities | `/opportunities/summary` **200** (`feed_status`, `quality_summary`), `/attention` **200** (`tier_summary`), `/operator/investigations` **200**, `/operator/state` **200** |
| Workspace / instrument | 17/17 **200** after the repair: `squeeze`, `order-flow`, `evidence`, `options`, `disclosure`, `institutional-flow`, `catalyst`, `fund-etf`, `order-book`, `large-transactions`, `futures`, `market-context`, plus `/instruments/BIYA/overview`, `/capabilities`, `/market-state/BIYA`, `/symbols/search`, `/instruments/search` |
| Evaluation | `/evaluation/paper-performance/runs` **200**, `/evaluation/prospective/runs` **200**, and all six `/evaluation/evidence/*` views (`status`, `knowledge`, `plan`, `intelligence`, `journal`, `replay`) **200** |
| Provider / operator | `/provider/finviz/health` **200**, `/provider/health` **200** (`FIXTURE_REPLAY`, `NOT_APPLICABLE`), `/accounts`, `/capabilities`, `/state/startup`, and `/operator/{diagnostics,readiness,config,lifecycle/status}` **200** |

Four probed paths returned `404 UI_ROUTE_NOT_FOUND` (`/operator/workspace`, `/operator/watchlist`,
`/operator/recent`, `/operator/preferences`). They were guesses from the route-literal dump and no
frontend client calls them, so they are not defects; the live equivalents are `/operator/state`
(200) and the `/workspace/*` lanes. `GET /evaluation/evidence/summary` is
`400 EVIDENCE_REVIEW_UNAVAILABLE` because `summary` is not a view; the six valid views all return
200.

### Genuine provider evidence — installed environment only (read-only, masked)

`GET /context` on `8766`: `data_mode=LIVE_OBSERVATIONAL`, `mode=SIMULATION`, session as-of
`2026-11-07T01:59:04Z`. `GET /operator/config` returned `secrets_included=false`: `finviz`, `sec`
and `finnhub` are `CONFIGURED`; `kraken` and `rss` are `ON`; `newsapi`, `finra`, `fred`, `eia`,
`tradier`, `anthropic`, `openai`, `gemini` and `paid_ai` are `NEEDS_SETUP`; `treasury` is `OFF`;
`openfigi` and `noaa` are `OPTIONAL`; `opend`, `ibkr` and `senate_efd` are `EXTERNAL`.

Five-universe reads (`GET /screener?universe=…&limit=5`, no `refresh`), installed source:

| Universe | Rows | Source / health | Status |
|---|---|---|---|
| US Equities | **4,617** | `FINVIZ_ELITE=HEALTHY`, screener as-of `2026-11-11T19:33:07Z` | `WORKING_REAL` |
| Crypto | **1,348** | `KRAKEN_SPOT_PUBLIC=CURRENT`, snapshot complete, `priced=1311`, `refused=0`, as-of `2026-11-11T19:34:39Z` | `WORKING_REAL` |
| US ETFs | 0 | `MOOMOO_OPEND_ETF_CATALOG=UNAVAILABLE`, `MOOMOO_OPEND=WINDOW_ONLY`, `source_error=MOOMOO_PROTOCOL_ERROR`; Finviz healthy | `UNAVAILABLE` (OpenD ETF catalog) |
| Futures | 0 | `MOOMOO_OPEND_CONTRACT_CATALOG=UNAVAILABLE`, `MOOMOO_OPEND=UNAVAILABLE`, `source_error=MOOMOO_PROTOCOL_ERROR` | `UNAVAILABLE` (OpenD contract catalog) |
| Bonds | 0 | `US_TREASURY_FISCAL_DATA=NOT_CONFIGURED`, `US_TREASURY_DAILY_RATES=UNAVAILABLE`, `FINRA_TRACE=FINRA_TERMS_REQUIRED`, `SEC_FORM_NPORT=NOT_CONFIGURED` | `NOT_CONFIGURED` |

The two real universes are provider-backed observations with reported sources and timestamps. The
three unavailable universes report their own reason codes; nothing was filled in. The OpenD protocol
errors are a gateway/catalog condition, not a Screener query defect, and the production OpenD session
was not restarted or re-subscribed from the test runtime.

### CI item selection repaired

`.github/workflows/imp-validate.yml` (`validate-docs`, `validate-ui`): `fetch-depth: 1` became
`fetch-depth: 0`, and the unauthenticated `git -C "$GITHUB_WORKSPACE" fetch --depth=1 origin
"$BASE_SHA"` line was removed from both jobs. Both commits are now present locally, so
`git diff --name-only "$BASE_SHA" "$HEAD_SHA"` needs no credentials. `persist-credentials: false`,
`permissions: contents: read` and the changed-path semantics are unchanged; no token is embedded and
no `pull_request_target` path was introduced.

### CI outcome — run 43092032741 (head f617f1a9)

`validate-docs`: success; step 3 `Classify CI slices` and step 5 `Check documentation links` both ran.
`validate-ui`: step 3 `Classify CI slices` ran and step 6 `Typecheck, test, and build UI` executed; the only failure
was `src/App.test.tsx:349`, where the lazy utility drawer was queried synchronously for the Provider health heading.
Fixed by awaiting `findByRole` (23/23 tests in that file pass locally). The exit-128 fetch failure is gone in both jobs.
`validate-python-changed`: now runs and fails on runner-environment items unrelated to this diff — `pandas` and `moomoo`
are not installed, `test_validate_scheduler::test_worker_count_clamp` asserts a CPU-derived count (`2 != 3`), and
`test_pf01_supervision_scenarios::ScenarioD` fails on the Linux runner. `validate-workflows`: success.

### Follow-up in the same step: cross-platform CSS imports

With the fetch failure gone, `validate-ui` next failed in 17 test files on one shared cause: `@import "./..\screenerTokens.css";`
in seven screener stylesheets. The backslash path resolves only on Windows, and `vite:css` raised
`ENOENT: no such file or directory, open './..\screenerTokens.css'` on the Linux runner. All seven now use
`@import "../screenerTokens.css";`; 532 tests in `src/components/screener` pass locally.

## Continuation pass — 2026-11-11 (after f71622a8)

### Moomoo/OpenD ETF and Futures catalogs — traced, still `UNAVAILABLE`

Request path: `GET /screener?universe=US_ETFS|FUTURES` → `screener_multi._catalog_state` →
`tools/moomoo/opend_quote_transport.OpenDQuoteTransport.fetch_etf_catalog()` /
`fetch_future_contracts([])` → vendor `ctx.get_stock_basicinfo(Market.US, SecurityType.ETF|FUTURE, codes)`
(security metadata only, no quote or history subscription).

`MOOMOO_PROTOCOL_ERROR` is emitted only when that vendor call raises, or when it returns non-`RET_OK`
after `_vendor_reason`; `_context()` failures return their own codes (`MOOMOO_SDK_MISSING`,
`MOOMOO_NOT_CONNECTED`, …). So the installed `source_error=MOOMOO_PROTOCOL_ERROR` means the vendor call
itself failed, not that the gateway was absent. `_catalog_state` keeps only `reason_code` and discards
`vendor_ret_msg`, so the production response carries no vendor text. Both universes stay `UNAVAILABLE`.

Reproducing or repairing this needs one authorized read against the production OpenD gateway (a second
client is not permitted under the current authorization) or the founder-run `tools/moomoo/probe.py`.
No provider configuration was changed and no fallback source was substituted.

### Bonds — unchanged `NOT_CONFIGURED`

`US_TREASURY_FISCAL_DATA=NOT_CONFIGURED`, `US_TREASURY_DAILY_RATES=UNAVAILABLE`,
`FINRA_TRACE=FINRA_TERMS_REQUIRED`, `SEC_FORM_NPORT=NOT_CONFIGURED`; `treasury` is `OFF` in
`/operator/config`. Enabling it requires Treasury/FINRA credentials or accepted terms. No code defect is
demonstrated and no bond prices or yields were fabricated.

### CI `validate-python-changed`

Measured on the runner (2 vCPU, Python 3.11), two root causes:

1. `test_validate_scheduler::test_worker_count_clamp` asserted
   `resolve_workers(0, IMP_VALIDATION_WORKERS=3) == 3`, but the scheduler clamps to
   `min(MAX_WORKERS_CLAMP, os.cpu_count())` = 2. Fixed by injecting `os.cpu_count` (8 and 2); the test now
   asserts the request clamp and that the machine core count remains a real cap.
2. `test_moomoo_snapshot_nan` imported pandas at module import; the runner does not install it. Guarded
   like `test_moomoo_push_cost`: the module is optional and the DataFrame case skips.

Still failing on the runner, recorded not suppressed: `test_moomoo_sdk_logging` (its child process imports
the vendor `moomoo` SDK, absent there) and `test_pf01_supervision_scenarios::ScenarioD` (its detail could
not be retrieved because the run's artifact upload itself failed with `CreateArtifact` 5xx).

### Hermetic OpenD isolation

`tests/support/hermetic_environment.py` gains `refuse_production_opend()`: it patches
`socket.socket.connect` and raises when a test dials `127.0.0.1|localhost|::1:11111` on the default
production port, yielding the refused addresses. `tests/platform/test_hermetic_opend_guard.py` proves the
guard refuses that port, allows a closed hermetic loopback port, and that `unreachable_opend_env()` is what
`moomoo_port()` reads. 26 focused tests pass (2 pandas-conditioned skips).

### CI result — run `43108799174`, head `26c19891` (supersedes the "still failing" note above)

All five jobs green: `validate-docs`, `validate-ui`, `validate-workflows`, `validate-python`,
`validate-python-changed`. `validate-python-changed` receipt: **7171 tests, 42 skipped, 0 failures,
0 errors, 393.92268274500003 s**. The two runner-only failures were diagnosed and fixed without relaxing an
assertion: ScenarioD asserted `HEALTHY` while `sec_press` was still `COLLECTING` (it now waits for the collector to
settle, not just for `PENDING` to clear), and the vendor-SDK test's `find_spec` saw the `tools/moomoo` namespace
package that a sibling test had put on `sys.path` (it now probes importability in a child interpreter).

### OpenD catalog diagnostic repair (ETF/Futures)

Failing behaviour: `GET /screener?universe=US_ETFS|FUTURES` reported `source_error=MOOMOO_PROTOCOL_ERROR` and
nothing else, so a refused request, an unsupported security type and a broken gateway were indistinguishable.
The transport (`tools/moomoo/opend_quote_transport.py`) already returned `vendor_ret_msg` beside `reason_code`;
`screener_multi._catalog_state` kept only the reason code, dropping the diagnostic before projection.

Correction: `_catalog_state` stores `vendor_ret_msg` in `_catalog_details[universe]`, and the identity-source
`provider_health` row carries it as an additive `detail` field. `_provider_detail()` collapses whitespace,
redacts bearer / `sk-` / `token=` / long-hex fragments, and bounds the text to 160 characters. The normalized
`reason` is unchanged and still the classification; a successful catalog read clears a stale detail so an old
refusal cannot outlive a reconnect.

Tests (`tests/platform/test_screener_catalog_diagnostics.py`): plain message kept; multiline and 5k messages
collapsed and bounded; bearer, `sk-`, `token=` and 32-hex fragments redacted; non-string, empty and oversized
payloads ignored; the redacted detail passes the response guard; a refusal is captured beside the reason code;
a connection failure carries no detail; a good catalog clears it.

Evidence class: `WORKING_PARTIAL` — transport translation and the diagnostic path are tested; genuine catalog
availability remains `UNAVAILABLE` until an authorized read reaches the production gateway.

### Current five-universe read (installed API, `8766`, no refresh)

Session context: `LIVE_OBSERVATIONAL` / `SIMULATION`, as-of `2026-11-07T01:59:04Z`. Provider configuration:
`finviz` CONFIGURED, `kraken` ON, `opend` EXTERNAL, `treasury` OFF, `finra` NEEDS_SETUP.

| Universe | Rows | Source / health | Timestamp | Status |
|---|---|---|---|---|
| US Equities | **4,617** | `FINVIZ_ELITE=HEALTHY` | `2026-11-11T22:49:11Z` | `WORKING_REAL` |
| Crypto | **1,348** | `KRAKEN_SPOT_PUBLIC=CURRENT` | `2026-11-11T22:49:33Z` | `WORKING_REAL` |
| US ETFs | 0 | `MOOMOO_OPEND_ETF_CATALOG=UNAVAILABLE` / `MOOMOO_PROTOCOL_ERROR`, no `detail` on the installed build | — | `UNAVAILABLE` |
| Futures | 0 | `MOOMOO_OPEND_CONTRACT_CATALOG=UNAVAILABLE` / `MOOMOO_PROTOCOL_ERROR`, quote source `NOT_ENTITLED_OR_UNVERIFIED` | — | `UNAVAILABLE` |
| Bonds | 0 | `TREASURY_NOT_CONFIGURED`, `FINRA_TERMS_REQUIRED` (`LICENSED_TRACE_FEED_REQUIRED`) | — | `NOT_CONFIGURED` |

The installed API predates this branch, so it still returns `detail: null` for the catalog rows — the diagnostic
repair is verified in tests, and appears in production only after a separately authorized deploy.

### Specialist panel evidence (unchanged contracts)

| Panel | Evidence today | Status |
|---|---|---|
| connectivity | `/provider/health`, `/provider/finviz/health`, `/operator/{diagnostics,readiness,lifecycle/status}` 200 (isolated) | `WORKING_FIXTURE` |
| order_flow | `/workspace/{symbol}/order-flow` 200 (isolated) | `WORKING_FIXTURE` |
| cvd | CVD/CVD-history routes 200 (isolated) | `WORKING_FIXTURE` |
| level2 | order-book lane 200 (isolated) | `WORKING_FIXTURE` |
| charts | charts/current-kline routes 200 (isolated); OpenD bars `UNAVAILABLE` | `WORKING_PARTIAL` |
| futures | futures lane 200 (isolated); catalog `UNAVAILABLE` on installed OpenD | `UNAVAILABLE` |
| options | options lane 200 (isolated) | `WORKING_FIXTURE` |
| short_squeeze | squeeze lane 200 (isolated) | `WORKING_FIXTURE` |
| rates_curve | `/workspace/{symbol}/disclosure`, rates lanes 200 (isolated) | `WORKING_FIXTURE` |
| news | RSS collector + `/screener/news` contract; `newsapi` `NEEDS_SETUP` | `WORKING_PARTIAL` |
| ai_screener | `/screener/ai` status routes 200; `anthropic`/`openai` `NEEDS_SETUP`, no paid calls | `WORKING_FIXTURE` |
| institutional | institutional-flow lane 200 (isolated) | `WORKING_FIXTURE` |
| congress_gov | disclosure lane 200 after the guard repair | `WORKING_FIXTURE` |
| setup | `/operator/config` (`secrets_included=false`), readiness, setup checklist 200 | `WORKING_REAL` (diagnostics only) |

No `403 MODE_BLOCKED` replay response is counted as a defect or as live evidence.

#### Transport-level coverage (real translation code)

`tests/providers/test_opend_catalog_transport.py` drives the real
`OpendCurrentKlineSession.fetch_etf_catalog()` / `fetch_future_contracts()` against a stubbed vendor context
(no socket, port `1`): valid catalog, empty-but-valid catalog, entitlement refusal
(`MOOMOO_QUOTE_NOT_ENTITLED`), unsupported request (`MOOMOO_PROTOCOL_ERROR` + vendor words), vendor exception
(classified and named), non-string payload (no message), gateway reason passthrough, and the `codes` argument
forwarded unchanged. 11 tests.

Classification: the transport translation is **verified by test**, the gateway itself is **unverified** — no
authorized read has observed a successful ETF or Futures catalog.

### Final candidate CI — run `43115130079`, head `902bed8b`

All five jobs succeeded: `validate-ui`, `validate-docs`, `validate-workflows`, `validate-python`,
`validate-python-changed`. The changed-tier receipt is **7190 tests, 42 skipped, 0 failures,
0 errors, 385.2 s**. Readiness: development verified for the scoped fixes; genuine OpenD catalog
connectivity and Bonds remain externally blocked; nothing deployed, merged, or released.

### OpenD catalog root cause and repair (2026-11-11)

Authorized bounded read-only probe against the running gateway (`127.0.0.1:11111`, metadata request only,
no subscriptions, context closed immediately):

| Check | Result |
|---|---|
| Vendor SDK | `moomoo-api 10.12.7208` |
| Quote login | `VALID` |
| QoT entitlement | `true` |
| ETF catalog | **6,426 rows**, no reason code, 9.6 s |
| Futures catalog | **13,423 contracts**, no reason code, 8.1 s |
| Production client session | unaffected; `8766`/`8767`/`11111` listeners unchanged |

**Root cause.** The catalog path calls `load_vendor_sdk()`, and the portable runtime had no `moomoo-api`
installed at all (`load_vendor_sdk()` returned `None`). The declared pin (`10.10.7008`) was never installed in
that runtime, so every ETF and futures catalog request failed closed and the Screener surfaced only a generic
`MOOMOO_PROTOCOL_ERROR`. This is an environment/dependency defect, not a vendor refusal and not an entitlement
problem — the vendor serves both catalogs.

**Repair.** The SDK is installed into the installed runtime and the dev venv (both `10.12.7208`), and the pin in
`tools/moomoo/requirements-opend.txt` / `docs/engineering/DEPENDENCIES.md` now matches the verified version.

**End-to-end verification** (candidate API on `8790`, isolated state, live observational, real gateway):

| Universe | Catalog | Admitted | Evidence |
|---|---|---|---|
| Futures | `HEALTHY` (13,423 contracts) | **182** | real symbols (`ZWZ26`, `ZTZ26`, `ESZ26`); `search=ES` narrows to 13; quote source still `UNAVAILABLE` |
| US ETFs | `HEALTHY` (6,426 rows) | 0 in isolation | admission needs the Finviz classification reference; the isolated state has no Finviz key, so it fails closed with `CLASSIFICATION_UNAVAILABLE` — the production instance reports `FINVIZ_ELITE=HEALTHY` with 4,617 equities |

Classification: futures catalog = `WORKING_REAL`; ETF catalog = `WORKING_REAL`, ETF admission = `WORKING_PARTIAL`
until verified in the installed application, where the classification key exists.

### Candidate CI and release readiness — run `43123238747`, head `4afe0949`

All five jobs succeeded (`validate-ui`, `validate-docs`, `validate-workflows`, `validate-python`,
`validate-python-changed`) after aligning `VENDOR_SDK_PIN` with the requirements pin; the earlier head `6fe6b6c1`
had failed the changed tier on exactly that split.

**Installed runtime state (changed, reversible).** `moomoo-api 10.12.7208` is now installed in the portable
runtime. The installed application still returns `MOOMOO_PROTOCOL_ERROR` for both catalogs because its code
predates the catalog diagnostic and SDK-shadowing fixes — the SDK alone does not repair the old code path.

**Release rehearsal.** `git archive HEAD` staged 6,903 files at `D:\IMP
-20261111-lane-a-v14`; `compileall`
on `src` and `tools` exited 0 and the installed runtime imported `ui_api.server`, `ui_api.screener_multi` and
`load_vendor_sdk()` (10.12.7208) from the staged tree. The staged tree differs from the installed tree in
**3,591** source files, so the release is a full upgrade with a state/schema migration assessment, not a file
sync. Production (`8766`→1476, `8767`→8940, `11111`→28396) was not restarted, stopped or reconfigured.

### Deployed to the installed application (2026-11-12T00:36Z)

Release executed through the established mechanism: preimage + state backup → `STOP_PORTABLE` → staged-tree sync →
`START_PORTABLE` → acceptance. Candidate `4afe0949`; schema unchanged (candidate `SCHEMA_VERSION = 13`, live
`schema_meta` = 13), so no migration ran. Preimage `release-backups/20261111-lane-a-v14/` (3,358 src, 379 tools,
126 UI files) and `state/imp-state.sqlite3` (+WAL) retained for rollback.

| Universe | Installed result | Source health | Status |
|---|---|---|---|
| US Equities | **4,617** | `FINVIZ_ELITE=HEALTHY` | `WORKING_REAL` |
| Crypto | **1,348** | `KRAKEN_SPOT_PUBLIC=CURRENT` | `WORKING_REAL` |
| US ETFs | **5,809** | `MOOMOO_OPEND_ETF_CATALOG=HEALTHY`, Finviz classification `HEALTHY` | `WORKING_REAL` |
| Futures | **182** | catalog `HEALTHY`; quote source `NOT_ENTITLED_OR_UNVERIFIED` | `WORKING_REAL` catalog, quotes `NOT_CONFIGURED` |
| Bonds | 0 | `TREASURY_NOT_CONFIGURED`, `FINRA_TERMS_REQUIRED` | `NOT_CONFIGURED` |

Session: `LIVE_OBSERVATIONAL`, `INTERNAL_SIMULATION`, authority `PAPER_ONLY`. Paging and search verified in the
installed app (ETF page 2 from offset 2; futures `search=ES` → 13). UI: Vite dev on `127.0.0.1:5173` serves the
candidate sources (`/src/components/screener/ScreenerPage.tsx` compiles 200) with the built bundle also deployed
to `ui/dist`.

**One release defect found and fixed.** The first restart failed with `UI_STORE_SOURCE_MISSING`: the installed
sibling `projects/short-squeeze-project` was empty, while the pinned replay fixture it needs was only in the dev
worktree. The old API had been running since before that file disappeared, so only a restart exposed it. The
fixture was restored and its sha256 matches the pin (`6895533A…389E3A`). No candidate code was at fault.

**Paper continuity.** After the restart the controller reported `RUNNING` (worker alive, cycle 13,906, heartbeat
current), the same account `507F5D0E…`, experiment `PPE-8302…`, one restored position and zero working orders.
Execution authority stayed `PAPER_ONLY`; no order, arming, policy or ledger change was made by this release.

#### Browser acceptance of the installed UI (2026-11-12T00:40Z)

Loaded `http://127.0.0.1:5173/`, which routes to `/screener`. Rendered: IMP header, exactly three primary
destinations (`Screener` pressed, `Portfolio`, `Research`), `Settings` / `Diagnostics` header utilities, the five
universe options (`US Equities`, `Futures`, `ETFs`, `Bonds`, `Crypto`), the screener grid with live rows (SHFS,
NVDA, SCKT, CENN, CRWV…), the AI status panel and replay controls. Console held only the Vite connection and the
React DevTools notice — no errors. The page banner correctly states that the UI mode selection does not change
backend authority, and flags that the browser's saved `Demo` selection differs from the backend's
`LIVE_OBSERVATIONAL` session; switching the mode is a local UI choice, not an authority change.

### Browser verification of the ETF and Futures universes (installed backend, 2026-11-12T01:24Z)

Driven through the real universe control on `http://127.0.0.1:5173/screener`, against `8766` via the Vite proxy.

**US ETFs** — grid label `ETFs screener`, **5,809 results**, columns `Symbol, Company, Exchange, Price, Chg %, Volume,
Bid, Ask`. Rows carry real provider data once the quote window fills (`AAA 24.83 · 1.38K vol · 24.74/25.10 · 1.445%`);
newly listed symbols honestly show `unavailable`/`stale` rather than a fabricated price. Tabs offered:
`Overview, Performance, Custom, News, Congress, Preview, AI`. Panels unavailable: `Futures Context`,
`Short Squeeze`, `Rates & Curve`; the other specialist panels are enabled.

**Futures** — grid label `Futures screener`, **182 results**, columns `Symbol, Root, Company, Exchange, Expiry, DTE,
Lead, Price, Chg %, Volume`. Identity is real and futures-specific (`10YX26 · 10-Year Yield · CBOT · 2026-11-30 ·
DTE 19`). Every quote cell reads `unavailable`, matching the backend's `NOT_ENTITLED_OR_UNVERIFIED` quote source.
Tabs: `Overview, Contract, Performance, Custom, News, Positioning, Preview, AI`. All specialist panels are
unavailable, including `Futures Context`, so futures has no panel-level evidence surface yet.

**Gaps recorded (not defects in this release).**
1. Futures quotes are unentitled, so the universe is catalog-only; price/volume stay `unavailable` by design. What the
   account needs, and the one code change that was required, are recorded in the futures-entitlement note below.
2. `Futures Context` was unavailable in the futures universe at the time of that pass; it is wired now — see the
   futures-section note below.
3. ETF `Short Squeeze` and `Rates & Curve` are unavailable; both depend on equity-specific inputs absent from ETFs.
4. One transient `502` appeared in the console during a universe switch while the backend restarted; no resource
   currently returns ≥400 and the request set is otherwise all `200`.
5. The header mode chip kept a browser-local `Demo` selection while the backend reported `LIVE_OBSERVATIONAL`. Fixed:
   `ProductEntry` now adopts `modeForContext(as_of_context)` — `PAPER` under paper authority, `LIVE` for live/delayed
   data without execution, `DEMO` for replay/capture — and re-syncs whenever the session changes, so a reload can no
   longer outlive the session it was saved against. A deliberate switch still holds until the session moves, and
   detached windows subscribe to the same change instead of keeping the mode they opened with.

### Futures Context wired for the Futures universe (2026-11-12T01:52Z)

The panel existed but had no futures path: the `FUTURES` universe spec did not list `futures` in `panels`, the route
rejected the universe with `PANEL_UNAVAILABLE_FOR_UNIVERSE`, and `ScreenerPreviewService.futures_context` resolved only
equity rows. Wiring, in four places:

1. `screener_universes.py` — the `FUTURES` spec now admits `futures` alongside `news, institutional, connectivity,
   ai_screener`.
2. `server.py` — `GET /screener/futures-context` passes the request's `universe` through instead of always assuming
   equities.
3. `screener_preview.py` — `futures_context(instrument_id, *, universe)` resolves a futures selection through
   `multi_screener_service().row_for(..., universe=FUTURES)` and returns `FUTURES_CONTRACT_SPEC_V1`.
4. `FuturesContextPanel.tsx` — the futures state reads as current contract terms (`contract terms` clock) and names the
   surface `Verified contract specification for <symbol>`, instead of claiming a sector-based relationship.

**What it shows, and why it shows that.** The OpenD projection publishes exactly one lead contract per root, so there are
no sibling contracts to relate and no equity-style sector map to invert. Inventing one would fabricate a relationship the
data does not carry, so the panel reports the selected contract's own admitted terms — root, venue, contract month, last
trade date, DTE — plus, when the contract has an IMP futures spec, the arithmetic point value
(`tick × multiplier`). Quotes are declared `FUTURES_QUOTES_NOT_ENTITLED` and every quote cell renders "Price unavailable —
futures quotes not entitled" rather than a blank or a stale number.

**Verified in the installed UI** (`127.0.0.1:5173`, API `8766`, reloaded after the restart):

| Selection | Panel header | Content |
|---|---|---|
| `10YX26` | `10YX26 · context only`, `CURRENT`, `1 unavailable`, `contract terms` | `CONTRACT SPEC · 10-Year Yield NOV6 · Root 10Y on US_CBOT; contract month 202611; last trade 2026-11-30 (19 days to expiry)` |
| `ESZ26` | `ESZ26 · context only`, `CURRENT`, `2 unavailable`, `contract terms` | `CONTRACT SPEC · E-mini S&P 500 DEC6 · Root ES on US_CME; 2026-12-18 (37 days)` and `POINT VALUE · Tick 0.25 × multiplier 50 = $12.50 per tick, $50.00 per point` |

`GET /screener/futures-context?instrument=…&universe=FUTURES` returns `200` with `FUTURES_CONTRACT_SPEC_V1`; `universe=CRYPTO`
still returns `400 PANEL_UNAVAILABLE_FOR_UNIVERSE`; the equity path is unchanged (`/screener/futures-context?instrument=NVDA`
still returns the `FUTURES_CONTEXT_MAP_V1` items). Console is clean after the run — one duplicate-key warning surfaced during
the first pass because both spec rows shared the contract root as their React key, fixed by keying on
`root:relationship_type`.

### Sector links carry several roots (2026-11-12T23:59Z)

`FUTURES_CONTEXT_MAP_V1` keyed each sector to a single index root, so only industry triggers could produce two rows of
the same relationship type. The sector table is now an ordered list of `(root, reason)` pairs: Energy → `CL` + `NG`,
Basic Materials → `GC` + `SI` + `HG`, Technology and Communication Services → `NQ`. Every row states the reason its
own trigger carries (`Energy sector: crude-oil underlying context.`), so a two-`UNDERLYING` payload explains each root
separately. When an industry and its sector reach the same root, the more specific industry reason is kept and the root
is listed once, which keeps `root:relationship_type` unique for the panel's React keys.

Covered by `test_screener_s3` (sector links, precedence, dedupe, payload rows) and `test_screener_s4` (payload pair
uniqueness); 133 backend tests pass across s3/s4/s5. `FuturesContextPanel.test.tsx` renders a two-`UNDERLYING` payload
and checks both sector reasons plus the `0/2 priced` clock, and pins an empty list as `0/0 priced` with no rows.

### Futures quote entitlement: what it needs, and what was prepared (2026-11-12T02:40Z)

**The requirement is account-side, not code.** Moomoo's permission table gates US futures quotes on two things: an opened
futures account, and a CME Group futures quote package (`CME Group Futures LV2`, covering CME, CBOT, NYMEX and COMEX, or
the per-exchange LV2 purchases). Without the futures account the vendor returns no futures quotes at all; with it but
without the package, the snapshot call is refused. Equity/ETF permissions do not cover this — the same login that prices
6,000 ETFs is refused on `US.ESZ26`. That refusal is what the transport reports as `MOOMOO_QUOTE_NOT_ENTITLED`.

**The data path needed no change.** `fetch_future_quotes` → `MultiUniverseScreener.window` → `_quote_from_futures_snapshot`
already turns an entitled snapshot row into a `LIVE` quote with price, change, volume, open interest, bid/ask and spread,
and refuses to invent one when the mode or clock is wrong. The new test
`test_entitled_futures_quotes_price_the_window_and_the_source_row` drives a transport that returns entitled rows and shows
the window pricing at `6012.25` with volume, so the only work left on the day entitlement lands is the account purchase.

**The one code fix.** The screener reported the futures quote source as `UNAVAILABLE` / `NOT_ENTITLED_OR_UNVERIFIED`
unconditionally — a fixed claim that would have kept saying "not entitled" after the account was entitled and the grid was
priced. `MultiUniverseScreener` now records each futures window's actual outcome (refusal reason, whether any row priced)
and derives the `QUOTE_SOURCE` row from it:

| Last futures window | Reported source |
|---|---|
| none yet | `UNAVAILABLE` / `NOT_ENTITLED_OR_UNVERIFIED` (unverified, not asserted) |
| priced at least one contract | `HEALTHY`, no reason |
| refused for entitlement | `UNAVAILABLE` / `NOT_ENTITLED_OR_UNVERIFIED` |
| any other refusal | `UNAVAILABLE` / that reason (`PROVIDER_UNAVAILABLE`, `NO_CURRENT_FEED`, …) |

`invalidate_catalogs()` clears the observation alongside the refusal cache, so a reconnect re-measures instead of
repeating a stale verdict.

**To light it up, in order.** (1) Open the futures account at the broker. (2) Buy `CME Group Futures LV2` (or the four
per-exchange LV2 packages). (3) Restart OpenD so it picks up the new permissions, then run
`tools/moomoo/probe.py`, which already probes `US_FUTURES_QUOTE` with `get_market_snapshot` on a real futures listing and
records `account_entitled`. (4) Open the Futures universe: the first `/screener/window` call refreshes quotes, prices the
visible rows, and flips the reported source to `HEALTHY`; the refusal cache is at most `QUOTE_REFUSAL_TTL_SECONDS` (300 s),
so a restart or `invalidate_catalogs()` makes it immediate. No deploy is needed for any of those steps.
