# Third-party notices

IMP's own code is Apache-2.0 (`LICENSE`). The short-squeeze project under `projects/short-squeeze-project` is MIT. No
third-party source code is copied into this repository. Dependencies are downloaded by `pip` and `npm` when you install
them, and each one keeps its own license.

## Attribution notices

**TradingView Lightweight Charts** (`lightweight-charts` 4.2.3, Apache-2.0). Used for the instrument and screener
charts.

> TradingView Lightweight Charts™, Copyright (c) TradingView, Inc. https://www.tradingview.com/

The chart component turns the built-in TradingView logo off (`attributionLogo: false`), so this notice and the link
above are the attribution. The full upstream NOTICE ships inside the npm package.

**LuxAlgo Vela** (`@luxalgo/vela` 0.7.3, Apache-2.0, Copyright LuxAlgo). Used for chart rendering helpers.

## Python packages

Pinned in `projects/integrated-market-platform/requirements-academic.txt`.

| Package | License |
|---|---|
| numpy | BSD-3-Clause (bundled parts: 0BSD, MIT, Zlib, CC0-1.0) |
| scipy, scikit-learn, joblib, threadpoolctl, colorama, cloudpickle | BSD-3-Clause |
| Pygments | BSD-2-Clause |
| pymongo, tzdata | Apache-2.0 |
| packaging | Apache-2.0 OR BSD-2-Clause |
| dnspython | ISC |
| pytest, pluggy, iniconfig, narwhals | MIT |

## JavaScript packages (`projects/integrated-market-platform/ui`, `e2e`)

From the npm lock files. Runtime: MIT 67, ISC 11, Apache-2.0 2, BSD-3-Clause 2, MIT AND ISC 1 (`victory-vendor`).
Development tools only: MIT, MPL-2.0 (`lightningcss`, `axe-core`), Apache-2.0 (Playwright), MIT-0, BSD, ISC,
BlueOak-1.0.0 (`lru-cache`), CC0-1.0 (`mdn-data`). Run `npm ls --all` in `ui/` for the exact tree.

## Optional broker SDK (not installed by default)

`projects/integrated-market-platform/tools/moomoo/requirements-opend.txt` pins `moomoo-api`, Futu's proprietary SDK for
the optional moomoo OpenD adapter. It is not part of this repository and is not needed for the demo or the tests. If you
install it, Futu's own terms apply.

## Market data

Data files and their sources are listed in `docs/reproducibility/DATA-CATALOG.md`. Public records (FINRA, SEC, House
disclosures) are US government or self-regulatory publications. Third-party market data (broker, Yahoo, moomoo,
Finviz and Kraken recordings) is not included, apart from a few Yahoo records in two short-squeeze evaluation
fixtures; see `docs/reproducibility/BRING_YOUR_OWN_DATA.md`. The BIYA replay
bars in the repository are a synthetic stand-in.
