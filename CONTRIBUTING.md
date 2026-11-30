# Contributing

Thanks for taking a look. IMP started as my IST 495 internship project, and it is still mostly a one-person project, so
keep changes small and focused.

## Before you start

- Read the [installation guide](docs/getting-started/INSTALL_AND_RUN.md) and run the checks for the area you plan to change.
- Documentation corrections, reproducible bug reports, and research notes with public references are welcome. Credit original authors and identify any licensing or data-use constraints.
- Open an issue first for anything bigger than a bug fix, so we can agree on the approach.

## Making a change

1. Fork the repo and branch from `main`.
2. Work in `projects/integrated-market-platform` (or the project you are changing). Keep the existing structure.
3. Add or update tests next to the code you change.
4. Run the focused tests for the area you touched:

   ```powershell
   $env:PYTHONPATH = "src"; .\.venv\Scripts\python.exe -m pytest -q tests\<area>
   ```

   For public documentation, run `python tools/check_public_presentation.py` from the repository root. The full application suite is `python tools/imp.py validate full --workers 2` (about 25 minutes).
5. Open a pull request with a short description of what changed and how you tested it.

## Rules that matter

- Never commit credentials, `.env` files, local databases or personal paths.
- Never weaken an execution safeguard. IMP is paper trading only; changes that could place real orders will not be
  merged.
- Keep claims honest: if something is not tested, say so.

By contributing, you agree that your contribution is licensed under Apache-2.0 (or MIT for
`projects/short-squeeze-project`).
