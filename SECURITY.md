# Security

## Reporting a problem

If you find a security issue, please don't open a public issue. Use GitHub's private vulnerability reporting on this
repository (Security tab, "Report a vulnerability"). I'll reply as soon as I can.

## What this project is and isn't

IMP is a research and paper trading platform. It never places real-money orders. The Paper ledger and the internal
execution simulator are the only execution paths enabled by default, and the code refuses live execution unless it is
explicitly authorized (see `docs/LIMITATIONS.md`).

## Credentials

- No credentials are stored in this repository. `.env.example` files hold empty values or a placeholder like
  `CHANGEME`.
- The demo and the tests need no API keys.
- Optional providers (Anthropic, FRED, EIA, FINRA, broker gateways) read keys from your own environment or a local
  `.env` file, which git ignores.
- The history was scanned before publication (gitleaks plus custom scans). See
  `docs/development-history/PROVENANCE.md`.
