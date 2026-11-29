# Bring your own data

This public repository does not redistribute third-party market data. Recorded bars, quotes and captures from
Interactive Brokers, Yahoo Finance, moomoo, Finviz and Kraken were removed from the repository and its whole history,
because redistribution rights are not established. What stays: the manifests and provenance records of every removed
file, the adapters, the acquisition scripts, the methodology, the findings, and all synthetic and public-record data.

Everything runs without the removed files:

- The replay store, the UI, the demo and the IST 495 examples use a **synthetic stand-in** for the BIYA 1-minute bars
  (see below).
- Tests that compare against values computed from a removed file **skip** with the reason
  `bring-your-own-data: <file> is not redistributed` when that file is absent. Their assertions are unchanged: put a
  licensed copy of the file at its original path and they run in full.
  - IMP tests use the helpers in `projects/integrated-market-platform/tests/support/byod.py`.
  - short-squeeze-core tests use the marker in `projects/short-squeeze-project/short-squeeze-core/tests/biya_byod.py`.
    It covers the phase 3a and 3b BIYA evaluations and anchor generators, which read `biya_news.jsonl` and the
    recorded intraday bars. Those generators rewrite the committed fixtures under `tests/fixtures` when they run, so
    they are skipped rather than allowed to replace recorded expectations with values from synthetic prices.

## What was removed

| Original path (pattern) | Content | Get it again |
|---|---|---|
| `projects/short-squeeze-project/short-squeeze-core/tests/fixtures/evaluation/*_boundary_evidence.jsonl` | IBKR historical bars behind the boundary evaluations | `scripts/generate_ibkr_cohort_phase_3a_fixtures.py`, own IBKR session |
| `.../tests/fixtures/validation/outcome_amendment/biya_market_bars_*.jsonl`, `biya_news.jsonl` | Yahoo chart bars and news for the BIYA outcome case | `scripts/generate_phase_2v_outcome_anchors.py` |
| `.../data/acquisition/biya/raw/{daily_market_bars,intraday_market_bars,corporate_actions,news}/`, `normalized/biya_*_market_dataset.json`, `normalized/biya_news_timing.json` | Yahoo bars and news for the BIYA case study | `scripts/acquisition/acquire_biya_history.py` |
| `.../data/acquisition/biya/normalized/biya_corporate_actions.json` and `.../tests/fixtures/validation/outcome_amendment/biya_corporate_actions.jsonl` | Copies of a recorded Yahoo split | `scripts/generate_phase_2v_outcome_anchors.py` with licensed inputs |
| `projects/*/evidence/market_data/{moomoo,ibkr,finviz}/` | provider capability and observation captures | `tools/ibkr/capture.py`, `tools/moomoo/`, own accounts |
| `projects/*/evidence/live-captures/p21-*.jsonl` | moomoo live-observational captures | `tools/moomoo/`, own OpenD |
| `projects/*/evidence/ui1/p31/*.png` | screenshots showing a live moomoo quote and order book | — |
| `projects/*/evidence/historical-research/imp-integrate-experiment-05-r[23]-*/corpus_pin/normalized/AAPL_normalized.json` | normalized AAPL moomoo quote corpus | re-capture with own OpenD |
| `projects/*/artifacts/ftep-v1-activation/provider-probe-moomoo-capability-2026-09-12.json` | moomoo capability probe | own OpenD |
| `projects/integrated-market-platform/tests/fixtures/crypto_market/kraken_book_btcusd_depth10.jsonl` | recorded Kraken order-book stream | Kraken public WebSocket API |

### Short-squeeze boundary evidence

`biya_earliest_evidence.jsonl` and `biya_latest_evidence.jsonl` each use one synthetic one-minute bar, one
synthetic reverse split and five synthetic news items in place of the removed Yahoo records. The
`synthetic-boundary-fixture` label is present on each replacement observation and in its provenance. The fixtures
keep the observation and readiness schemas, scenario clock, cross-references, FINRA-format records and market
snapshot. They exercise the research artifact loader and evaluator. The recorded boundary evaluations and their
historical pins describe the original analysis.

From `short-squeeze-core`, run `python scripts/make_biya_boundary_standins.py --check` to check the distributed
files. To reproduce the stand-ins from licensed originals, put the original files in a separate directory and run
`python scripts/make_biya_boundary_standins.py --source-dir <private-dir> --check`. For the original historical
analysis, use the acquisition and Phase 3A anchor generators with licensed inputs in a separate private copy.

The BIYA outcome demo keeps the historical analysis and omits its embedded vendor news and split entries.
The cohort intake fixtures use synthetic labels for the copied news entries. The Finviz intake projection retains
the selected cohort and acquisition manifest with provider-supplied screening values withheld.

The checksums of the distributed files are in [DATA-MANIFEST.sha256](DATA-MANIFEST.sha256). Pins of the
removed files are kept where the code and evidence record them (for example `PINNED_SHA256` in
`projects/integrated-market-platform/src/market_platform_foundation/adapters/equity_intraday_jsonl.py`), so a copy you
supply is verified byte for byte.

## The synthetic replay stand-in

`projects/short-squeeze-project/short-squeeze-core/tests/fixtures/validation/outcome_amendment/biya_market_bars_intraday.jsonl`
is generated by `projects/integrated-market-platform/tools/controlled_replay/make_biya_replay_standin.py`:

- **Same as the recorded file:** record schema, symbol and session calendar.
- **Synthetic:** prices and volumes come from a seeded random walk.
- **Labelled:** every record carries provider `synthetic-replay`, `fixture_origin` `SYNTHETIC_GENERATED` and
  `observation_kind` `SYNTHETIC`.
- **Pinned:** the adapter accepts this file by its own pin, `SYNTHETIC_SHA256`.
- **Verify it:** `python tools/controlled_replay/make_biya_replay_standin.py --check`, run from `projects/integrated-market-platform`.

Values shown by the replay UI, the demo or examples built on it are synthetic, not market observations.

## Using your own copies

1. Obtain the data under your own licence, for example with the acquisition script in the table above.
2. Place each file at its original path (relative to the repository root).
3. For the BIYA intraday bars, your copy replaces the stand-in. The adapter accepts it only if its SHA-256 equals
   `PINNED_SHA256`, the pin of the recorded file the research used.
4. Run the tests. The skips go away for every file you supplied.
