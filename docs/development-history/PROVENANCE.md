# Repository provenance

This file explains where the history in this repository comes from and what was changed to publish it.

## Lineage

The project was built in a private monorepo during my IST 495 internship (August to November 2026). This public
repository is that monorepo's `main` branch, rewritten to remove material that could not be published, plus a few new
commits that add the license and the public guides.

| Point in history | Public commit | Date |
|---|---|---|
| First commit of the standalone IMP repository | `4942c109` | 2026-08-14 |
| Monorepo created from the local workspace | `8be1b570` | 2026-09-03 |
| Standalone IMP history merged into the monorepo, under `projects/integrated-market-platform/` | `8d3739f1` | 2026-09-04 |
| Canonical IMP synchronized through the G15 milestone | `fa5b4067` | 2026-09-09 |
| Last commit of the private `main` that was published | `74ad36aa` | 2026-11-27 |

The standalone history (356 commits from `4942c109`) is kept through a real merge, so `git log` follows both lines. The
short-squeeze project, the equity data work and the ticker metadata work came in as snapshot imports; their earlier
histories are summarized in [../history/INDEX.md](../history/INDEX.md).

Authorship and dates were not changed. Every commit keeps its original author, committer and timestamps. The commits
added for publication (from 2026-11-28 on) carry the date they were made.

## What was removed

The rewrite used [git-filter-repo](https://github.com/newren/git-filter-repo) on a separate clone. It removed these
from every commit, not just from the latest one:

- other students' class projects that had been copied into the workspace for reference (three credentials that
  belonged to those projects went with them);
- personal notes, an AI-assistant session transcript, and notes and screenshots of meetings and email with my
  instructor;
- audits that quoted those emails or reviewed a classmate's code;
- generated artifacts such as test output folders and a 16 MB database snapshot;
- third-party market data whose redistribution rights are not established: recorded bars, quotes, news and
  captures from Interactive Brokers, Yahoo Finance, moomoo, Finviz and Kraken, and screenshots of a live moomoo
  quote. Their manifests, pins, adapters and acquisition scripts stay. See
  [../reproducibility/BRING_YOUR_OWN_DATA.md](../reproducibility/BRING_YOUR_OWN_DATA.md).

It also replaced text inside the remaining files and commit messages:

- classmates' and presenters' names became "a classmate" or "a presenter";
- university email addresses became `redacted@university.invalid`;
- my personal email became my GitHub no-reply address;
- my Windows user folder in file paths became `imp-user`.

Because of those replacements some older documents read a little oddly ("a classmate's file"); the meaning is
unchanged.

Only `main` was published. Private backup refs, work-in-progress branches and internal worktree tags were left out.
None of the left-out branches was needed to build or run the published code.

## Commit hashes differ

Rewriting history gives every changed commit a new hash, so the hashes here do not match the private repository.
Older documents in `projects/` mention private hashes, internal ticket numbers (`IMP-###`) and folders on my
workstation. Those references were left as written; they are history, not links that work here. Evidence files that
record a file's SHA-256 may also no longer match, because the file was changed by the text replacements.

The map from private to public hashes is kept privately with the publication records. It is not in this repository.

## Checking it yourself

```powershell
git log --oneline --graph 4942c109 -n 5
git log --oneline 8d3739f1 -n 1
git rev-list --count HEAD
```

Data files are listed with their SHA-256 in [../reproducibility/DATA-CATALOG.md](../reproducibility/DATA-CATALOG.md).
