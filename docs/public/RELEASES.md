# IMP release guide

[Documentation](../README.md) · [Validation status](VALIDATION.md) · [Changelog](../../CHANGELOG.md)

## Initial public research snapshot

[`release-2026.11.29`](https://github.com/AdamEddahmouni/Integrated-Market-Platform/releases/tag/release-2026.11.29) points to source commit `b2f6d65d`. Its date identifies the repository snapshot. The independently versioned short-squeeze core and market-data pipeline are `0.16.0` and `2.0.0`, respectively. [Short-squeeze package](../../projects/short-squeeze-project/short-squeeze-core/pyproject.toml) · [Market-data pipeline package](../../projects/integrated-market-platform/pipelines/stock_data/pyproject.toml)

- **Contents.** Market screener, short-squeeze rules, order-flow and Level 2 analysis, evidence-checked proposals, and a controlled Paper simulator. The source includes eight deterministic examples, installation guides, and a data catalog. [Architecture](ARCHITECTURE.md) · [Research](RESEARCH.md)
- **Verification.** Windows Clean Install, Public Guardrails and the configured IMP Validation slices passed on the tagged revision. Hosted demo probes cover service startup and HTTP reachability. The November 30 presentation merge `1ea9c90a` passed Windows Clean Install and Public Guardrails while its changed Python validation failed on the known public-distribution cases. The test-only revision `8c5b0f91` passed all three workflows, reporting those cases as two documented skips and one expected failure while a passing check confirms the rest of the recorded authority chain still matches. [Revision-specific evidence](VALIDATION.md)
- **Boundaries.** The public replay uses labeled synthetic bars. Paper fills and account results demonstrate software behavior. Independent interactive setup, real model inference and live-provider operation are outside the recorded public verification. [Limitations](../LIMITATIONS.md) · [Data availability](../reproducibility/BRING_YOUR_OWN_DATA.md)
- **Reproduction.** Follow the installation guide from the tagged Git checkout. GitHub supplies ZIP and tar.gz source archives. The browser demo needs `git clone` so the launcher can establish the source revision. [Install guide at the release tag](https://github.com/AdamEddahmouni/Integrated-Market-Platform/blob/release-2026.11.29/docs/getting-started/INSTALL_AND_RUN.md) · [Current setup guide](../getting-started/INSTALL_AND_RUN.md)

## Future research snapshots

Use `release-YYYY.MM.DD` for dated public research snapshots. Include these details in each release description.

1. The tag, source commit, and purpose of the snapshot.
2. Highlights and compatibility changes, including prerequisites and any breaking changes.
3. What inputs ship, which are synthetic, and which require separately licensed data or an account.
4. Workflows and manual checks run on that exact revision, with links, relevant failures and outstanding checks.
5. Version-matched screenshots or recordings when available, with source, capture date and fixture disclosure.
6. Installation, demonstration shutdown, limitations, and citation instructions.

Before publishing, check the installation and documentation links, screenshot captions and accessibility, data and third-party asset permissions, source revision in each validation reference, and README or website claims that point to the release. [Install and run](../getting-started/INSTALL_AND_RUN.md) · [Validation evidence](VALIDATION.md) · [Citation metadata](../../CITATION.cff)
