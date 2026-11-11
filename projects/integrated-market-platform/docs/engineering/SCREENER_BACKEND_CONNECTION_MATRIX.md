# Screener backend connection matrix

**Status:** Connection inventory for the Lane A v1.4 shell (`fix/lane-a-v14-visual-qa`, PR #512).
**Scope:** Existing capabilities only. No provider, endpoint, schema, or execution-policy change is proposed here.
**Source revision:** `84544089dd7b1b05b728b558c6df8495728dc244` (reverified against the remote before this work).

The success criterion for this surface is not that a panel renders. It is that each
capability reaches its real contract, presents truthful data, obeys the operating
mode, and fails closed. This document records what actually reaches what, and what
has not been exercised.

## Evidence classes

| Class | Meaning |
|---|---|
| **E1** | Isolated replay HTTP response recorded on 2026-11-10 — `LANE_A_ISOLATED_BACKEND_VALIDATION.md` |
| **E2** | Automated test executed for this change (unit and HTTP response guard) |
| **E3** | Contract traced in source: client schema → server handler → service → source |
| **E4** | Committed UI test evidence (Vitest / Screener browser gate) |
| **E5** | Not exercised |

A stub-provider pass is never recorded as provider connectivity. A fixture response is
never recorded as live data.

## Status vocabulary

`WORKING_REAL` · `WORKING_FIXTURE` · `WORKING_PARTIAL` · `NOT_CONFIGURED` ·
`UNAVAILABLE` · `BROKEN` · `UNVERIFIED`

## The operating-mode gate decides most of this matrix

`UiApiHandler._authorize_request` refuses every current-market Screener and discovery
route before any import, cache, provider demand, or mutation unless the store is
`LIVE_OBSERVATIONAL`/`BROKER_DELAYED` and not controlled replay:

```
current_market_route = (/screener or /screener/* except GET /screener/history) or /discover/*
→ 403 MODE_BLOCKED
```

So in the only runtime this worktree can reach (admitted replay) the honest status of
the current-market grid, preview, and all fourteen provider panels is **UNAVAILABLE by
design**, not "broken". `GET /screener/history` is the single replay projection and
reads admitted bars only.

## A. Session, shell, and authority

| Capability | Frontend | Endpoint → handler | Source | Status | Evidence |
|---|---|---|---|---|---|
| Session facts / replay cursor | `ScreenerEntry`, session ribbon | `GET /context` → `build_context_payload` | Replay store (`FIXTURE_REPLAY`, as-of, execution authority) | `WORKING_REAL` | E1 (200; `execution_authority=BLOCKED`) |
| Auth status | `OperatorLoginGate` | `GET /auth/status` → `build_auth_status_payload` | Loopback trust | `WORKING_REAL` (local dev only) | E1 (200; `LOOPBACK_TRUST`, `session_required=false`) |
| Auth session | shell admission | `GET /auth/session` → `build_auth_session_payload` | Loopback principal | `WORKING_REAL` (local dev only) | E1 (200; role `ADMIN`, `token=null`) |
| Foreign-origin refusal | all API calls | exact `Origin` check | — | `WORKING_REAL` | E1 (403 `ORIGIN_NOT_ALLOWED`) |
| Controlled replay scrub | replay controls | `POST /replay/scrub`, `GET /replay/session` | Controlled replay | `UNVERIFIED` | E3 |
| Capability chips / detached windows | `CapabilityDock`, `DetachedWindow` | `GET /context` only | browser-local presentation | `WORKING_REAL` | E3, E4 |
| Security readiness | Diagnostics drawer | `GET /security/readiness` | P5 model-only posture | `UNVERIFIED` | E3 |

## B. Main Screener — five universes

Registry is exactly five universes (`ui_api/screener_universes.py`), pinned by
`tests/platform/test_screener_s9.py` / `test_screener_s10.py` / `test_screener_s11.py`.
Each universe runs the one canonical query (`screener_query.py`); no universe has a
separate architecture.

| Universe | Membership source | Quote source | Status (this runtime) | Evidence |
|---|---|---|---|---|
| `US_EQUITIES` | Finviz Elite `geo_usa`, non-ETF reference | Moomoo OpenD live BBO/trades | `UNAVAILABLE` in replay; `NOT_CONFIGURED` live | E1 (403 `MODE_BLOCKED`), E3 |
| `US_ETFS` | provider type `ETF` **and** reference ETF classification | Moomoo OpenD | `UNAVAILABLE` / `NOT_CONFIGURED` | E3 |
| `FUTURES` | current dated lead contract per provider alias | Moomoo OpenD | `UNAVAILABLE` / `NOT_CONFIGURED` | E3 |
| `BONDS` | CUSIP-identified marketable Treasuries (XA-01) | XA-01 reference / observed operation price | `UNAVAILABLE` / `NOT_CONFIGURED` | E3 |
| `CRYPTO` | venue-qualified spot pairs (XA-01, e.g. `BTC/USD` on Kraken) | XA-01 venue | `UNAVAILABLE` / `NOT_CONFIGURED` | E3 |

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Current market grid | `ScreenerPage`, `ScreenerToolbar` | `GET /screener` → `read_screener` → `multi_screener_service` | `UNAVAILABLE` (replay, fail-closed) | E1 (403 `MODE_BLOCKED`) |
| Historical replay grid | `ScreenerReplaySurface` | `GET /screener/history` → `build_screener_history` | `WORKING_FIXTURE` | E1 (200, BIYA row, `not_current_market=true`, source `ADMITTED-SHORTSQ-BIYA-BARS-001`) |
| Replay empty states | `ScreenerReplaySurface` | `GET /screener/history` | `WORKING_FIXTURE` | E1 (`REPLAY_UNIVERSE_NOT_ADMITTED`, `NO_MATCHING_REPLAY_INSTRUMENT`) |
| Saved screens / views / layout | `useScreenerScreenCommands` | `GET|POST /screener/config` → `read_config` | `UNVERIFIED` | E3 |
| Quick preview | `QuickPreview`, `PreviewChart` | `GET /screener/preview` → `read_preview` | `UNAVAILABLE` (replay) | E1 (403) |
| Quote window (≤32, released on unload) | `ScreenerDock` quote window | `POST /screener/window`, `/screener/window/release` | `UNAVAILABLE` (replay) | E3 |
| Panel demand lifecycle | `ScreenerDock` | `POST /screener/panels`, `/screener/panels/release` | `UNAVAILABLE` (replay) | E3 |

## C. The fourteen specialist panels

`PANEL_IDS` and `/screener/config` version 1 are unchanged. Every panel keeps its own
clock/state (`screener-specialist/1.0.0`), guards instrument identity client-side, and
is gated by demand while open.

| # | Panel | Frontend | Endpoint → handler | Underlying service | Status |
|---|---|---|---|---|---|
| 1 | Cross-Asset | `ConnectivityPanel` | `GET /screener/connectivity` → `ConnectivityService.read` | XA-01 identities + Options/Futures/Rates relations | `UNAVAILABLE` (replay) |
| 2 | Order Flow | `OrderFlowPanel` | `GET /screener/order-flow` → `specialist_service().order_flow` | Moomoo trades (aggressor NATIVE/INFERRED) | `UNAVAILABLE` / `NOT_CONFIGURED` |
| 3 | CVD | `CvdPanel` | `GET /screener/cvd` → `.cvd` | IMP-derived from order flow (`DERIVED`) | `UNAVAILABLE` |
| 4 | Level 2 | `Level2Panel` | `GET /screener/depth` → `.depth` | Moomoo L2 entitlement | `UNAVAILABLE` / `NOT_ENTITLED` possible |
| 5 | Charts | `ChartsPanel`, `ExpandedChart` | `GET /screener/chart` → `preview_service().chart` | provider bars + derived S/R | `UNAVAILABLE` |
| 6 | Futures Context | `FuturesContextPanel` | `GET /screener/futures-context` → `.futures_context` | futures mapping + quotes | `UNAVAILABLE` |
| 7 | Options | `OptionsPanel` | `GET /screener/options` → `read_options` | option chain provider | `UNAVAILABLE` |
| 8 | Short Squeeze | `ShortSqueezePanel` | `GET /screener/squeeze` → `read_squeeze` | FINRA/Reg SHO + SEC FTD evidence | `UNAVAILABLE` |
| 9 | Rates & Curve | `RatesCurvePanel` | `GET /screener/rates-curve` → `bond_screener_service().rates_curve` | XA-01 Treasuries + FRED/NY Fed | `UNAVAILABLE` |
| 10 | News & Analysis | `NewsAnalysisPanel` | `GET /screener/news/instrument`, `/screener/news`, `/screener/news/activity` | news providers + FinBERT | `UNAVAILABLE` |
| 11 | AI Screener | `AiScreenerPanel`, `PaperAutomationPanel` | `GET /screener/ai-screener/preview`, `POST /screener/ai-screener`, runs/history/coverage | inference boundary + evidence packet | `UNAVAILABLE` (replay); explicit action only |
| 12 | Institutional & Whale | `InstitutionalPanel` | `GET /screener/participants/ownership|positioning|instrument` | Form 4/13D/13G/13F, CFTC | `UNAVAILABLE` |
| 13 | Congress & Government | `CongressGovPanel` | `GET /screener/participants/congress` | House PTR, federal awards, lobbying (as filed) | `UNAVAILABLE` |
| 14 | Setup | `SetupPanel` | `GET /screener/setup`, `/screener/setup/ai` | capability remedies; calls no model | `UNVERIFIED` |

Additional panel-adjacent read paths confirmed present: `/screener/trade-lifecycles[/{id}]`,
`/screener/next-session[/{id}]`, `/screener/reevaluation/{status,history}`,
`/screener/action-decisions`, `/paper/risk-control/sma-stop[/{config,history,evaluation}]`.

## D. AI, sentiment, assistant

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Assistant status | `AssistantSidecar` | `GET /assistant/status` → `build_assistant_status` | `WORKING_REAL` (grounded, `llm_configured=false`) | E1 (200; `READ_ONLY_NO_EXECUTION`) |
| Conversation create | `AssistantSidecar` | `POST /assistant/conversations` | `WORKING_FIXTURE` | E1 (200) |
| Prompt / message read | `AssistantSidecar`, `AssistantHistoryPage` | `POST .../prompt`, `GET .../messages` → `_send_json` response guard | **repaired in this change** — was `BROKEN` (500 `UI_SECRET_LEAK_BLOCKED`) | E1 (500 pre-fix), E2 (post-fix) |
| News sentiment (FinBERT) | `NewsAnalysisPanel` | `/screener/news*` | `UNAVAILABLE` (replay) / `NOT_CONFIGURED` | E3 |
| News synthesis | `NewsAnalysisPanel` | `POST /screener/news/synthesis`, preview/engine | explicit action only; `UNAVAILABLE` | E3 |
| AI Screener runs | `AiScreenerPanel` | `/screener/ai-screener/runs/*` | explicit action only; `UNAVAILABLE` (replay) | E3 |

## E. Research (integrated dock panel)

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Evidence analytics | `ResearchOverviewSection`, `ResearchEvidenceSection` | `GET /research/analytics` | `WORKING_FIXTURE` | E1 (200; 4 available, 1 explicitly unavailable) |
| Walk-forward models | `ResearchValidationSection` | `GET /research/models` | `WORKING_FIXTURE` | E1 (200; 2,763 signals/folds, 0 abstentions) |
| Simulation ledger | `ResearchSimulationSection`, `SimulationHarnessMetricsPanel` | `GET /research/simulation` | `WORKING_FIXTURE` | E1 (200; 500 fills, reconciliation `PASS`, deterministic) |
| Chart Lab | `lab-shared` | none (local synthetic) | `WORKING_REAL` (local) | E3 |
| Paper performance reports | evaluation surfaces | `GET /evaluation/paper-performance/*` | `UNVERIFIED` | E3 |
| Prospective evaluation | evaluation surfaces | `GET /evaluation/prospective/*` | `UNVERIFIED` | E3 |
| Stored evidence review | evidence surfaces | `GET /evaluation/evidence/*` | `UNVERIFIED` | E3 |

## F. Opportunities, investigations, workspace

| Capability | Frontend | Endpoint | Status | Evidence |
|---|---|---|---|---|
| Ranked opportunity queue | Radar dock panel (`OpportunityQueue`) | `GET /opportunities/summary`, `/opportunities/{id}*` | `UNVERIFIED` | E3 |
| Attention signals | `AttentionFeed` | `GET /attention` | `UNVERIFIED` | E3 |
| Investigation views | `WorkspaceIndex` | `GET /operator/investigations[/{id}]` | `UNVERIFIED` | E3 |
| Instrument investigation | Workspace lanes | `GET /workspace/{symbol}/{squeeze,order-flow,options,evidence,disclosure,institutional-flow,futures,catalyst,fund-etf,order-book,large-transactions}` | `UNVERIFIED` | E3 |
| Instrument identity/search | `instrument-selector` | `GET /instruments/{id}/overview|capabilities`, `/instruments/search`, `/symbols/search`, `/market-state/{id}` | `UNVERIFIED` | E3 |
| Opportunity acknowledgement | `radarOperatorActions` | `POST /opportunities/...` ack | mutation; not exercised | E3 |

## G. Paper trading and Portfolio

| Capability | Frontend | Endpoint → handler | Status | Evidence |
|---|---|---|---|---|
| Account / positions / P&L | `PaperPortfolioPage`, `PaperPortfolioObservability`, `ModePortfolioRoute` | `GET /paper/portfolio?view_mode=` → paper projections | `WORKING_FIXTURE` | E1 (200; `$1,000,000`, 0 positions, `execution_authority=BLOCKED`) |
| Equity history | Portfolio | `GET /paper/equity-history` | `UNVERIFIED` | E3 |
| Order history | `PaperOrderHistory` | `GET /paper/order-history` | `UNVERIFIED` | E3 |
| Trades | `PaperExperimentPanel` | `GET /paper/trades` | `UNVERIFIED` | E3 |
| Preview → submit → cancel | `PaperDecisionCockpit` (Workspace only) | `POST /paper/orders/preview|/paper/orders|/paper/orders/cancel` | `NOT_CONFIGURED` here — requires `IMP_PAPER_EXECUTION=1` + `INTERNAL_SIMULATION` + `PAPER_ONLY` | E3 |
| Session lifecycle | cockpit | `POST /paper/sessions`, `/paper/sessions/close` | same authority gate | E3 |
| Trace / strategy profitability | cockpit trace drawer | `GET /paper/trace`, `/paper/strategy-profitability` | `UNVERIFIED` | E3 |
| Risk context | cockpit | `GET /paper/risk`, `/paper/risk-control/sma-stop*` | `UNVERIFIED` | E3 |
| Automation controller | `PaperAutomationPanel` | `GET /paper/automation/{status,report,history}`, `POST /paper/automation/arm|configure|emergency-stop` | reads `UNVERIFIED`; mutations not exercised | E3 |
| Forward tests | Research/portfolio bridge | `GET /paper/forward-tests*` | `UNVERIFIED` | E3 |
| Broker paper (Tradier sandbox) | not surfaced in the shell | `/paper/broker/*` | `NOT_CONFIGURED` | E3 |
| Live canary | Live mode only | `/canary/*` | `NOT_CONFIGURED` (requires Live mode) | E3 |

No Paper order, experiment creation, arming, or execution-state change was performed by
this integration work. `evaluateModeContext`, `canUsePaperActions`, the preview
requirement, and the Workspace-only submit boundary are unchanged.

## H. Settings and Diagnostics

| Capability | Frontend | Endpoint | Status | Evidence |
|---|---|---|---|---|
| Provider health | Diagnostics drawer | `GET /provider/health` → `build_provider_health_payload` | `WORKING_REAL` (honest `NOT_APPLICABLE` in replay) | E1 (200) |
| Finviz diagnostics | Diagnostics | `GET /provider/finviz/health` | `UNVERIFIED` | E3 |
| Operator diagnostics | Diagnostics | `GET /operator/diagnostics` | `UNVERIFIED` | E3 |
| Readiness | Diagnostics | `GET /operator/readiness` | `UNVERIFIED` | E3 |
| Lifecycle status | Settings | `GET /operator/lifecycle/status` | `UNVERIFIED` | E3 |
| Masked configuration | `OperatorSettingsPage` | `GET /operator/config` | `UNVERIFIED` | E3 |
| Provider credential write | Settings | `POST /operator/config/provider` | mutation; not exercised; secrets stay in existing store | E3 |
| Refresh provider | Control panel | `POST /operator/providers/{id}/refresh` | not exercised | E3 |
| Lifecycle action | Control panel | `POST /operator/lifecycle/actions` | not exercised | E3 |

## Defect found and repaired

**Assistant message contract — `BROKEN` → repaired.**

- **Defect:** every grounded assistant response and message read returned
  `500 UI_SECRET_LEAK_BLOCKED`. The stored answer was valid; the response guard refused
  its own payload.
- **Affected contract:** `assistant.service._message_payload` publishes
  `provenance.tokens_prompt` / `tokens_completion` as whole-number counters.
  `assert_no_secrets_in_payload` classifies any key containing `token` as credential-shaped
  and only allows numeric values for an explicit counter allowlist.
- **Fix:** the two exact counter names were added to `_MODEL_TOKEN_COUNT_KEYS`
  (`platform/security/leak_audit.py`). Whole-number values only.
- **Regression tests** (`tests/assistant/test_service.py`): message-read payload passes the
  guard; prompt-response payload passes; a credential *string* under either name is still
  blocked; a fractional counter is still blocked; and the message body is actually served
  over HTTP instead of `500`. The existing parity/prefilter suite still passes.
- **Result:** `27` focused tests green (7 assistant + 20 leak-audit); the fail-closed
  properties are unchanged.

No other endpoint mismatch was found: 92 UI API paths were compared with the server route
table, and every provider-independent path resolves. `/paper/automation/*` resolves through
`PAPER_AUTOMATION_READ_PATHS` rather than literal route strings.

## Verification boundary — what this document does not claim

- No live provider was contacted. Moomoo OpenD, Finviz Elite, FRED, CFTC, and news
  credentials are absent from this worktree, and production was not touched.
- The current-market grid, the fourteen provider panels, and the AI/news paths are
  therefore `UNAVAILABLE`/`NOT_CONFIGURED` here. Their contracts are traced, not proven at
  the wire.
- The assistant repair is proven by automated tests at the service and HTTP-response
  boundary. It was **not** re-run against a freshly started isolated API process in this
  change; the pre-fix failure was recorded in `LANE_A_ISOLATED_BACKEND_VALIDATION.md`.
- Paper mutations, opportunity acknowledgements, credential writes, and lifecycle actions
  were deliberately not exercised.
- Every `UNVERIFIED` row above needs an explicit read-only probe before it may be described
  as working.

## Required corrective work / authorization

1. Re-run the isolated replay server (`8777`-class port, cleared provider env, separate
   state dir) to confirm `POST /assistant/conversations/{id}/prompt` and `GET .../messages`
   return `200` on the repaired source.
2. Read-only live-provider verification of the five universes and the provider panels needs
   a separate authorized route (OpenD running, provider credentials present). Not requested
   here.
3. `validate-ui` / `validate-docs` CI jobs never ran for this head: the canonical workflow's
   changed-path selection fails with `could not read Username for 'https://github.com'`
   (`persist-credentials: false` plus `git fetch origin "$BASE_SHA"`). That file is at the
   monorepo root, outside this worktree, and needs separate authorization to change.
