# Frontend Guide

**Status:** Authoritative UI patterns for IMP. **Lane A v1.4 is the current shell.** The historical sidebar-era descriptions below are retained for feature internals only; where they conflict with this note, this note wins.

## Lane A v1.4 shell (current)

After authentication there is one viewport-filling shell. Paper mode presents **Command → Screener → Workspace → Activity → Portfolio → Research**; observational modes omit the Paper-only Command and Activity destinations. Command (`/command`) is the financial and autonomous overview, Screener (`/screener`) is stock discovery, Workspace is the instrument decision/analysis surface, Activity jumps to the record-linked autonomous lifecycle, and Portfolio/Research retain the existing dock and detached-window behavior. Settings and Diagnostics remain header utility drawers. A fresh Paper root opens Command; Screener and Command stay mounted while their visible surface changes, so discovery and dashboard state are not discarded.

`ScreenerEntry` verifies authoritative `/context` before mounting current-market rows. Checking, controlled replay, and context failure keep a replay-safe Screener shell (universe/search retained; current-market `/screener` is not read); a successful current-session check is latched across the 5-second poll so the grid is not remounted. In replay, `ScreenerReplaySurface` reads only the separate `GET /screener/history` projection and renders the admitted recorded bars visible at the replay cursor, with session date, as-of time, source lineage, prior-session change, and cumulative session volume. Empty, loading, and error states are explicit. No current quote is substituted for replay history.

Replay search reads `q` and `universe` from the URL. A recorded row is reachable by Tab. Click or press Space to select it, then choose **Open Workspace**, or press Enter on the row to open it directly. Command search ranks destination prefixes first and offers ticker actions for exact backend instrument matches. Workspace resolves the route against session scope, the instrument catalog, or timestamped evidence for the same symbol before showing instrument details. On the current grid, the quote window takes the selected instrument and viewport rows, deduplicates them, and caps the request at 32 instruments.

Opening Workspace does not persist a layout. The surface has no layout editor. Any future layout save must follow an explicit change by an operator with Paper authority, use a backend-resolved instrument, and go through the typed API client. Opening the Assistant does not create a conversation. The first sent message creates it, and history lists populated conversations with Eastern timestamps and an action to reopen them. The conversation API has no delete operation.

The dock and visible primary surface scroll independently inside the viewport. Workspace and Portfolio open maximized over the mounted Screener; **Restore** returns to the side-by-side dock, and Detach still opens a separate window. Research and Lab data tables page in groups of 50. Until an operator resizes it, the dock width follows the viewport (38 vw, clamped to 560–820 px); a saved width is kept as chosen, and between 1025 and 1180 CSS pixels the dock reserves 640 px for the Screener and may narrow to 340 px. At widths up to 1024 CSS pixels the dock opens as a full-width sheet with a backdrop, a focus trap, and **Back to Command/Screener**. On wider screens maximize resets when the active capability changes and Escape restores the dock. The compact session ribbon keeps raw authority facts and replay controls behind **Details**. No text renders below 11 px and every interactive target is at least 24x24 px. Capability chips show a readable capability name and keep the raw id in the element's title. The Evaluation surface uses the same key/value rows, sticky-header tables and control variants as the other operator pages instead of browser-native controls.

The 14 specialist panel IDs and `/screener/config` version 1 remain unchanged. Shell capability state is browser-local (`imp.platform.shell.capabilities.v2`) and detached-window records are safe presentation data (`imp.platform.shell.windows.v2`); neither carries execution authority. Detached panels use browser `window.open`. A blocked popup leaves the dock intact, keeps the exact pending spec, and exposes `Retry detach`. A popup that closes removes its own saved record synchronously in shared storage; the main shell instead marks `imp.platform.shell.closing.v1` before closing dependents on unload so restoration records survive, and clears the marker on the next mount. The restore prompt counts only saved windows this shell is not already showing, so a partial restore offers exactly the blocked remainder. Reattach returns the panel path to the main window, removes the record once, and suppresses the popup's later `pagehide` close notice.

The detached frame reads the shared `/context` query and presents the backend data mode, source, as-of timestamp, mismatch, and replay status. The parent shell shows which panels are open in other windows and offers **Focus** and **Reattach**. Research navigation returns to the last Research or Lab section. Settings and Diagnostics mark live providers as unprobed in replay, and Paper controls reflect the backend's simulation authority.

The current/controlled Workspace leads with `WorkspaceMarketAnalysis`: production candlestick/volume, CVD, classified tape and Level 2 contracts share one instrument header and explicit source/freshness labels. Controlled projections never claim to be live observations; recorded replay, missing coverage, stale depth and unknown aggressor side remain distinct. Empty investigations collapse to a short disclosure, and advanced workspace lanes sit under **More research** without removing their routes. Paper Command's autonomous timeline is built only from stored Action Decisions, intents, trades and ledger projections; controller liveness alone never creates an activity row. Portfolio equity charts use only persisted non-null equity snapshots, with record order explicitly distinguished from elapsed time.

## Stack

React 18, TypeScript, Vite, React Router 6, TanStack Query 5, Zod, Lightweight Charts.

## Platform shell (pre-Session 16, historical)

One `PlatformShell` mounts under `AuthProvider` and `OperatorLoginGate`. A required session that is missing or still loading sees only the login gate. After admission, `/` and `/screener` are the same shell: the Main Screener stays mounted, and Command, Radar, Workspace, the ten lanes, Portfolio, evaluation, Research, Lab, Control, Settings, Diagnostics, Assistant, and Live Canary open as panels in that shell. `docs/ui-redesign-v2/` is not the Lane A target. Its Command-first information architecture is not implemented here.

Demo, Paper, and Live are UI operating modes. The mode control does not write backend `data_mode`, `execution_mode`, or `execution_authority`. Those remain session facts. `evaluateModeContext` still decides which content and actions the pair permits. Replay keeps the shell and does not mount current-market screener quote or panel-demand effects. Paper submit stays in the workspace cockpit behind `canUsePaperActions` and the existing preview. Live Canary is shown only for a Live UI mode.

`startPath` rewrites a fresh `/` to `/screener` and keeps the original search and hash. Legacy URLs keep `desk`, `q`, `work`, `attention`, `opportunity`, `claim`, and `panel` on first load and refresh. `/signals` redirects to `/screener`. Unrecognized destinations open the Main Screener with a dismissible notice.

One capture-phase listener owns the keyboard, using `isTypingTarget`. `/` focuses Screener search. Ctrl/Cmd+K focuses command search. `A`, `?`, and Escape do nothing while a field is focused.

Specialist docking stays the 14 `PANEL_IDS` on `ScreenerDock` and `/screener/config` version 1. A real Dockview 8 `toJSON()` sample with a floated panel passes the server rules, so `floatingGroups` are posted. `popoutGroups` are always dropped. Maximize is in-window. Capability panels, geometry, and instrument pins live in browser-local shell layout version 1 (`imp.platform.shell.layout.v1`). They are not written into screener config. A corrupt local layout still opens the Screener. Unpinned panels follow the screener selection. Pinned panels keep their instrument. Universe changes still do not lend the previous instrument to specialist panel demand.

## Primary nav (shipped)

`NavShell` labels after UIR-01. Keep labels and `App.tsx` routes in lockstep; do not invent paths. The links open panels in the shell; they do not start a second application. Chrome is sidebar-only (`.nav-shell-sidebar`); there is no horizontal `layout` prop or top-bar `.nav-shell` rule. Live Canary is in the operator group only while the UI mode is Live.

| Label | Route | Meaning |
|-------|-------|---------|
| Command (historical) | `/` | Lane A opens the Main Screener at `/` and `/signals` |
| Radar | `/radar` | Ranked opportunity queue (Opportunities only). `/discover` → `/radar`; `/explore` and legacy `/radar/screeners?q=` → `/screener` |
| Workspace | `/workspace` | Decision desk (Paper submit boundary) |
| Portfolio | `/portfolio` | Simulated/observed holdings, P&L, risk context, order history (not the submit surface) |
| Research | `/research` | Interpretation-first evidence workspace: Overview, Evidence, Validation, Simulation sections (routable) |
| Lab | `/lab` | Experimental workbench: Overview, Validation, Simulation, Chart Lab. Inspectable/read-only on current contracts; `/research/vela-chart-lab` redirects to `/lab/chart-lab` |
| Control | `/control` | Operator control center (was labeled "Risk") |

Use **Main Screener** (`/screener`) for symbol discovery across the five asset universes and AI screener panels. The obsolete Radar Screeners tab and `DiscoverObservability` donor/discovery UI were removed; backend `/discover/*` and `/explore/*` API routes may still exist for workspace and research bridges.

Operator group: Live Canary `/live-canary`, Settings `/settings`, Diagnostics `/diagnostics/provider`. Paper mode hints: Workspace — Decision desk; Portfolio — Paper positions; Research — Evidence & validation. Operator URLs: [DEVELOPER_RUNBOOK.md](DEVELOPER_RUNBOOK.md).

## Historical fixture treatment

BIYA is a frozen historical short squeeze screener case. It may appear in Demo replay when that dataset is in context, labeled as historical evidence. It is not IMP's default instrument, a general market feed, or a standalone product feature. Workspace entry comes from an operator-selected instrument, an opportunity, an existing investigation, or search; do not add a BIYA shortcut or fallback to a general route.

## Mode route pattern

```
Mode*Route.tsx
  switch (session.mode)
    DEMO  → Demo*Page
    PAPER → Paper*Page
    LIVE  → Live*Page
```

Each page composes shared `*Observability` + mode-specific controls/copy/CSS (`demo-*`, `paper-*`, `live-*` styles).

## Pure view models

Business logic for display belongs in pure modules (`build*Model.ts`, `*Presentation.ts`, `*Semantics.ts`) — not inline in large components.

## Lazy loading

Heavy routes use `React.lazy` + `LazyBoundary` in `App.tsx`. Do not statically import lane pages on the entry path.

## React Query keys

**Registry:** `ui/src/api/hooks.ts` → `queryKeys`

### Invariants

1. Same key ⇒ same `queryFn` and response shape
2. Include `symbol`, `dataMode`, IDs when response depends on them
3. Add new keys to `queryKeys` — avoid ad-hoc string arrays
4. Intentional shared cache (e.g. `canary-snapshot` across Live routes) must be documented

### Known shared keys

| Key | Shared across |
|-----|---------------|
| `["canary-snapshot"]` | Live portfolio, workspace strips, canary page |
| `["canary-reconciliation"]` | Live portfolio, canary page |

### Invalidation

Mode switch invalidates `context`, `attention`, `instrument` (see `App.tsx`).

## Route state

Paper draft handoffs use React Router `location.state` — short-lived, not a persistence layer.

## Versioned draft state

`paperOrderDraft.ts` — version field, `sourceContext`, provenance parsing. Preserve `initialDraft.sourceContext` through OrderTicket lifecycle.

## API errors

UI API failures use `{ error, reason_code, error_category }`. `error_category` is one of the twelve backend WS05 values in `ui_api/errors.py` (`CanonicalErrorCategory`). Frontend `ui/src/api/errors.ts` is a typed union of those values only — it does not map `reason_code` onto a category and does not invent categories. If the API omits `error_category` or returns an unknown value, parsing fails closed (generic request failure). Classified errors surface as `error_category: reason_code: error`. `fetchJson` dynamically imports the envelope parser so it stays off the initial JS budget; Paper mutation surfaces format classified errors from already-lazy pages.

## Paper cockpit

**Workspace** is the decision desk: `PaperWorkspacePage` → `PaperDecisionCockpit` + `WorkspaceObservability`. **Portfolio** (`/portfolio`) is the operator view of simulated/observed holdings, exposure, P&L, and order history — not the submit surface. See [PAPER_DECISION_LIFECYCLE.md](../architecture/PAPER_DECISION_LIFECYCLE.md) and [portfolio-contract-map.md](../ui-redesign-v2/portfolio-contract-map.md).

The Workspace ticket defaults to Market. Limit price is a positive decimal with at most two fractional digits and becomes integer minor units in both preview and submit. The version-1 Radar, lane, and attention handoff remains Market-only; side, quantity, type, and price are editable terms. Changing any term or instrument invalidates the server preview. Portfolio position actions pass editable Add/Reduce/Close Market drafts into Workspace only under Paper authority; Close appears only within the backend per-order share limit. A projected `REJECTED` order blocks submit even if the risk check passed. The submit acknowledgement reports the server's actual order state, including rejection.

## Screener trade lifecycle (OCT1-10)

Operator path, all inside the running product:

```
Screener → AI Screener panel → lifecycle card → View lifecycle (evidence, decision, history)
        → Prepare Paper Preview / Prepare Paper Exit → Paper Workspace (preview, confirm, Submit)
        → back to the Screener: managed position → exit → realized P&L
```

- One server projection feeds the view: `tradeLifecycles(runId)` for the list and
  `tradeLifecycle(id, runId)` when a card is expanded (`api/screenerLifecycle.ts`).
  Do not join candidate, decision, position, stop or P&L in React, and do not
  compute a price, status or P&L in the browser.
- Query keys are `["screener-trade-lifecycles", runId]` and
  `["screener-trade-lifecycle", id, runId, …state]`. The run id is part of the
  identity so one run's lifecycles are never drawn under another's rank list.
- The Workspace is still the only Paper submit boundary. Lifecycle cards may
  call the existing governed handoff (`PaperHandoff`); they never submit.
- Every state is text. Colour, tooltips and icons may repeat a state but never
  carry it alone; signed P&L has an accessible name.
- Contract: [SCREENER_TRADE_LIFECYCLE.md](../architecture/SCREENER_TRADE_LIFECYCLE.md).

## CSS organization

Mode-specific styles: `ui/src/styles/{demo,paper,live}-*.css`. Shared tokens: `tokens.css`, `layout.css`. Operator design system: `ui/src/components/imp-ui/imp-ui.css` (primitives) + `ui/src/styles/radar.css` (Radar surface) + `ui/src/styles/research.css` (Research surface) + `ui/src/styles/lab.css` (Lab workbench, lazy-imported from Lab pages) + `ui/src/components/opportunity/opportunity.css` (shared opportunity card/queue). Semantic state tones (`--imp-state-{tone}-{fg,bg,border}`) live in `tokens.css`; all enum/state rendering goes through `ui/src/state/semanticState.ts` (`resolveSemanticState`) — translate, never invent; unknown values render neutral with the raw string preserved.

## Opportunity presentation (one language)

Radar, Command, and Paper surfaces share `ui/src/components/opportunity/`:
`opportunityPresentation.ts` (presentation state, evidence/freshness/next-action
derivation, eligibility predicates), `opportunityDetailModel.ts` (L1–L4 detail
sections), `opportunityOperatorBrief.ts` (Radar operator questions from attached
fields only), `OpportunityCard`/`OpportunityQueue`/`OpportunityFeedState` (compact
queue + feed states), used by Radar (dense table + detail) and the Command
overview queue. Page context changes layout, never semantic meaning. Below
1024px the Radar detail opens in an overlay sheet (`RadarDetailSheet`).

Radar detail L1 includes an operator brief that answers: what happened, why IMP
is showing it, freshness (including `freshness_evaluation` reason codes, feed
as-of, and honest UNKNOWN event-vs-receive lag when the same clock is reused),
supporting providers, conflicts, inference vs observation, unknowns, what would
invalidate it, available action, and why action may be refused. Missing live
receive clocks stay `NOT_APPLICABLE` / `LIVE_AS_OF_UNAVAILABLE`; withheld ranked
counts are parsed from the summary payload. Missing contract fields stay
`UNKNOWN` / `UNAVAILABLE`. The brief never invents live execution, calibration,
or Item 9 collection status.

The ranked Radar queue is provenance-first. Each row’s **Provenance scan**
answers the same investigation questions without opening detail: observed
instrument/lifecycle vs inferred headline, freshness honesty, supporting
providers (or `UNKNOWN`), conflicts, unknowns, invalidation, and why action may
be refused. `next_safe_action` is a research-gate token inside refusal, not a
trade CTA column. `LIVE_AS_OF_UNAVAILABLE` is withheld-clock honesty, not a
repair. Item 9 2/3 IDLE, NOT CALIBRATED, CALIBRATION FORBIDDEN, and Live OFF
remain policy facts elsewhere — Radar does not restyle them as engine BLOCKED.

## Attention signals (one language)

Attention items are signals, not opportunities. `ui/src/components/attentionPresentation.ts`
holds the shared signal language (tier urgency, why-now from reason labels);
`AttentionFeed` renders it on Command Overview, the Signals desk, and (as the
drafting variant `PaperCandidateQueue`) Paper. The signal→opportunity bridge is
`attentionOpportunityLinks(rows)` in `opportunityPresentation.ts`: the backend
ingests attention rows with `summary_id = attention_id`, so an exact key match
is the only supported link — linked signals deep-link to `/radar?selected=<id>`.
Command's KPI strip is decision-oriented (`overviewDecisionKpis`): feed trust,
actionable count, attention load, degradation — never portfolio/account metrics
(those live in the risk ribbon and page headers).

## Control (operator platform health)

`/control` (`ui/src/components/control/`) answers "can IMP operate correctly and
safely right now?" — operating state, execution authority, provider/data health,
opportunity-feed readiness, and legitimate corrective actions. It is not
Diagnostics (raw telemetry stays on `/diagnostics/provider`) and not Settings
(persistent configuration stays on `/settings`; credential forms live behind the
Advanced disclosure for parity). Rules:

- Every state renders through `resolveSemanticState` (`platform` domain covers
  lifecycle/readiness/check/update values); unknown or failed endpoints render
  honestly (neutral "Unavailable" + per-section retry), never as healthy.
- Provider `transport_state: UNAVAILABLE` is Control transport reachability
  (enabled but unreachable), not the shared `providerHealth` channel copy
  ("not in your current data subscription"). Entitlements stay on
  `ENTITLEMENT_MISSING`. Presentation: `presentProviderTransport`.
- Sections degrade independently — one failing endpoint never collapses the page.
- Sections carry stable anchors (`controlPresentation.CONTROL_SECTIONS`);
  Command/StatusBar degraded-state links deep-link to `/control#control-feed` /
  `/control#control-authority`, and the page scrolls to and marks the target.
- Lifecycle actions (restart / check_update / apply_update) manage the local
  workstation only; apply-update is confirm-gated inline. No trading authority
  is granted or implied anywhere on the page.
- Queries: `operatorReadiness` (60s), `operatorLifecycleStatus` (30s),
  `operatorConfig` (60s), plus shared `context` / `opportunitiesSummary` /
  `paperPortfolio` caches.

## Research (interpretation-first evidence)

`/research` (`ui/src/components/research-shared/`) is a claim-navigation
workspace: Overview leads with a graph from source → hypothesis → strategy →
experiment → evidence → contradiction → implementation → forward-test. Missing
contracts stay `NOT_EXPOSED` / Not on this surface. Never prediction, ranked
opportunity, or execution. Contract map:
[docs/ui-redesign-v2/research-contract-map.md](../ui-redesign-v2/research-contract-map.md).

Routable sections (one fetch family per section; Overview synthesizes all three):

| Route | Section | Endpoints |
|-------|---------|-----------|
| `/research` | Overview | analytics + models + simulation (claim graph scoped by `?claim=`) |
| `/research/evidence` | Evidence | `/research/analytics` (`?panel=` deep-link) |
| `/research/validation` | Validation | `/research/models` (`?conflict=1` filters ABSTAIN_CONFLICTING_EVIDENCE) |
| `/research/simulation` | Simulation | `/research/simulation` |
| `/research/vela-chart-lab` | (redirect) | → `/lab/chart-lab` |

Lab workbench (`/lab`, see [lab-contract-map.md](../ui-redesign-v2/lab-contract-map.md)):

| Route | Section | Endpoints |
|-------|---------|-----------|
| `/lab` | Overview | models + simulation (workflow status) + `GET /operator/diagnostics` (Item 9 / Live honesty only) |
| `/lab/validation` | Validation workbench | `/research/models` |
| `/lab/simulation` | Simulation workbench | `/research/simulation` + shared operator diagnostics (calibration honesty) |
| `/lab/chart-lab` | Chart Lab | none (local synthetic) |

Research keeps interpretation; Lab inspects process. Claim-to-implementation hops
are finding-scoped: walk-forward strategy outcomes land on `/lab/validation`,
risk-decision findings land on `/lab/simulation`, and squeeze/attention findings
stay honest gaps (no Lab process contract). Unscoped Overview implementation
points at `/lab`. **NO LAB MUTATIONS.** Item 9 / Live
honesty stays mounted when Overview dual-loads fail or Simulation snapshot errors;
diagnostics failures stay `UNAVAILABLE` (never a minted 2/3). Hypotheses,
domains, source catalogs, supporting/contradictory flags, and FTEP campaign
state have **no UI contract**. They appear as claim-graph nodes with honest gap
labels, not as fabricated objects. Overview `?claim=<panel_key>` scopes the
eight-node thread to one analytics finding (source/evidence deep-link to that
panel; off-path nodes stay visible and unlabeled as action). The only conflict
signal is `ABSTAIN_CONFLICTING_EVIDENCE` on walk-forward interpretations
(`?conflict=1`). Paper forward tests stay on Workspace; Research does not fetch
them. Research Evidence deep-links to `/research/evidence?panel=squeeze_outcomes`;
Radar no longer hosts a Screeners tab or that deep link. Opportunity L3 links to `/research/evidence` without fabricating per-opportunity
relations. Presentation: `researchPresentation.ts` + `research` domain in
`semanticState.ts`.

## Operator actions

Control actions use a presentation model, not a new execution API.

`OperatorActionDescriptor` (`ui/src/state/operatorAction.ts`) answers what the operator can do, whether it is available now, why, what confirmation will show, and how the last attempt turned out. It does not carry an endpoint, a shell command, or secret field values.

Availability is `AVAILABLE`, `BLOCKED`, `READ_ONLY`, or `UNAVAILABLE`. Those four tokens are the `action` domain of `resolveSemanticState`. Domain reason codes stay on the descriptor (`UPDATE_NOT_AVAILABLE`, `LIFECYCLE_STATUS_UNAVAILABLE`, and so on). Unknown availability stays neutral and keeps the raw token.

Shared controls live in `ui/src/components/operator-action/`:

- `OperatorActionButton`
- `ActionUnavailableReason`
- `ActionConfirmation`
- `ActionResult`

Control (`/control`) builds descriptors in `controlOperatorActions.ts` and still calls the existing domain clients: `POST /operator/lifecycle/actions`, `POST /operator/providers/{provider}/refresh`, and `POST /operator/config/provider`. Credential fields stay in the form. Restart and apply-update require inline confirmation. Check-update, provider refresh, and status reload do not.

Radar opportunity actions use the same presentation model. `radarOperatorActions.ts` adapts the current opportunity row. Review, watch, and dismiss stay mutations through the existing opportunity ack client. Open workspace is navigation (`consequence: "navigation"`), not a mutation, and it keeps the selected opportunity identity. Those four actions do not use a confirmation dialog. Consequence `operator_record` means a durable operator decision record, not an order. Ranking, Paper preview, risk checks, and Live authority stay where they were.

Result copy is transient. `SUCCESS` is used when the operation body reports `SUCCEEDED`. A queued acceptance is `RESULT_UNVERIFIED` until a later snapshot proves completion. `REQUEST_FAILED` is a rejected call. `REFRESH_FAILED_AFTER_MUTATION` means the call was accepted and the follow-up reload failed. This is not a durable action ledger.

Workspace Paper submit, Live authority, Lab execution, and Controlled Replay are outside this model.

## Testing patterns

- Pure helper: `*.test.ts` colocated or in same folder
- Component: `@testing-library/react`
- Integration: `App.test.tsx` navigates routes per mode

## Bundle budget

`npm run build` enforces the Lane A 130 KiB gzip initial budget. Do not raise it to absorb unrelated imports. See [PERFORMANCE.md](PERFORMANCE.md).

---

## Checklist: new mode-aware surface

1. Inspect existing `Mode*Route` pattern
2. Create Demo/Paper/Live pages (or extend existing family)
3. Extract shared observability if tables/metrics overlap
4. Wire route in `App.tsx` (lazy if heavy)
5. Update `NavShell` hints if primary nav
6. Apply `evaluateModeContext` / `canUsePaperActions` for Paper controls
7. Add `App.test.tsx` navigation per mode
8. Run vitest + build
9. Update docs if behavior is novel

Full SOP: [ADD_MODE_AWARE_SURFACE.md](sops/ADD_MODE_AWARE_SURFACE.md).

---

## Checklist: new workspace lane

0. Add the lane to `WORKSPACE_LANE_REGISTRY` in
   `workspace-module-shared/laneRegistry.ts` — the single canonical module-id
   source. Derived lists (`LANE_MODULE_IDS`, evidence maps) follow it.
1. Create `Mode*WorkspaceRoute` (lazy in App)
2. Add `*WorkspaceObservability` + `WorkspaceModuleModeShell`
3. Add `buildLaneModeContent` entries for Demo/Paper/Live copy
4. Register route path (`/workspace/:symbol/<lane>`)
5. Add `queryKeys.workspace*` + hook if new API
6. Paper: lane draft handoff via `createLanePaperOrderDraft`
7. App integration tests for all three modes
8. Backend projection if new API needed

Full SOP: [ADD_WORKSPACE_LANE.md](sops/ADD_WORKSPACE_LANE.md).
