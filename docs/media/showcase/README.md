# IMP product showcase

These screens show Integrated Market Platform running locally at source revision
[`fedad100`](https://github.com/AdamEddahmouni/Integrated-Market-Platform/tree/fedad100e487abdc96255d8bd00448a031a2deff).
The market views use controlled fixtures or bundled research evidence. Paper uses
a recorded internal simulation with a simulated inference component. All prices,
fills and balances in those demo views are illustrative.

## Product overview

[![Paper Command showing controller status, simulated account balances and an activity timeline](paper-command.png)](product-overview.mp4)

[Watch or download the 70-second overview](product-overview.mp4) ·
[Captions](product-overview.vtt) · [Transcript](#video-transcript)

The silent recording starts with Paper Command, moves through market discovery
and Level 2 depth, then follows a simulated fill back to its evidence and
execution trace. The walkthrough navigates the running application.

## Market discovery and instrument evidence

### Market Screener

[![US equities discovery grid with the NVDA row selected and its chart and evidence preview open](market-screener.png)](market-screener.png)

An eight-symbol fixture shows screening columns, a selected instrument and the
data coverage available to its preview. [Controlled market provenance](#controlled-market)

### Instrument Workspace

[![Maximized NVDA workspace with a candlestick chart, volume, CVD, order flow and Level 2 summaries](instrument-workspace.png)](instrument-workspace.png)

The NVDA workspace combines price and volume with signed flow and displayed
liquidity. [Controlled market provenance](#controlled-market)

### Level 2 order book

[![Expanded NVDA order book with six ask and six bid levels, relative resting size and the bid-ask spread](level-2-order-book.png)](level-2-order-book.png)

A market-by-price snapshot displays resting bid and ask size and the spread.
[Controlled market provenance](#controlled-market)

### Short-squeeze research

[![BIYA Short Squeeze workspace showing component availability and two historical cohort case summaries](squeeze-research.png)](squeeze-research.png)

The BIYA view shows evidence coverage and descriptive historical cohort outcomes.
The separate [frozen research screener capture](frozen-squeeze-screener.png)
shows the bundled research application that supplies the donor integration.
[Research provenance](#recorded-research)

### Split workspace

[![IMP in a narrower desktop viewport with the equity screener and NVDA workspace side by side](split-workspace.png)](split-workspace.png)

The same workstation keeps discovery and instrument evidence open side by side
at a narrower desktop width. [Controlled market provenance](#controlled-market)

## Decisions and simulated execution

### Paper Command

[![Paper Command showing simulated account balances, trader status and the first recorded action in the activity timeline](paper-command.png)](paper-command.png)

Financial figures are read from the internal simulator's ledger. The status
panel reports controller state and the simulation authority boundary.
[Paper provenance](#internal-paper-simulation)

### Autonomous activity

[![Autonomous activity timeline showing AAPL entries for enter, hold and exit with corresponding simulated intent and fill states](autonomous-activity.png)](autonomous-activity.png)

Recorded actions show evidence, intent, fill state and ledger changes when
present. [Paper provenance](#internal-paper-simulation)

### Decision evidence

[![AAPL decision detail showing the simulated entry fill, the inputs evaluated and the decision checks](decision-evidence.png)](decision-evidence.png)

The AAPL entry exposes the controlled inference, quote and price-change inputs,
decision rationale and recorded checks. [Paper provenance](#internal-paper-simulation)

### Execution trace

[![Execution trace dialog linking an AAPL simulated order to its risk review, order and fill stages](execution-trace.png)](execution-trace.png)

The linked trace follows the order intent through the risk check and execution
permission to the simulated fill. [Paper provenance](#internal-paper-simulation)

### Risk refusal

[![AMD activity card reporting that quote freshness could not be confirmed and no order intent was recorded](risk-refusal.png)](risk-refusal.png)

The AMD episode refused to proceed without timely quote evidence. The record
shows the reason and the absence of an order intent. [Paper provenance](#internal-paper-simulation)

## Accounting, evaluation and research

### Paper accounting

[![Paper Portfolio showing cash, equity, realized results and the table of six simulated fills](portfolio-accounting.png)](portfolio-accounting.png)

The simulator ledger provides account balances, positions, and trade and order
history. [Paper provenance](#internal-paper-simulation)

### Portfolio evaluation

[![Portfolio Evaluation showing the fixture cohort selector and an insufficient evidence state for prospective outcome evaluation](portfolio-evaluation.png)](portfolio-evaluation.png)

The evaluation view exposes the selected evidence cohort and its current
insufficiency for a forward-performance conclusion. [Paper provenance](#internal-paper-simulation)

### Research evidence

[![Research evidence page showing evidence classes, cutoff context and the strategy interpretation section](research-evidence.png)](research-evidence.png)

The Research view keeps interpretation attached to evidence classes and
source-time cutoffs. [Research provenance](#recorded-research)

### Research Workbench

[![Lab workbench showing available recorded experiments, missing status, and validation and calibration gates](research-workbench.png)](research-workbench.png)

The Lab describes the recorded experiment state and marks activities with
insufficient or unavailable evidence. [Research provenance](#recorded-research)

### System readiness

[![Provider matrix drawer showing context capabilities and control readiness for the local controlled projection](system-diagnostics.png)](system-diagnostics.png)

The provider matrix summarizes context capabilities and operator readiness for
the controlled session. [Controlled market provenance](#controlled-market)

## Capture provenance

Captured on November 30, 2026, using Chromium 156 on Debian 13. PNGs use
1600 × 1000 browser viewports, except the 1280 × 900 split-workspace capture.
Links open the full-resolution PNG. Captures omit browser chrome. The transcript
describes the same browser walkthrough shown in the MP4.

### Controlled market

The browser uses the repository’s [controlled demo services](../../../projects/integrated-market-platform/tools/demo_session12/README.md).
The Screener rows come from the [committed illustrative export](../../../projects/integrated-market-platform/tools/demo_session12/controlled_market.py).
The same file generates deterministic chart bars, ticks, and book snapshots.
The blue **Controlled fixture** banner marks these read-only projections. The
**Live** navigation chip selects the observational interface that renders them.

### Internal Paper simulation

The [multi-symbol scenario](../../../projects/integrated-market-platform/tools/demo_session12/run_autonomous_demo.py)
seeds the internal Paper account with recorded AAPL, NVDA and MSFT decisions and
an AMD quote-freshness refusal. The controller, checks, simulated fills and ledger
run through the repository’s software path. The scenario supplies controlled
clock, model output, feed and broker-environment inputs. Paper authorization in
the UI is scoped to internal simulation.

### Recorded research

IMP’s BIYA view shows the bundled
[historical cohort metadata](../../../projects/integrated-market-platform/src/market_platform_foundation/donor_bridge/historical_cohort.py).
Borrow, options and depth have visible coverage limits under the isolated IMP
backend. The outbound guard also blocks IMP from querying the separate donor
server in this capture. The [separately captured donor](frozen-squeeze-screener.png) runs in
`FROZEN_DEMO` with its
[sanitized bundled dataset](../../../projects/short-squeeze-project/short-squeeze-core/apps/research_screener/demo_data/frozen_research_v1.json).
The donor’s frozen projections and IMP’s historical summaries support
descriptive research. [Research methodology](../../public/RESEARCH.md)

## Reproduce the screenshots

Start the [controlled demo](../../getting-started/LINUX_DEMO.md) at the default
loopback ports. The [Windows setup](../../getting-started/INSTALL_AND_RUN.md#4-path-b-the-full-demonstration-with-the-user-interface-about-15-minutes)
serves the same views. From the repository root, install the browser driver and run
the checked-in capture script. Supply a local Chromium binary or install the
Playwright Chromium build. FFmpeg is required for the optional video.

```bash
npm --prefix projects/integrated-market-platform/e2e ci
IMP_SHOWCASE_CHROMIUM="$(command -v chromium)" node docs/media/showcase/capture.mjs --video
```

The script launches a fresh browser and only permits requests to the local demo
origins. It checks the controlled market marker and the Paper scenario before
capture. Set `IMP_SHOWCASE_OUTPUT` to write captures to a different directory.
The capture date, feed heartbeat, account IDs and fixture timestamps may vary
between runs. To capture the optional standalone research screen, start the
[short-squeeze application](../../../projects/short-squeeze-project/short-squeeze-core/apps/research_screener/README.md)
locally in `FROZEN_DEMO` and add `--donor`. The older
[session gallery and scenario records](../../../projects/integrated-market-platform/docs/demo-assets/session12/SCREENSHOT-COLLECTION-SESSION12.html)
remain available as historical evidence.

## Video transcript

| Time | On-screen action |
| --- | --- |
| 0:00 | Paper Command opens on the controlled Paper scenario. The status panel, balances and activity refer to the internal simulator. |
| 0:10 | The Screener selects NVDA from the illustrative equity rows and opens its chart and evidence preview. |
| 0:20 | The NVDA instrument workspace displays controlled price and volume bars with CVD and market-structure summaries. |
| 0:30 | The Level 2 panel expands the NVDA book to show resting bid and ask levels, depth and spread. |
| 0:41 | Paper Portfolio shows the simulated experiment, account balances and six recorded fills. |
| 0:51 | The recorded AAPL entry opens to show what the controlled inference evaluated and which decision checks passed. |
| 1:00 | The linked execution trace follows that internal simulated order through the decision, risk and fill records. |
