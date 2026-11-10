# Lane A v1.4 — Unified Screener Implementation

**Status:** implementation candidate; not deployed. H-1a was active and was not bypassed.
**Date:** 2026-11-10
**Worktree:** `D:\IMP\rel-radar-8357`
**Branch:** `integration/radar-on-installed-8357`
**Design input:** IMP Lane A Final Verified Design & Asset Kit v1.4 (six concept references, `DESIGN.md`, tokens, assets and acceptance specifications).
**Evidence environment:** loopback-only mock transport on `127.0.0.1:8799` plus Vite on `127.0.0.1:5188`. This is not an IMP backend, not market data, and not a trading service. Production port `8766` was never called or modified.
**Isolated backend validation (2026-11-10):** the candidate was also exercised against a separate read-only installed backend on `127.0.0.1:8777` with isolated state and UI on `127.0.0.1:5189`. Session, portfolio, research and browser routing passed; the grounded assistant path failed closed with `UI_SECRET_LEAK_BLOCKED`. Exact results, root cause and screenshots: `docs/engineering/LANE_A_ISOLATED_BACKEND_VALIDATION.md`.

## 1. Implemented architecture

- One permanent Main Screener under `OperatorLoginGate`; Portfolio and Research are docked capabilities, not replacement applications.
- Header primary navigation is exactly **Screener**, **Portfolio**, **Research**. No permanent sidebar and no primary Command/Radar/Workspace/Lab/Control destinations.
- Portfolio and Research open/focus the single capability dock; the Screener and its query/selection state stay mounted.
- Research and Lab are one capability with eight links across `/research/*` and `/lab/*`.
- Settings and Diagnostics open as focus-trapped header utility drawers; `/control` is a thin adapter to provider diagnostics.
- Legacy `/radar`, `/workspace/*`, `/portfolio/evaluation`, `/assistant/history` and Live Canary are routed into the same shell or a detached window.
- 14 specialist panel IDs and `/screener/config` version 1 remain intact. Capability layout, dock width, mode, and detached-window records are browser-local presentation state only.
- Detached windows use `window.open` with a validated query specification, share design tokens/presentation mode and instrument-follow messages, and carry no execution authority. Popup blocking leaves the dock in place.
- Main window stores detached identities and offers an explicit restoration action when browser policy prevents automatic reopening. Closing the main UI requests dependent window closure; backend Paper services are untouched.

## 2. Replay-safe Screener

`ScreenerEntry` checks the authoritative `/context` before mounting the current-market grid. The gate priority is:

1. context error → error shell with retry;
2. current data mode/authority not confirmed → replay shell;
3. first successful current-session verification not yet latched → checking shell;
4. current session verified → live Screener grid.

The successful check is latched across the five-second context poll; replay or error clears it immediately. Checking/replay/error render `ScreenerReplaySurface`, which keeps the title, universe selector, search field and honest scope/timestamp facts but issues no `/screener` request and shows `no-data.svg`. It never substitutes current quotes for historical data.

**Limitation:** the installed backend exposes no historical screener-row projection. The replay surface therefore states that rows are unavailable; it does not fabricate them. A full historical Screener requires a new, separately authorized backend contract.

## 3. Design-system and asset mapping

| Resource | Disposition |
|---|---|
| v1.4 graphite/navy palette, blue borders, restrained amber accent, semantic green/red | Reconciled into `ui/src/styles/tokens.css`; one dark theme only. |
| Atmosphere/frosted shell language | Implemented in CSS (`platform-shell.css`); supplied background specimens were not bundled as runtime images. Data tables and numeric panels remain opaque. |
| `assets/imp/no-data.svg` | Integrated in the replay-safe Screener empty state. |
| `assets/imp/empty-portfolio.svg` | Reviewed but not bundled; no current portfolio surface consumes it. |
| Supplied logo variants | **Not** adopted; existing authoritative `ImpBullMark` branding retained. |
| Raster market screenshots, chart mockups, generated concept charts | **Not** bundled into runtime; they are reference/specimen content only. |
| Loading skeletons, dock guides, storyboards, token JSON/TS generators, HTML specimens | Reference/development resources only; not runtime assets. |
| Supplied reference images 01–06 | Copied to `docs/engineering/evidence/lane-a-v14/references/` for traceable visual comparison. They are not application data. |

All question, trend, order-button and performance numbers in the six references are illustrative. The application does not reproduce them as real records.

## 4. Evidence captured

Files under `docs/engineering/evidence/lane-a-v14/`:

| Capture | What it shows | Classification |
|---|---|---|
| `01-main-screener.png` | Permanent Screener, compact header, three primary destinations, no sidebar, live mock rows | PASS (mock transport) |
| `02-portfolio-docked-PAPER-mock.png` | Screener still mounted beside Paper Portfolio from the loopback portfolio contract; backend/UI mode mismatch shown honestly | PASS (dock behaviour), data is mock |
| `04-research-lab-docked.png` | Screener still mounted beside Research, with Research/Lab navigation and projection-only unavailable evidence | PASS (integration); data unavailable |
| `05-settings-drawer.png` | Settings as a header drawer with Screener behind it | PASS |
| `06-diagnostics-drawer.png` | Diagnostics as a header drawer with source-backed mock status | PASS (mock status) |
| `07-detached-research.png` | Dedicated detached Research shell: no primary nav, Reattach/Close controls, merged Research/Lab links, honest mock evidence | PASS (detached URL); button-driven popup is PARTIAL |
| `08-isolated-screener.png` | Real isolated backend: replay boundary, BIYA scope, no historical rows, live trading off | PASS |
| `09-isolated-portfolio.png` | Real isolated backend: docked Demo Portfolio beside Screener, zero positions, no execution | PASS (replay fixture) |
| `10-isolated-research.png` | Real isolated backend: docked Research beside Screener, real walk-forward/simulation projection | PASS (replay fixture) |
| `references/01…06` | Supplied visual targets | reference only |

The dedicated `impWindow` URL was loaded in Chromium and verified by DOM and screenshot: `.imp-detached-shell` present, primary navigation absent, title “Research”, Research/Lab navigation present. A controlled click on the live Research launcher did not open a tracked panel at the oversized test viewport, so button-driven detachment and reattachment are **not** claimed as browser-passed; they remain covered by `App.test.tsx` and `windowBridge.test.ts`, with browser popup policy documented as the limitation. A replay screenshot was not captured; replay behaviour is covered by the focused unit suite and the explicit historical-contract limitation above.

## 5. Acceptance matrix

| # | Requirement | Result |
|---|---|---|
| 1 | Opens on permanent Screener after admission | PASS (mock browser + App tests) |
| 2 | No legacy permanent sidebar | PASS (browser) |
| 3 | Only Screener/Portfolio/Research primary nav | PASS (browser) |
| 4 | Portfolio beside Screener without replacement | PASS (browser; 28 rows stayed mounted) |
| 5 | Research beside Screener without replacement | PASS (browser; 28 rows stayed mounted) |
| 6 | Research contains Lab | PASS (browser navigation; App tests) |
| 7 | Settings from header | PASS (browser) |
| 8 | Diagnostics from header | PASS (browser) |
| 9 | Five universes behave | PASS in existing universe suites; browser spot-check still open |
| 10 | Filters, sorting, columns, saved screens | PASS in Screener suites; not separately driven in browser |
| 11 | Specialist panels operate | PASS in specialist suites; panel errors contained by tests |
| 12 | Chart dock/float/maximize/restore | PARTIAL — existing Dockview/floating tests pass; not all driveable against loopback data |
| 13 | Independent detach | PARTIAL — detached shell PASS from dedicated URL; live button-driven popup not confirmed in this browser session |
| 14 | Detached reattach | PARTIAL — implementation/bridge tests; not observed in a visible browser |
| 15 | Multi-monitor positioning | PARTIAL — `screen.availWidth/availHeight` placement implementation; physical multi-monitor display not available |
| 16 | Layout restoration | PARTIAL — persistence/corrupt-state tests pass; real restart not observed |
| 17 | Instrument follow and pin | PASS in focused shell/instrument tests |
| 18 | Paper cockpit gated | PASS in existing Paper/authority suites; no live action taken |
| 19 | Portfolio uses actual backend state | **PASS** in isolated replay — fixture account, zero positions, no execution; live/Paper mutation not tested |
| 20 | Research evidence genuine or unavailable | **PASS** in isolated replay — real walk-forward and simulation data; unavailable squeeze bridge labeled |
| 21 | Demo/replay keeps Screener and supported history | **PASS** for mounted safe shell and fail-closed refusal; historical screener rows remain an unsupported contract |
| 22 | Paper/Live boundaries preserved | PASS in authority suites |
| 23 | Mode changes preserve layout | PASS (browser: dock and Screener remained mounted through mode change) |
| 24 | AI displays existing results without inference | **FAIL** — isolated grounded prompt and message reads return `500 UI_SECRET_LEAK_BLOCKED`; no answer is displayed |
| 25 | Freshness/source accurate | PASS for replay labels; live providers not probed |
| 26 | Deep links resolve into integrated panels | PASS in App tests |
| 27 | Panel errors do not destroy Screener | PASS in panel tests |
| 28 | Corrupt layouts recover | PASS in shell capability tests |
| 29 | Shortcuts and focus | PASS in shortcut/focus tests |
| 30 | Visual consistency | PARTIAL — screenshots reviewed against references; full contrast audit not run |
| 31 | Performance with panels | PARTIAL — build budget verified; multi-panel browser stress not measured |

## 6. Verification

Executed in `ui/`:

```text
npm test
npm run typecheck
npm run build
```

Final results for the reviewed candidate:

```text
UI suite:  202 files passed, 1,558 tests passed, 0 failed (103.51 s)
Typecheck: exit 0
Build:     exit 0
Budget:    123.73 KiB initial JavaScript gzip / 130 KiB
```

Test warnings printed by unrelated legacy suites are warnings, not failures. No failure is hidden.

## 7. Release and production safety

- Production API `127.0.0.1:8766`, OpenD `127.0.0.1:11111`, the installed Paper controller, ledger, risk policy and account state were not contacted or modified.
- No production deployment, installation, order placement, controller rearm, credential change or policy change was performed.
- H-1a remains active; this is a reviewed development candidate only.
- The loopback mock is test-only and deliberately labeled `MOCK_TRANSPORT`/`DEGRADED`. Its quotes, portfolio numbers and research responses are controlled fixtures, not evidence of production data.
- The isolated replay run did not establish live-provider, executable Paper, or release readiness. The grounded assistant currently fails before response delivery because the installed backend's leak audit misclassifies numeric `tokens_prompt`/`tokens_completion` counters; see `LANE_A_ISOLATED_BACKEND_VALIDATION.md`.
