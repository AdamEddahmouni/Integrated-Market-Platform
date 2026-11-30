# Known limitations

IMP was published as the research snapshot from a one-semester internship. The [public validation status](public/VALIDATION.md) records GitHub Actions results by commit, including the changed Python validation on the audited application revision `fedad100` and the presentation merge `1ea9c90a`, and the test-only revision `8c5b0f91` that reports the three public-distribution cases as two documented skips and one expected failure while verifying the rest of the recorded authority chain. This page records the earlier author-machine results and the constraints that affect reproduction.

## What has been verified, and where

The Python checks below ran in a fresh Windows clone with a new virtual environment, no API keys and none of the author’s IMP environment variables. The GitHub-hosted Windows runs separately covered the installation guide and controlled demo startup over HTTP. A separate Debian cloud check covered the manual browser demo in Chromium. An independent interactive walkthrough and macOS remain unverified. [Hosted results by revision](public/VALIDATION.md)

| Check | Result | Where it ran |
|---|---|---|
| Eight deterministic examples | All 8 passed | Fresh clone on the author's workstation, 2026-11-29 |
| Focused test command in the installation guide | 273 passed | Fresh clone on the author's workstation, 2026-11-29 |
| Full Python validation (`tools/imp.py validate full --workers 2`) | 11,026 tests. 10,931 passed, 89 skipped, 6 failed | Fresh clone on the author's workstation, 2026-11-29 |
| Standalone short-squeeze suite (`pytest tests` in `short-squeeze-core`) | 2,854 tests. 2,713 passed, 64 skipped, 44 failed, 33 errors | Fresh clone on the author's workstation, 2026-11-29 |
| Controlled browser walkthrough | Recorded on the author’s workstation | Recording build, 2026-11-25 |

Most of the 89 skips are tests that need market data excluded from this distribution. They report `bring-your-own-data` and run when those inputs are supplied. [Data availability guide](reproducibility/BRING_YOUR_OWN_DATA.md)

### Six author-machine full-validation failures

The six failures below come from the full local run at `fedad100`. The hosted changed-validation results are recorded separately in the [public validation status](public/VALIDATION.md): after `8c5b0f91` the Phase 0 collector check is an expected failure and the two `.cursor` checks skip, while the remaining publication failures described here are unchanged. The examples and focused selection passed locally.

- **5 fail because of how this repository was published.** Removing names from the history changed one design
  document whose SHA-256 is recorded in `manifests/phase0/canonical-authority.json`, so
  `tests/phase0/test_pipeline.py::EvidenceTests::test_collector_produces_required_step_10_11_ids` (that selector now
  passes; the authority resolution is the expected-failure test
  `test_collector_resolves_the_recorded_canonical_authority`) and
  `tests/phase8/test_end_to_end_acceptance.py::Phase8EndToEndTests::test_publication_verifier_passes` report a hash
  mismatch. Three tests in `tests/intelligence/test_release_governance.py` check that the code descends from a commit
  hard-coded in `release_governance/types.py` (`BUILD34_HEAD`); that commit has a different hash here. I left the
  recorded hashes alone rather than edit approval records after the fact.
- **1 depends on what else runs on your computer.**
  `tests/integration/test_futures_lane_acceptance_tool.py::FuturesLaneAcceptanceToolTests::test_live_projection_when_donor_up`
  skips when nothing listens on `127.0.0.1:8788`. In my run another local program was using that port, so the test
  treated it as the FuturesX bridge and failed. It skipped in my earlier runs, when the port was free.

Two failures in earlier runs are fixed in this release: a missing `.local` folder in a fresh clone
(`ui_api/paper_automation.py`) and a Windows file-replace race in `local_state/external_cache.py` that made
`tests/intelligence/test_paid_spend.py` flaky.

### Author-machine failures and errors in the short-squeeze research engine

The workstation row above is one run: 2,854 collected tests, 2,713 passed, 64 skipped, 44 failed and 33 errors.
Forty-four plus thirty-three is 77. An earlier report on a sanitized candidate counted 2,715 passes and 77 failed
or errored cases. Those are different runs. Do not add them together. The same 77 identities also failed on this
history before the market data was removed, so the removal did not cause them. None of them is in the examples.

- 24 compare the code with commits of the private repository (`git diff <commit>`). Those commits have different
  hashes here, so Git exits with 128.
- 39 check a frozen detection-context artifact (KLRS) by its recorded hash, which no longer matches in this history.
- 9 need Interactive Brokers software: a running IB Gateway, or the `ibapi` package, which is not on PyPI.
- 5 others: 2 phase 2V anchor regeneration tests, 1 regeneration test that gets Windows line endings, 1 check that
  finds `datetime.now` in two modules, and 1 check that finds an absolute path in an evidence fixture.

## Things that only work on my workstation

- **The browser demo's state folder.** `tools/demo_session12/demo_config.py` looks first for two folders that exist
  only on my machine (an `E:\IMP\...` demo package and a `D:\IMP\IMP-PORTABLE-...` runtime). On any other computer
  neither exists, and it falls back to `projects/.demo-package` with no portable runtime. Set
  `IMP_DEMO_PACKAGE_ROOT` if you want the state somewhere else.
- **Release tooling.** `tools/release_candidate/` refers to my production install folder. It is kept as history; it is
  not part of running the platform.
- **The monorepo guard.** `tools/monorepo_guard.py validate` without `--public`, and `--remote`, check that this is
  the private parent repository and look at child repositories on my GitHub account. Expect them to fail here. The
  public workflow, `.github/workflows/public-guardrails.yml`, runs the guard with `--public`, which skips only the
  origin check.
- **Older documents.** Some status pages and audits in `projects/` were written for my workstation. They mention
  local folders, internal ticket numbers, holds and commit hashes from the private repository. They are history, not
  instructions. The public history does not contain `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/`, or the engineering
  work log. A citation of those names in an older specification is a historical reference, not a file you can open.

## Features that are limited or missing

- **No real trading.** Paper mode simulates fills. Live mode only observes market data, and the backend locks
  execution. Sending orders to a broker is not part of this release and has not been tested.
- **Broker and data connections need your own accounts.** Live data comes from Interactive Brokers, moomoo, Finviz
  Elite and others, each with its own account, license and software. The `moomoo-api` package is proprietary and is
  not included. Without them, Live mode shows "unavailable", as in the screenshots.
- **The local AI model is not included.** The model weights and the `llama-server` binary are too large and are not
  mine to redistribute. Without them the AI panels say "not configured". The AI decision gate itself (example 5) does
  not need a model.
- **No cloud AI key.** No API key is included, and none of mine was ever committed to this history.
- **Short-squeeze calibration is incomplete.** See the research project's own
  [LIMITATIONS.md](../projects/short-squeeze-project/short-squeeze-core/docs/LIMITATIONS.md). The state model reports
  rules and evidence, not a probability.
- **Not production-qualified.** The platform never passed my own production release review; that work continues
  separately after the course.
- **Screenshots depict specific builds and inputs.** The November 25, 2026 captures predate the November 27 Paper workstation changes. The November 29 captures show the controlled-fixture workspace and a recorded simulated execution trace. The gallery identifies the source and input for each newer capture. [Product gallery](media/showcase/README.md)

## Data

- **Third-party market data is not included.** Recorded bars, quotes and captures from Interactive Brokers, Yahoo
  Finance, moomoo, Finviz and Kraken were removed from the whole history, because I could not establish the right to
  redistribute them. Their checksums, adapters and acquisition scripts stay.
  [BRING_YOUR_OWN_DATA.md](reproducibility/BRING_YOUR_OWN_DATA.md) lists what was removed and how to use your own
  copies. Two short-squeeze evaluation fixtures use labeled synthetic replacements for the bar, split and news records.
- **The Paper replay uses synthetic bars.** The BIYA 1-minute bars behind the replay, the demo and the Paper
  examples are a seeded synthetic stand-in with the recorded file's schema and calendar. They are labelled
  `synthetic-replay` and are not market observations.
- **Some tests skip without that data.** Tests that compare against values computed from a removed file skip with
  the reason `bring-your-own-data`. Their assertions are unchanged, and they run when you supply the file.
  [DATA-CATALOG.md](reproducibility/DATA-CATALOG.md) lists every data set that is included.
- A few futures data files existed only as Git LFS pointers without their content. They are not in this repository.

## History

- Commit hashes differ from the private repository because history was rewritten to remove material that could not
  be published. See [development-history/PROVENANCE.md](development-history/PROVENANCE.md).
- Evidence files that record a SHA-256 for another file may not match that file any more, because names, email
  addresses and paths inside it were replaced.
- Tests that read the private `.cursor/` helpers skip with a documented `public-distribution` reason. The Phase 0
  canonical-authority resolution is an expected failure because publishing rewrote the revision-3 specification. The
  recorded hashes stay as they were recorded, and restoring the bytes turns the expected failure into an unexpected
  success that fails validation. [Validation status](public/VALIDATION.md#public-distribution-validation-fix-2026-11-30)
- Only `main` was published. Unfinished branches are not included.

## Dependencies

- **Operating systems.** The Windows launcher and process-ownership checks use Windows-specific facilities. The Debian check used the manual setup and excluded the Windows-only cases from its focused test run. [Linux setup and verification](getting-started/LINUX_DEMO.md)

- **Long paths on Windows.** A few tracked data files have 197-character paths. With Windows long paths off (the
  default), clone into a short folder and use `git clone -c core.longpaths=true`, as the getting-started guide
  shows. A clone folder over about 80 characters breaks the virtual environment even with that flag.

- `requirements-academic.txt` pins every package used by the examples and the focused tests. The browser demo's
  setup (`tools/platform/bootstrap.py`) installs Python packages unpinned and needs Node.js 24 or newer; the UI's npm
  packages are pinned by `ui/package-lock.json`.
