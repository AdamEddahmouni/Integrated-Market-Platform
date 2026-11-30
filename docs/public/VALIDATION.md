# Public validation status

[Documentation](../README.md) · [Known limitations](../LIMITATIONS.md) · [Release guide](RELEASES.md)

The two application revisions below are both from November 29, 2026. The release tag points to `b2f6d65d`; the audited application revision is `fedad100`. The November 30 presentation merge (`1ea9c90a`) changes documentation, media, tests and workflows, not application code, and its hosted results follow the table. Results apply to the revision and scope shown.

| Check | Release tag `b2f6d65d` | Audited application revision `fedad100` |
|---|---|---|
| Windows Clean Install | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890563) | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46282370150) |
| Public Guardrails | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890646) | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46282370191) |
| IMP Validation | Passed for the workflow’s configured slices. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890673) | Failed in the changed Python validation job at **Run manifest validation**. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46282370282) · [Job details](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46282370282/job/141407225616) |
| UI typecheck, Vitest and build | Passed in the hosted UI job. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46277890673) | Passed in the hosted UI job. [Job details](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46282370282/job/141407225491) |

## Presentation merge, 2026-11-30

| Check on `1ea9c90a` | Result |
|---|---|
| Windows Clean Install | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46437566048) |
| Public Guardrails | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46437566047) |
| IMP Validation: UI, documentation and workflow jobs | Passed. [Hosted run](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46437566032) |
| IMP Validation: changed Python validation | Failed at **Run manifest validation**, as on `fedad100`. [Job details](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/runs/46437566032/job/141913565156) |

The later documentation update `19e6818d` passed Windows Clean Install and Public Guardrails. IMP Validation did not run for it because the workflow's path filter covers only the platform tree and its workflows. `1ea9c90a` remains the latest revision with a complete validation run.

A local rerun of the same changed-validation command at `1ea9c90a` (CPython 3.12 instead of the workflow's 3.11) selected 935 tests and reported one failure and two errors, all from the shape of the public distribution rather than the application paths used by the examples or the UI:

- `tests/phase0/test_pipeline.py::EvidenceTests::test_collector_produces_required_step_10_11_ids` reports a failed authority hash because the public history rewrite changed a document whose SHA-256 is recorded in the Phase 0 authority manifest.
- `tests/providers/test_opend_hop_interpreter.py::OpenDHopInterpreterTests::test_cloud_and_default_bootstrap_do_not_install_vendor_sdk` reads `.cursor/install-cloud-deps.sh`, which is not part of the public tree.
- `tests/validation/test_imp_cli.py::ImpCliTests::test_shell_policy_blocks_destructive_and_protected_branch_commands` reads `.cursor/hooks/policy.py`, which is also not part of the public tree.

The [known limitations](../LIMITATIONS.md#what-has-been-verified-and-where) describe the related author-machine failures. For later revisions, use the GitHub workflow history. [Windows Clean Install](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/workflows/windows-clean-install.yml) · [IMP Validation](https://github.com/AdamEddahmouni/Integrated-Market-Platform/actions/workflows/imp-validate.yml)

## What the results cover

| Workflow or capability | Evidence and scope |
|---|---|
| Python-only examples and focused tests | Hosted Windows created a fresh environment, installed the academic dependencies, checked the synthetic replay, ran all eight examples and ran the guide’s focused pytest selection. The examples use deterministic inputs and require no credentials. [Run the examples](../getting-started/INSTALL_AND_RUN.md#3-path-a-run-the-code-examples-and-tests-python-only-about-5-minutes) |
| Browser demo services | Hosted Windows bootstrapped Python and Node, ran the demo doctor, started the controlled services, probed both UI endpoints over HTTP, and stopped the services. Separate interactive browser evidence includes the author’s recording and the Debian cloud check below. Independent manual setup and walkthrough remain unverified. [Run the browser demo](../getting-started/INSTALL_AND_RUN.md#4-path-b-the-full-demonstration-with-the-user-interface-about-15-minutes) |
| Evidence gate and simulated accounting | Controlled inputs exercise proposal checks, refusals, fills and accounting. The controller fixture results in six simulated fills and $8.00 realized profit and loss, an accounting check with fixed inputs. [Example outputs](../../projects/integrated-market-platform/examples/ist495/README.md) |
| Optional providers and inference | Live-provider operation for the public release and inference using a separately configured model are outside the credential-free validation. Provider and model requirements are listed in the limitations. [Provider and AI constraints](../LIMITATIONS.md#features-that-are-limited-or-missing) |
| Research outcomes | The short-squeeze state and classification examples exercise rule behavior. Predictive validation remains incomplete. [Research methods and evidence](RESEARCH.md) |

## Debian cloud check

A Debian 13 Codex Cloud workspace used the `fedad100` platform source with CPython 3.11.18 and Node.js 24.22.3. The synthetic replay check and all eight examples passed, including a rerun after installing the documented pins into a fresh environment. The Windows-focused test command produced 265 passes and 20 passing subtests, along with eight Windows-specific failures and four process-ownership teardown errors. The Linux selection ignored six Windows-only process-owner tests and deselected two junction tests. It produced 264 passes and 20 passing subtests.

UI typecheck and production build passed, and Vitest passed 1,724 tests across 219 files. Chromium rendered the manually launched Screener, Paper Command and Portfolio. API probes through Vite verified controlled-fixture cumulative volume delta, six simulated fills, $8.00 realized P&L and $100,008.00 ending equity on the fixed scenario. [Linux examples and manual demo](../getting-started/LINUX_DEMO.md)

## Earlier author-machine evidence

The author’s fresh Windows clone on November 29 recorded eight examples passing and 273 focused tests passing. Its full platform validation recorded 10,931 passed, 89 skipped and six failed. The separate short-squeeze suite recorded 2,713 passed, 64 skipped, 44 failed and 33 errors. These counts describe those local runs. The hosted changed-validation failure above has its own job record. [Original counts and failure categories](../LIMITATIONS.md#what-has-been-verified-and-where)

## Reproduce a check

Clone the exact revision you want to evaluate, follow the appropriate installation path, and retain the commit, command, operating system, dependency versions and observed output. The data catalog identifies removed inputs and available replacements. Some tests report `bring-your-own-data` skips until licensed inputs are supplied. [Install and run](../getting-started/INSTALL_AND_RUN.md) · [Data availability](../reproducibility/BRING_YOUR_OWN_DATA.md)
