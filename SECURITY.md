# Security

## Reporting a problem

If you find a security issue, please don't open a public issue. Use GitHub's private vulnerability reporting on this
repository if the Security tab offers **Report a vulnerability**. If private reporting is unavailable, contact the [maintainer](https://github.com/AdamEddahmouni) privately before sharing details.

## Release and execution scope

The [public research snapshot](docs/public/RELEASES.md) is the supported reference for reproducing a report.
This research project carries no production support commitment. The public demo uses an internal simulator for
Paper fills. Live mode is designed for observation. See [known limitations](docs/LIMITATIONS.md).

## Credentials

- No credentials are stored in this repository. `.env.example` files hold empty values or a placeholder like
  `CHANGEME`.
- The demo and the tests need no API keys.
- Optional providers (Anthropic, FRED, EIA, FINRA, broker gateways) read keys from your own environment or a local
  `.env` file, which git ignores.
- The history was scanned before publication (gitleaks plus custom scans). See
  `docs/development-history/PROVENANCE.md`.
