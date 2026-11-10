# Lane A v1.4 — isolated backend validation

**Date:** 2026-11-10
**Candidate base:** `8242b073baeee79643030e0f8ced6da65b32471a` on `integration/radar-on-installed-8357`; the Screener-history and detached-window follow-ups were committed and pushed on 2026-11-10.
**Candidate UI:** `D:\IMP\rel-radar-8357\projects\integrated-market-platform\ui`
**Backend:** read-only installed source under `D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform`
**Environment:** isolated development/replay only. Production, release, and H-1a stay untouched.

This validation used a separate API process and state directory, not the loopback mock. The mock evidence in `LANE_A_V14_IMPLEMENTATION.md` remains mock evidence; this document records what the installed backend actually returned.

## Isolation controls

- Launcher: `D:\IMP\lane-a-isolated-runtime-8357\isolated_serve.py`.
- API: `http://127.0.0.1:8777`; UI: `http://127.0.0.1:5189`. These are not production ports.
- The launcher refuses production ports, clears provider variables, uses `D:\IMP\lane-a-isolated-runtime-8357\state`, and disables live/Paper execution gates.
- `providers.env` and `finviz-secrets` are empty. `IMP_ASSISTANT_PROVIDER=grounded`; the assistant reports `llm_configured=false` and makes no external model call.
- Assistant audit writes are redirected to `D:\IMP\lane-a-isolated-runtime-8357\assistant-audit`, not the installed source's `evidence/ui1/assistant-audit`.
- Production listeners `:8766` and `:8767` were not restarted or contacted. The two production assistant-audit file mtimes were unchanged across the prompt test.
- H-1a remains active. Nothing was deployed, released, traded, or promoted.

## Real contract results

All requests below were sent to `127.0.0.1:8777` with `Origin: http://127.0.0.1:5189`.

| Contract | Request | Result | Observed |
|---|---|---|---|
| Session | `GET /context` | **200 PASS** | `data_mode=FIXTURE_REPLAY`, as of `2026-07-21T21:01:09Z`, `mode=REPLAY`, `execution_authority=BLOCKED`, `execution_mode=NONE`, replay scope `BIYA`. |
| Auth status | `GET /auth/status` | **200 PASS** | `LOOPBACK_TRUST`; `session_required=false`. This is local development trust, not production authentication. |
| Auth session | `GET /auth/session` | **200 PASS** | Authenticated loopback principal `loopback-trust`, role `ADMIN`, `token=null`. |
| Screener refusal | `GET /screener` | **403 PASS (fail-closed)** | `MODE_BLOCKED`; controlled replay refuses current-market screener work. No provider request and no fabricated rows. |
| Portfolio (Demo) | `GET /paper/portfolio?view_mode=DEMO` | **200 PASS** | `PAPER_OBSERVABILITY`; isolated fixture account; `$1,000,000` cash, zero positions; `data_health=PASS`, `execution_authority=BLOCKED`, `execution_mode=NONE`. |
| Portfolio (Paper view) | `GET /paper/portfolio?view_mode=PAPER` | **200 PASS** | Same isolated fixture identity in replay; observation-only, no execution authority. |
| Research analytics | `GET /research/analytics` | **200 PASS** | Five evidence findings: four available, one unavailable (squeeze donor bridge not running). Missing data is labeled, not filled in. |
| Research models | `GET /research/models` | **200 PASS** | `naive_last_value.v1`; 2,763 signals, observations, and walk-forward folds; zero abstentions. |
| Research simulation | `GET /research/simulation` | **200 PASS** | `SIMULATION`; 500 ledger entries, 500 fills, reconciliation `PASS`; ledger cash `$997,606.85`; deterministic, not prospective FTEP. |
| Provider health | `GET /provider/health` | **200 PASS (N/A)** | `NOT_APPLICABLE` in replay; providers are not probed and no market request is made. |
| Foreign origin | `GET /context` with `Origin: http://localhost:5189` | **403 PASS (fail-closed)** | `ORIGIN_NOT_ALLOWED`; only the exact `127.0.0.1:5189` development origin is allowed. |
| Assistant status | `GET /assistant/status` | **200 PASS** | `grounded.evidence` / `deterministic.v1`; `llm_configured=false`; citations required; `READ_ONLY_NO_EXECUTION`. |
| Assistant conversation | `POST /assistant/conversations` | **200 PASS** | Conversation created; no answer was accepted. |
| Assistant prompt | `POST /assistant/conversations/{id}/prompt` | **500 FAIL** | `UI_SECRET_LEAK_BLOCKED` for the BIYA/replay prompt and for two simpler grounded prompts. No assistant answer was returned. |
| Assistant messages | `GET /assistant/conversations/{id}/messages` | **500 FAIL** | The same response audit blocks the stored message read. |

## Historical Screener projection follow-up (2026-11-10)

The table above is the installed-backend baseline. The new replay-only projection was validated against the candidate source (committed 2026-11-10) and the installed BIYA fixture. A one-shot isolated harness loaded collection `D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects` at cursor `2837/2838`, as of `2026-07-21T21:01:09Z`, and started no persistent process.

| Contract | Request | Result | Observed |
|---|---|---|---|
| Historical Screener | `GET /screener/history?universe=US_EQUITIES` | **200 PASS** | `screener-history/1.0.0`; `HISTORICAL_REPLAY`; one BIYA row; `last=3.01`; prior-session change `-8.787878787878789%`; cumulative volume `1753933`; session `2026-07-21`; source `ADMITTED-SHORTSQ-BIYA-BARS-001` / `yahoo-chart`; `execution_authority=BLOCKED`; `not_current_market=true`. |
| Historical empty universe | `GET /screener/history?universe=FUTURES` | **200 PASS** | `row_count=0`; `REPLAY_UNIVERSE_NOT_ADMITTED`. |
| Historical empty search | `GET /screener/history?universe=US_EQUITIES&search=AAPL` | **200 PASS** | `row_count=0`; `NO_MATCHING_REPLAY_INSTRUMENT`. |
| Current Screener regression | `GET /screener?refresh=1` | **403 PASS (fail-closed)** | `MODE_BLOCKED`. |
| Current preview regression | `GET /screener/preview?instrument=BIYA` | **403 PASS (fail-closed)** | `MODE_BLOCKED`. |
| Discovery regression | `GET /discover/run` | **403 PASS (fail-closed)** | `MODE_BLOCKED`. |
| Foreign origin | `GET /screener/history?universe=US_EQUITIES` with `Origin: http://evil.example` | **403 PASS (fail-closed)** | `ORIGIN_NOT_ALLOWED`. |
| Non-read method | `POST /screener/history` | **403 PASS (fail-closed)** | `CAPABILITY_DENIED`. |

Evidence: `D:\IMP\lane-a-isolated-runtime-8357\screener-history-validation.json`. No new browser screenshot was taken for this follow-up. The replay rendering is covered by the 12 focused `ScreenerEntry` tests; the screenshot above remains the pre-projection browser baseline.

## AI failure detail

The assistant produced a grounded answer and stored it in the isolated audit, but the UI API's secret-leak audit rejected the response before sending it. The audit failure is structural, not a real credential:

```text
provenance.tokens_completion:SECRET_SHAPED_KEY_WITH_NON_STRING_VALUE
provenance.tokens_prompt:SECRET_SHAPED_KEY_WITH_NON_STRING_VALUE
```

The grounded provenance uses numeric counters named `tokens_prompt` and `tokens_completion`. `assert_no_secrets_in_payload` treats key names containing `token` as credential-shaped and allows numeric values only for an explicit counter allowlist. Those two names are not in the allowlist in the installed source, so every grounded assistant response is blocked. A control payload with provider/model only is allowed; the same payload is still blocked when the two counters are present. The actual stored answer includes the expected replay citations and `READ_ONLY` limitation, so this is a backend serialization/audit defect, not evidence of a leaked secret or an external model call.

This was not patched: the installed source is read-only for this validation, and the candidate backend fix needs its own review and regression test. The likely fix is to allowlist these exact whole-number counters (or emit already-allowed names) and test the complete prompt/message path.

## Browser verification

The candidate UI ran on `127.0.0.1:5189` against the isolated API on `8777`.

- **Screener:** permanent primary view; exactly Screener, Portfolio, Research; Demo selected; replay controls at event `2838/2838`; `FIXTURE_REPLAY`, BIYA scope; honest no-historical-row state; "No trading authority"; "Live trading remains off". No current quotes were substituted. This is the pre-projection browser baseline; the historical-row rendering was not re-run in a browser after the new contract.
- **Portfolio:** opened as a docked complementary panel while Screener stayed mounted; `Demo Portfolio`, zero positions, zero working orders, no execution, `PAPER_OBSERVABILITY`. The route and panel are real, not the mock transport.
- **Research:** opened as a docked panel while Screener stayed mounted; real 2,763-fold walk-forward and 500-entry simulation projection, with the unavailable squeeze bridge explicitly labeled. Research-only; no execution authority.
- Four transient `502` responses occurred only while the isolated API was deliberately restarted; after restart the final `/context`, `/paper/portfolio`, `/research/models`, `/research/simulation`, and `/research/analytics` requests returned `200`. No final console error remained.

Screenshots:

- `docs/engineering/evidence/lane-a-v14/08-isolated-screener.png`
- `docs/engineering/evidence/lane-a-v14/09-isolated-portfolio.png`
- `docs/engineering/evidence/lane-a-v14/10-isolated-research.png`

## Verdict

| Area | Verdict |
|---|---|
| Session/auth/origin isolation | **PASS** for isolated loopback replay |
| Screener replay safety | **PASS** — current routes fail closed; `/screener/history` returned the admitted dated BIYA projection with explicit empties. Historical-row browser rendering not re-run. |
| Portfolio contract | **PASS** for isolated replay fixture; live/Paper mutation not tested |
| Research contract | **PASS** for isolated replay fixture; live/provider data not tested |
| Assistant contract | **FAIL** — valid grounded responses are blocked by backend leak audit |
| Lane A UI/shell integration | **PASS** for the three real routes and docked panels; screenshots above |
| Production/live readiness | **NOT ESTABLISHED** — H-1a active, no deployment |

The Lane A candidate is suitable for continued non-production replay review. It is not ready for release or production contact while the grounded assistant endpoint returns `500`, and no live-provider or executable Paper result has been claimed here.
