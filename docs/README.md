# IMP documentation

[Project overview](../README.md) · [Project website](https://adameddahmouni.github.io/Integrated-Market-Platform/) · [One-page overview (PDF)](media/project-brief.pdf) · [Release guide](public/RELEASES.md) · [Public roadmap](public/ROADMAP.md)

## Run it

- **See the workstation.** Explore labeled captures of the market workspace and controlled Paper simulation. [Product gallery](media/showcase/README.md)
- **Run eight deterministic research examples.** The Python-only path covers screening, short-squeeze evidence, market microstructure, the AI decision gate and simulated accounting. Start with [Python examples and focused tests](getting-started/INSTALL_AND_RUN.md#3-path-a-run-the-code-examples-and-tests-python-only-about-5-minutes) and use the [example guide](../projects/integrated-market-platform/examples/ist495/README.md) to pick a topic.
- **Open the interactive workstation.** The controlled demo runs the screener, instrument workspace and Paper portfolio locally on fixture or synthetic data. See [browser demo setup and shutdown](getting-started/INSTALL_AND_RUN.md#4-path-b-the-full-demonstration-with-the-user-interface-about-15-minutes) and [troubleshooting](getting-started/INSTALL_AND_RUN.md#5-troubleshooting), or follow the [Linux examples and manual demo](getting-started/LINUX_DEMO.md).

## Understand the system

- **Architecture and source map.** See how the local UI, Python API, research engines, evidence gate and simulated ledger fit together. [Public architecture](public/ARCHITECTURE.md)
- **Methods and findings.** Read the short-squeeze research question, evidence rules, formula conventions and limits of the published experiments. [Research overview](public/RESEARCH.md)
- **Validation and limitations.** Compare hosted and author-machine checks by revision, including the Debian cloud check, then review provider, data and operating-system constraints. [Validation status](public/VALIDATION.md) · [Known limitations](LIMITATIONS.md)
- **Data and reproducibility.** Look up included fixtures, their checksums, and the external data some research requires. [Data catalog](reproducibility/DATA-CATALOG.md) · [Bring your own data](reproducibility/BRING_YOUR_OWN_DATA.md) · [Donor and fixture map](DONOR_FIXTURE_MAP.md)

## Work with the project

- **Develop and contribute.** Use the [IMP source entry point](../projects/integrated-market-platform/README.md), [contribution guide](../CONTRIBUTING.md) and [security policy](../SECURITY.md). For release maintenance, see the [public presentation checklist](../.github/PUBLIC_PRESENTATION.md). The [platform glossary](../projects/integrated-market-platform/docs/GLOSSARY.md) defines domain terms used in implementation records.
- **Cite or reuse the work.** Cite a release tag or commit for reproducible research. [Citation metadata](../CITATION.cff) · [Apache 2.0 license](../LICENSE) · [Project notice](../NOTICE) · [Third-party notices](../THIRD_PARTY_NOTICES.md)

## Development history

The public repository preserves research records and specifications from the development monorepo. They describe particular builds and may reference historical hashes, provider credentials you must supply, or paths from the original workstation. Use the guides above for current public entry points. [Repository provenance](development-history/PROVENANCE.md) · [History index](history/INDEX.md) · [Preserved constraints](history/PRESERVED-CONSTRAINTS.md) · [Historical references](history/HISTORICAL-REFERENCES.md) · [Launcher history](history/LAUNCHER-RECONSTRUCTION.md) · [Project notes archive](history/PROJECT_NOTES_INDEX.md) · [Monorepo workflow](MONOREPO_WORKFLOW.md)
