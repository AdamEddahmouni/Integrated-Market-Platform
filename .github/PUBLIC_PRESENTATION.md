# Maintaining the public presentation

## Repository settings

Use **Integrated Market Platform (IMP)** as the project name in repository, release, and portfolio copy.

Use this About description.

> Evidence-driven market intelligence and quantitative research platform with short-squeeze analysis, market microstructure, explainable decisions, and simulated trading.

Use topics that describe the research and implementation.

```text
market-intelligence, quantitative-finance, quantitative-research, short-squeeze,
market-microstructure, order-flow, order-book, explainable-ai,
reproducible-research, trading-simulator, paper-trading, risk-management,
market-data, python, react, typescript, sqlite
```

1. Upload the [social preview PNG](../docs/media/brand/social-preview.png) in **Settings → General → Social preview**.
2. In **Settings → Pages**, choose **GitHub Actions** as the source. Run the **Publish project website** workflow from the default branch and verify the deployed site before adding its URL to the About sidebar.
3. Check that **Security → Advisories** offers private vulnerability reporting. Update the public reporting instructions if the repository uses a different channel.
4. Keep research questions in Issues while the templates cover that workflow. Enable Discussions only when a maintainer can moderate and respond. Keep the Wiki disabled if it contains no actively maintained material.
5. Pin IMP from the author's GitHub profile if it belongs among the featured projects.

## Release presentation checklist

- [ ] Read the README from a first-time visitor's perspective. Check GitHub's light and dark themes and both narrow and wide windows.
- [ ] Verify that links and image descriptions pass `python tools/check_public_presentation.py`. Confirm external destinations and the deployed site independently.
- [ ] Cross-check the release tag, source SHA, validation status, test counts, and dates against their individual CI runs. Call out failed jobs and unsupported workflows.
- [ ] Check that every capture has a revision, scenario, disclosure, and text description. Verify that the recording has a transcript and plays at the requested resolution.
- [ ] Review screenshots and downloads for account details, personal paths, provider secrets, and redistribution restrictions.
- [ ] Confirm that the site, README, release notes, and About description use the same name and research boundaries.
- [ ] Update [the validation matrix](../docs/public/VALIDATION.md), [release notes](../docs/public/RELEASES.md), and [changelog](../CHANGELOG.md). Attach only assets whose source and release revision are documented.
