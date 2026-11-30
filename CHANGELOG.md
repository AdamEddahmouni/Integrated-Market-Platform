# Changelog

Major milestones, taken from the git history. Hashes are the commits in this repository. The full story is in
`docs/development-history/PROVENANCE.md` and the per-project work logs.

## Unreleased

- Reorganized the public README, documentation index, and research, architecture, and validation guides.
- Added a controlled-demo gallery, a project site, and reusable branding for public releases.
- Archived workspace notes under [development history](docs/history/INDEX.md) and added
  [public release notes](docs/public/RELEASES.md) and citation metadata.

## Public snapshot, 2026-11-29

Public snapshot of the Integrated Market Platform from the Penn State research internship. Adds the public distribution files (license, notices, getting-started guide, data
catalog, limitations, provenance) on top of the recorded demonstration build.

- Third-party market data was removed from the whole history. The Paper replay now reads a labelled synthetic
  stand-in for the BIYA 1-minute bars (`tools/controlled_replay/make_biya_replay_standin.py`). The replay adapter
  and UI store accept its pin besides the recorded file's, and the edge-statistics dataset records the hash of the
  file it actually read. Tests that need a removed file skip with `bring-your-own-data`.
- The BIYA earliest and latest boundary fixtures now use labeled synthetic bar, split and news entries in place of
  the remaining Yahoo records. The original fixture blobs were removed from the public history.
- The November 29 recording contributed controller-aware Command navigation, split-screen labels, chart and overlay
  layout, controlled-fixture labels, and the saved Paper decision, trace and equity presentations.
- Two fresh-clone defects were fixed: `ui_api/paper_automation.py` creates `.local/` before writing its scope-error
  log, and `local_state/external_cache.write_json_atomic` retries `os.replace` briefly on a Windows
  `PermissionError`.
- The private-monorepo guard workflow was replaced by `public-guardrails.yml`, which runs the same checks with
  `--public`. A Windows clean-install workflow and issue templates were added. The getting-started guide and the
  Windows workflow clone with `core.longpaths=true` into a short folder, because a few tracked paths are 197
  characters long.

## November 2026: demonstration and hardening (361 commits)

- Isolated, credential-free demonstration launcher with a controlled market fixture, network guard and Paper
  workstation (Sessions 12–16, ending at `74ad36aa`).
- Paper Command shows the autonomous controller's recorded activity; Level 2 and CVD provenance reporting fixed.
- Integration of the October work branches into `main` (Nov 16–20), fail-closed live lanes, stream backup and release
  rehearsal tooling.

## October 2026: Paper trading and collection (352 commits)

- Autonomous Paper controller across multiple universes, exact fractional accounting, spending ceilings.
- Overnight market-data collection with journal-backed persistence and segmented SQLite storage.
- Local AI screener synthesis with budget controls; FinBERT news sentiment.

## September 2026: one monorepo (1,471 commits)

- `8be1b570` (Sep 3): the workspace becomes one monorepo with the short-squeeze, ticker metadata and equity data
  projects.
- `8d3739f1` (Sep 4): the standalone IMP repository's full history is merged in under
  `projects/integrated-market-platform`.
- `fa5b4067` (Sep 9): canonical IMP synchronized through gate G15.
- Order flow (CVD, aggressor classification), Level 2 order book, provider adapters (FINRA, SEC, CFTC, FRED, EIA, Cboe,
  Nasdaq/NYSE Reg SHO), news intelligence, risk and portfolio accounting.

## August 2026: foundation (312 commits)

- `4942c109` (Aug 14): first commit of the governed phase 0 platform foundation.
- Offline registry, provider contracts, the first market-data and short-interest lanes. The original short-squeeze
  research continues in `projects/short-squeeze-project`.
