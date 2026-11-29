# Known limitations

This is a student project published at the end of a one-semester internship. This page lists what is unfinished,
what has only been checked on my own machine, and what in the repository will not work for you as written.

## What has been verified, and where

All checks so far ran on my workstation (Windows 10, CPython 3.11). The Python checks ran in a fresh clone of this
repository with a brand-new virtual environment, no API keys and none of my IMP environment variables.

| Check | Result | Where it ran |
|---|---|---|
| `examples/ist495/run_all.py` (8 examples) | All 8 OK | fresh clone, author's workstation |
| The pytest command in the getting-started guide | 273 passed, 0 failed | fresh clone, author's workstation |
| A wider focused set (same areas plus paper automation, order book, portfolio cash) | 344 passed, 0 failed | fresh clone, author's workstation |
| Full Python validation (`tools/imp.py validate full --workers 2`) | 11,026 tests: 10,956 passed, 63 skipped, 7 failed (explained below) | fresh clone, author's workstation |
| Browser demo (Path B in the getting-started guide) | Passed for the recorded demonstration on 2026-11-25 | author's workstation, not the fresh clone |
| UI unit tests (Vitest) and browser end-to-end tests | Not run for this release | |
| Anything on a second computer | **Not yet done** | |

So the honest summary is: the Python code runs from a clean clone on Windows. Whether the setup steps work on another
computer, another Windows install or macOS/Linux has not been shown yet.

### The 7 failing tests in the full validation

None of them is in the examples or the guide's test command.

- **5 fail because of how this repository was published.** Removing names from the history changed one design
  document whose SHA-256 is recorded in `manifests/phase0/canonical-authority.json`, so
  `tests/phase0/test_pipeline.py::EvidenceTests::test_collector_produces_required_step_10_11_ids` and
  `tests/phase8/test_end_to_end_acceptance.py::Phase8EndToEndTests::test_publication_verifier_passes` report a hash
  mismatch. Three tests in `tests/intelligence/test_release_governance.py` check that the code descends from a commit
  hard-coded in `release_governance/types.py` (`BUILD34_HEAD`); that commit has a different hash here. I left the
  recorded hashes alone rather than edit approval records after the fact.
- **1 is a real bug that shows up in a fresh clone.** When a Paper automation scope fails, `ui_api/paper_automation.py`
  writes to `.local/paper-automation-scope-errors.log` without creating `.local` first.
  `tests/platform/test_paper_multi_universe_controller.py::MultiUniverseControllerTests::test_failed_scope_does_not_suppress_healthy_scope`
  fails if it runs before anything else has created that folder, and passes once it exists.
- **1 is timing-sensitive.** `tests/intelligence/test_paid_spend.py::LedgerTests::test_concurrent_reservations_never_cross_the_cap`
  failed once under load and passed when re-run on its own.

## Things that only work on my workstation

- **The browser demo's state folder.** `tools/demo_session12/demo_config.py` looks first for two folders that exist
  only on my machine (an `E:\IMP\...` demo package and a `D:\IMP\IMP-PORTABLE-...` runtime). On any other computer
  neither exists, and it falls back to `projects/.demo-package` with no portable runtime. Set
  `IMP_DEMO_PACKAGE_ROOT` if you want the state somewhere else.
- **Release tooling.** `tools/release_candidate/` refers to my production install folder. It is kept as history; it is
  not part of running the platform.
- **The monorepo guard.** `tools/monorepo_guard.py validate --remote` and the workflow that calls it check child
  repositories on my GitHub account that are not part of this repository. Expect it to fail here.
- **Older documents.** Status pages, audits, agent instructions (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules/`) and work
  logs in `projects/` were written for my workstation. They mention local folders, internal ticket numbers, holds and
  commit hashes from the private repository. They are history, not instructions.

## Features that are limited or missing

- **No real trading.** Paper mode simulates fills. Live mode only observes market data, and the backend locks
  execution. Sending orders to a broker is not part of this release and has not been tested.
- **Broker and data connections need your own accounts.** Live data comes from Interactive Brokers, moomoo, Finviz
  Elite and others, each with its own account, license and software. The `moomoo-api` package is proprietary and is
  not included. Without them, Live mode shows "unavailable", as in the screenshots.
- **The local AI model is not included.** The model weights and the `llama-server` binary are too large and are not
  mine to redistribute. Without them the AI panels say "not configured". The AI decision gate itself (example 5) does
  not need a model.
- **No cloud AI key.** No API key is included. A key that had been committed by mistake was removed from the history.
- **Short-squeeze calibration is incomplete.** See the research project's own
  [LIMITATIONS.md](../projects/short-squeeze-project/short-squeeze-core/docs/LIMITATIONS.md). The state model reports
  rules and evidence, not a probability.
- **Not production-qualified.** The platform never passed my own production release review; that work continues
  separately after the course.
- **Screenshots are partial and a little older than the code.** The committed captures come from the 2026-11-25
  controlled demo, before the 2026-11-27 UI changes. There are no
  captures yet of the AI decision panels, the research pages or the system controls.

## Data

- Some data files are licensed market data (for example Interactive Brokers bars, moomoo and Finviz exports).
  [DATA-CATALOG.md](reproducibility/DATA-CATALOG.md) marks each set, and whether it can be downloaded again. If you
  reuse the repository, check those terms before redistributing the data.
- A few futures data files existed only as Git LFS pointers without their content. They are not in this repository.

## History

- Commit hashes differ from the private repository because history was rewritten to remove material that could not
  be published. See [development-history/PROVENANCE.md](development-history/PROVENANCE.md).
- Evidence files that record a SHA-256 for another file may not match that file any more, because names, email
  addresses and paths inside it were replaced.
- Only `main` was published. Unfinished branches are not included.

## Dependencies

- `requirements-academic.txt` pins every package used by the examples and the focused tests. The browser demo's
  setup (`tools/platform/bootstrap.py`) installs Python packages unpinned and needs Node.js 24 or newer; the UI's npm
  packages are pinned by `ui/package-lock.json`.
