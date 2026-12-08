# Release checklist

## v1.9.1

- [x] Bring in the energy-balance check of `model1_coupled.solve` with its tests, unchanged.
- [x] Compare every `result_dict` value of the five built-in sites under both physics choices with v1.9.0, excluding `versions`.
- [x] Reproduce case A of the FORGE 78B-32 and 58-32 forecasts of the cooling counterfactuals with the check.
- [x] Run the golden and slow test modules with the check.
- [x] Compare public names and signatures with v1.9.0.
- [x] Run the fast suite locally.
- [x] Build and check the wheel and source distribution.
- [x] Check a fresh wheel installation outside the checkout.
- [x] Run the link checker and the strict documentation build from a clean export.
- [x] Confirm that the results archives under `validation/` are unchanged since they were committed.
- [ ] Confirm the citation date against the actual tag date.
- [x] Record the fast matrix and slow job from CI.
- [ ] Tag v1.9.1 and publish the GitHub release.
- [ ] Check PyPI, the website and the Zenodo version DOI, and record publication.

See the [v1.9.1 release record](../releases/v1.9.1.md) for the checks and publication status.

## v1.9.0

- [x] Apply a stated trip time or trip scale to the open-hole trip profile, with fast tests that fail before the fix.
- [x] Compare every `result_dict` value of the five built-in sites under both physics choices with v1.8.0, excluding `versions`.
- [x] Run the golden comparison and the UT Austin benchmark tests of the fast suite.
- [x] Compare public names and signatures with v1.8.0, listing additions and changed signatures.
- [x] Run the fast suite locally.
- [x] Build and check the wheel and source distribution.
- [x] Check a fresh wheel installation outside the checkout.
- [x] Run the link checker and the strict documentation build from a clean export.
- [x] Confirm that the results archives under `validation/` are unchanged since they were committed.
- [x] Confirm the citation date against the actual tag date.
- [x] Record the fast matrix and slow job from CI, the slow job including `tests/test_operations_slow.py`.
- [x] Tag v1.9.0 and publish the GitHub release.
- [x] Check PyPI, the website and the Zenodo version DOI, and record publication.

See the [v1.9.0 release record](../releases/v1.9.0.md) for the checks and publication status.

## v1.8.0

- [x] Declare and score entry 14 before the release commit.
- [x] Correct the entry 14 tool assignment by a declared amendment, rescore it and update the release record.
- [x] Make the v1.8.0 physics the package default, with `physics='v1.7.0'` restoring the previous defaults.
- [x] Add the v1.8.0 site table and UT Austin values, and keep the v1.7.0 goldens tested under `physics='v1.7.0'`.
- [x] Reproduce the v1.7.0 goldens, site exports and benchmark values under `physics='v1.7.0'`.
- [x] Compare public names and signatures with v1.7.0, listing additions and changed defaults.
- [x] Run the fast suite and the full slow suite locally.
- [x] Build and check the wheel and source distribution, with the tool table in the wheel.
- [x] Check a fresh wheel installation outside the checkout.
- [x] Run the link checker and the strict documentation build from a clean export.
- [x] Confirm that the results archives under `validation/` are unchanged since they were committed, the original entry 14 archive included.
- [x] Confirm the citation date against the actual tag date.
- [x] Record the fast matrix and slow job from CI.
- [x] Tag v1.8.0 and publish the GitHub release.
- [x] Check PyPI, the website and the Zenodo version DOI, and record publication.

See the [v1.8.0 release record](../releases/v1.8.0.md) for the checks and publication status.

## v1.7.0

- [x] Merge the development and history-observation branches with a merge commit.
- [x] Keep every package default as in v1.6.0, with each new behaviour as an option.
- [x] Reproduce the five built-in site exports and the v1.6.0 site table against v1.6.0.
- [x] Reproduce the UT Austin values and benchmark dataset 1.0.
- [x] Compare public names and signatures with v1.6.0, allowing the documented additions.
- [x] Build and check the wheel and source distribution.
- [x] Check a fresh wheel installation outside the checkout.
- [x] Confirm that the results archives under `validation/` are unchanged since they were committed.
- [x] Pass the local fast suite, link checker and strict documentation build.
- [x] Pass the full physical suite locally.
- [x] Pass the fast suite across Python 3.11 to 3.14 on Linux, Windows and macOS, the wheel installations and the strict documentation build on CI.
- [x] Pass the full physical suite on CI at the release candidate.
- [x] Review the complete diff and verified release checks before tagging.
- [x] Confirm the citation date against the actual tag date.
- [x] Tag v1.7.0 and publish the GitHub release.
- [x] Allow the release tag in the `github-pages` environment and verify deployment.
- [x] Verify the PyPI installation, documentation website and Zenodo archive.

See the [v1.7.0 release record](../releases/v1.7.0.md) for the checks and publication status. The citation date and tag date are both 5 November 2026.

## v1.6.0

- [x] Declare and score each model change in the development log, and record the independent review.
- [x] Keep the earlier calculation modes and archived studies on the v1.5.0 calculation, and check that they reproduce their records.
- [x] Record the five built-in sites and the UT Austin benchmark under the v1.6.0 calculation, and update the documents that quote them.
- [x] Build and check the wheel and source distribution.
- [x] Check a fresh wheel installation outside the checkout.
- [x] Compare public names and signatures with v1.5.0, allowing the documented additions.
- [x] Compare the saved evidence of v1.5.0.
- [x] Pass the local fast suite and link checker.
- [x] Pass the fast suite across Python 3.11 to 3.14 on Linux, Windows and macOS, the wheel installations and the strict documentation build on CI.
- [x] Pass the full physical suite locally.
- [x] Pass the full physical suite on CI at the release candidate.
- [x] Review the complete diff and verified release checks before tagging.
- [x] Confirm the citation date against the actual tag date.
- [x] Tag v1.6.0 and publish the GitHub release.
- [x] Allow the release tag in the `github-pages` environment and verify deployment.
- [x] Verify the PyPI installation, documentation website and Zenodo archive.

See the [v1.6.0 release record](../releases/v1.6.0.md) for the checks and publication status. The citation date and tag date are both 29 October 2026.

## v1.5.0

- [x] Review the packaged TOML starter, generated site files and input checks.
- [x] Review the five result readings and the updated user documentation.
- [x] Add a strict documentation build and a release-triggered Pages workflow.
- [x] Move the two saved-file breakout-timing tests into the fast suite.
- [x] Check published values against retained evidence in the fast suite.
- [x] Build and check the wheel and source distribution.
- [x] Check a fresh wheel installation outside the checkout.
- [x] Compare public names and signatures with v1.4.3, allowing the documented additions.
- [x] Compare the five reference exports and preserve all saved numerical evidence.
- [x] Pass the local fast suite, link checker and strict documentation build.
- [x] Pass the fast suite across Python 3.11 to 3.14 on Linux, Windows and macOS, and check wheel installation on all three platforms.
- [x] Pass the full physical suite on CI at the release candidate.
- [x] Review the complete diff and verified release checks before tagging.
- [x] Confirm the citation date against the actual tag date.
- [x] Tag v1.5.0 and publish the GitHub release.
- [x] Allow the release tag in the `github-pages` environment and verify deployment.
- [x] Verify the PyPI installation, documentation website and Zenodo archive.

See the [v1.5.0 release record](../releases/v1.5.0.md) for the checks and
publication status. The citation date and tag date are both 23 October 2026.

## v1.4.0

- [x] Move the models and data into the package without changing the calculation.
- [x] Document the public interface and the replacement commands.
- [x] Build and check the wheel and source distribution, including a clean installation.
- [x] Pass the fast suite on Python 3.11 to 3.14.
- [x] Configure the PyPI and TestPyPI trusted publishers and GitHub environments.
- [x] Publish to TestPyPI and check installation in a fresh environment.
- [x] Assemble benchmark dataset 1.0 from retained inputs and outputs, with a manifest and separate upload ZIP.
- [x] Update reader documentation and add contribution, support and issue guides.
- [x] Check documentation links and the hashes of protected evidence.
- [x] Pass the complete fast and slow suite on CI at the final candidate commit; retain the run and its JUnit report.
- [x] Review the final diff against v1.3.6, the README, API page and dataset before tagging.
- [x] Accept the release and confirm that the citation date matches the tag date, 22 October 2026.
- [x] Tag v1.4.0 and publish the GitHub release; verify the PyPI publishing job.
- [x] Check `pip install borethm` in a fresh environment from PyPI.
- [x] Check the software's Zenodo archive, then add its all-versions DOI to the citation, README and NOTICE. Add an ORCID iD if supplied.
- [x] Upload the benchmark ZIP as a separate Zenodo dataset record and add its DOI to the dataset guide and README.

See the [release record](../releases/v1.4.0.md) for the commands and validation requirements. Keep publication checks open until their results have been confirmed.

## v1.3.6

- [x] Reproduce the paired breakout-timing values within 0.002 SG.
- [x] Record the complete fixed delay scans and opening brackets.
- [x] Check the scientific page's result-derived numbers against the saved JSON files.
- [x] Run the eight breakout-timing regressions, including fresh paired calculations.
- [x] Run the complete fast and slow suites.
- [x] Verify the final diff and the hashes of protected files.
- [x] Prepare local HTML previews of the scientific page and README section.
- [x] Accept the scientific page and README wording before publication.
- [x] Set `CITATION.cff`'s release date to the tag date, 19 October 2026.

Publication uses the annotated tag `v1.3.6` and the [GitHub release](https://github.com/ldocallaghan/BoreTHM/releases/tag/v1.3.6).
