# Licence and dataset-terms table (third-party code and data)

Status: documentation only. Checked 2026-12-30 (UTC) against main commit `e4361ea1`, which this branch contains through a merge. The import scan, manifests and dataset references are that commit's tree. No dependency, data file or code was changed, and no licence file was added. The licence for this repository is not chosen here.

## How this was checked

- **Software:** PyPI JSON metadata for the latest release of each package (licence expression, licence field and `License ::` classifiers). These are maintainer declarations, not a legal review. Pinned versions are shown where a requirements file pins one.
- **Upstream licence texts:** read from GitHub pages for neuromaps only (section 3).
- **Datasets:** OpenNeuro GraphQL dataset licence (latest snapshot) and DANDI published metadata. Metadata only: no dataset file was downloaded and no EEG was read.
- **Repository use:** AST scan of git-tracked, non-test Python files (this includes imports inside functions), and the git-tracked manifests `requirements*.txt`, `environment*.yml`, `pyproject.toml`, `setup.cfg` and `setup.py` (fixtures excluded).
- The separate candidate-package inventory in `docs/oss_compat/` (retrieved 2026-10-17, status HOLD / SYNTHETIC_ONLY) covers candidate packages, not this repository's dependencies, and was not reconciled line by line with this table.
- **Licence metadata is not use authorization.** A licence field or tag records how a maintainer or publisher labels an item. It does not show whether this repository may use a dataset: data-use agreements, credentialed access, consent or privacy terms and citation requirements can apply on top. Section 2 marks each dataset's use authorization as not checked or not determined.
- A PyPI licence field does not verify the distributed files, bundled third-party code or model weights.
- This is not legal advice.

## 1. This repository's own licence

- No `LICENSE`, `LICENCE`, `COPYING` or `NOTICE` file is tracked in this repository.
- `README.md` line 451 is `## License`. Line 453 still holds the template text: `[Specify license here: MIT, Apache-2.0, BSD-3, or other]`.
- The repository therefore declares no licence for its own code or documents. Choosing one is an owner decision. This document does not choose one and does not add a licence file.

## 2. Datasets

Licence is the metadata of the checked version. Use authorization is a separate question (access terms, consent, data-use agreements). This pass did not check it for any dataset, and the table says so.

| Dataset | Checked version | Licence (metadata) | Use authorization | Repository references |
|---|---|---|---|---|
| OpenNeuro ds000245 | tag 00001 | CC0 | not checked | REPORT files: REPORT_ds000245_global_efficiency_gate.md, REPORT_ds000245_schaefer100_motcorr_gate.md, REPORT_gate_ds000245_ds005620.md (4 paths in total); non-test code files: 27 |
| OpenNeuro ds001787 | tag 1.1.1 | CC0 | not checked | REPORT files: none; non-test code files: 39 |
| OpenNeuro ds002094 | tag 1.0.0 | CC0 | not checked | REPORT files: none; non-test code files: 15 |
| OpenNeuro ds003816 | tag 1.0.2 | CC0 | not checked | REPORT files: REPORT_ds003816_lkm_meditation_topology.md; non-test code files: 24 |
| OpenNeuro ds003969 | tag 1.0.0 | CC0 | not checked | REPORT files: none; non-test code files: 43 |
| OpenNeuro ds004040 | tag 1.0.0 | CC0 | not checked | REPORT files: REPORT_ds004040_trance_channeling_topology.md (2 paths in total); non-test code files: 3 |
| OpenNeuro ds004504 | tag 1.0.9 | CC0 | not checked | REPORT files: none; non-test code files: 2 |
| OpenNeuro ds004541 | tag 1.0.0 | CC0 | not checked | REPORT files: REPORT_ds004541_anesthesia_locroc_topology.md (2 paths in total); non-test code files: 6 |
| OpenNeuro ds004572 | tag 1.3.2 | CC0 | not checked | REPORT files: REPORT_ds004572_hypnosis_topology.md (3 paths in total); non-test code files: 1 |
| OpenNeuro ds004917 | tag 1.0.1 | CC0 | not checked | REPORT files: REPORT_ds004917_pcist_tms_topology.md (3 paths in total); non-test code files: 4 |
| OpenNeuro ds005237 | tag 1.1.3 | CC0 | not checked | REPORT files: REPORT_ds005237_dmn_cen_signed_topology.md, REPORT_ds005237_stroop_cen_state_topology.md (4 paths in total); non-test code files: 4 |
| OpenNeuro ds005555 | tag 1.1.3 | CC0 | not checked | REPORT files: REPORT_ds005555_boas_sleep_topology.md (3 paths in total); non-test code files: 6 |
| OpenNeuro ds005620 | tag 1.0.0 | CC0 in OpenNeuro metadata; **conflict**, see below | not checked | REPORT files: REPORT_ds005620_infrastructure_validation.md, REPORT_ds005620_pitnn_cohort_topology.md, REPORT_ds005620_scaled_channel_mean_topology.md, REPORT_gate_ds000245_ds005620.md (7 paths in total); non-test code files: 175 |
| OpenNeuro ds005917 | tag 1.2.0 | CC0 | not checked | REPORT files: REPORT_ds005917_ketamine_fmri_topology.md (2 paths in total); non-test code files: 15 |
| OpenNeuro ds006072 | tag 1.2.0 | CC0 | not checked | REPORT files: REPORT_ds006072_psilocybin_persistence_topology.md (2 paths in total); non-test code files: 2 |
| OpenNeuro ds006644 | tag 1.0.1 | CC0 | not checked | REPORT files: REPORT_ds006644_dmt_meditation_fmri_topology.md (2 paths in total); non-test code files: 10 |
| OpenNeuro ds008836 | tag 1.0.3 | CC0 | not checked | REPORT files: none; non-test code files: 3 |
| DANDI:000458 | version 0.230317.0039 (published) | CC-BY-4.0 | not checked | REPORT files: REPORT_dandi000458_isoflurane_topology.md (2 paths in total); non-test code files: 4 |
| PhysioNet GABA data (local folder) | not identified | **not determined** | **not determined** | `data/physionet_loader.py` (`load_physionet_gaba_folder`), `pipelines/run_physionet.py`; `configs/btc_icft/multi_dataset_real_sources.json` gives only the generic PhysioNet homepage; no licence in the repository |

- **CC0 (all OpenNeuro rows; ds005620 has a conflict, see its item):** the licence column is the metadata of the checked snapshot. CC0 waives copyright. It does not waive consent, privacy or other data-use conditions that may attach to human data. Those were not read per dataset, so the use-authorization column is 'not checked' for every OpenNeuro row.
- **ds005620: conflicting terms.** `dataset_importers/external_sources_seed.json` records that the dataset's `dataset_description.json` says CC0 and its `README.txt` says CC-BY-4.0, and `REPORT_ds005620_pitnn_cohort_topology.md` line 40 lists CC-BY-4.0. Not resolved here. Credit the authors in the meantime (the seed file advises this).
- **CC BY 4.0 (DANDI:000458):** attribution is required in reports and papers that use the data. The licence is metadata for the checked version. The dandiset's own terms and any consent conditions were not read, so use authorization is not checked.
- **PhysioNet:** `data/physionet_loader.py` defines `load_physionet_gaba_folder`, and `pipelines/run_physionet.py` is present. `configs/btc_icft/multi_dataset_real_sources.json` lists it as `PhysioNet_GABA` with only the generic PhysioNet homepage, and its notes say no PhysioNet dataset by that name exists: the pipeline reads a local folder of pre-computed spectral CSV files. No specific source or licence is recorded. Record the source and terms before using this pipeline on real data.
- **Citation placeholder:** `OPENNEURO_DATA_ACCESS.md` line 234 contains `[Citation TBD]`.

**Not covered by the table above.** It has 17 OpenNeuro rows, but 353 further OpenNeuro dataset IDs appear in tracked non-test files. Their licence and use authorization are **not determined**. 343 of them are listed in `tools/neurotech_benchmark/model_registry.py` (335 appear nowhere else). The rest appear in places such as scouting ledgers, the onboarding registry and report text. At least one script works on data from a dataset without a row: `scripts/acquire_and_extract_empirical.py` uses a local pair from `ds006623`. Check a dataset's terms before using it.

## 3. Software with a requirements entry

Licence category is derived from the PyPI classifiers, then from the licence field. `Non-test imports` counts import statements in git-tracked, non-test Python files.

| PyPI name | Import | Non-test imports | Licence category | PyPI licence text | Note |
|---|---|---|---|---|---|
| amazon-braket-sdk | braket | 5 | Apache-2.0 | Apache-2.0 |  |
| antropy | antropy | 2 | BSD | BSD (3-clause) |  |
| autoreject | autoreject | 1 | BSD | BSD-3-Clause |  |
| awscli | awscli | 0 | Apache-2.0 | Apache License 2.0 | no non-test import |
| biopython | Bio | 1 | unrecognised (read the text) | LicenseRef-Biopython-License-Agreement | non-SPDX licence agreement; read the text before redistribution |
| boto3 | boto3 | 12 | Apache-2.0 | Apache-2.0 |  |
| botocore | botocore | 18 | Apache-2.0 | Apache-2.0 |  |
| braindecode | braindecode | 0 | BSD | BSD-3-Clause | no non-test import |
| cripser | cripser | 1 | LGPL (weak copyleft) | LGPL-3.0-or-later | LGPL; imported by non-test code |
| edfio | edfio | 0 | Apache-2.0 | Apache-2.0 | no non-test import |
| edgeofpy | edgeofpy | 0 | Apache-2.0 | Apache-2.0 | no non-test import |
| eegdash | eegdash | 3 | BSD | BSD-3-Clause |  |
| einops | einops | 0 | MIT | MIT License | no non-test import |
| fastapi | fastapi | 8 | MIT | MIT |  |
| fbm | fbm | 1 | MIT | MIT License |  |
| gudhi | gudhi | 8 | no licence text on PyPI |  | README policy line says MIT; `configs/research/batch3_source_registry.yaml` records a top-level MIT licence with some modules under GPLv3 or LGPL dependencies, unresolved |
| h5py | h5py | 2 | BSD | BSD-3-Clause |  |
| hdmf | hdmf | 0 | BSD | BSD-3-Clause | no non-test import |
| httpx | httpx | 0 | BSD | BSD-3-Clause | no non-test import |
| huggingface_hub | huggingface_hub | 0 | Apache-2.0 | Apache-2.0 | no non-test import |
| inferactively-pymdp | pymdp | 2 | MIT | MIT | pinned 0.0.7.1 (requirements-research.txt); latest release 1.0.5 |
| ipython | IPython | 0 | BSD | BSD-3-Clause | no non-test import |
| joblib | joblib | 1 | BSD | BSD-3-Clause |  |
| kmapper | kmapper | 1 | MIT | MIT License |  |
| matplotlib | matplotlib | 29 | PSF-style | License agreement for matplotlib versions 1.… |  |
| mdanalysis | MDAnalysis | 1 | LGPL (weak copyleft) | GNU Lesser General Public License v3 or late… | LGPL; imported by non-test code |
| mfdfa | MFDFA | 1 | MIT | MIT License |  |
| mne | mne | 42 | BSD | BSD-3-Clause |  |
| mne-bids | mne_bids | 4 | BSD | BSD-3-Clause |  |
| mne-connectivity | mne_connectivity | 0 | BSD | BSD 3-Clause License Copyright (c) 2021, MNE… | no non-test import |
| mne-icalabel | mne_icalabel | 1 | BSD | BSD-3-Clause |  |
| moabb | moabb | 3 | BSD | BSD-3-Clause |  |
| networkx | networkx | 7 | BSD | BSD-3-Clause |  |
| neurokit2 | neurokit2 | 0 | MIT | MIT License | no non-test import |
| neurolib | neurolib | 4 | MIT | MIT License |  |
| neuromaps | neuromaps | 2 | CONFLICT, see section 3 | Attribution-NonCommercial-ShareAlike 4.0 Int… | project LICENSE on main and PyPI licence field: CC BY-NC-SA 4.0; PyPI classifier and README policy line: BSD |
| nibabel | nibabel | 13 | MIT | MIT |  |
| nilearn | nilearn | 8 | BSD | BSD-3-Clause |  |
| numpy | numpy | 345 | compound expression (check parts) | BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0 |  |
| oqupy | oqupy | 1 | Apache-2.0 | Apache 2.0 |  |
| pandas | pandas | 19 | BSD | BSD-3-Clause |  |
| persim | persim | 2 | MIT | MIT License |  |
| psutil | psutil | 17 | BSD | BSD-3-Clause |  |
| py-pde | pde | 1 | MIT | MIT | pinned 0.58.0 (requirements-quantum.txt, requirements-research.txt); latest release 0.61.0 |
| pycrostates | pycrostates | 1 | BSD | BSD 3-Clause License Copyright (c) 2020, Vic… |  |
| pynwb | pynwb | 1 | BSD | BSD-3-Clause |  |
| pyriemann | pyriemann | 2 | BSD | BSD (3-clause) |  |
| pytest | pytest | 1 | MIT | MIT |  |
| pytest-timeout | pytest_timeout | 0 | MIT | DFSG approved; MIT License | no non-test import |
| pytorch-lightning | pytorch_lightning | 0 | Apache-2.0 | Apache-2.0 | no non-test import |
| pyyaml | yaml | 17 | MIT | MIT License |  |
| qutip | qutip | 3 | BSD | BSD-3-Clause | pinned 5.3.0 (requirements-quantum.txt); latest release 5.4.0 |
| remfile | remfile | 1 | no licence text on PyPI |  |  |
| ripser | ripser | 20 | MIT | MIT License |  |
| safetensors | safetensors | 3 | Apache-2.0 | Apache Software License |  |
| scikit-learn | sklearn | 37 | BSD | BSD-3-Clause |  |
| scipy | scipy | 85 | BSD | Copyright (c) 2001-2002 Enthought, Inc. 2003… |  |
| specparam | specparam | 1 | Apache-2.0 | Apache License, 2.0 |  |
| statsmodels | statsmodels | 2 | BSD | BSD-3-Clause |  |
| templateflow | templateflow | 1 | Apache-2.0 | Apache License Version 2.0, January 2004 |  |
| tensorboard | tensorboard | 0 | Apache-2.0 | Apache 2.0 | no non-test import |
| the_well | the_well | 1 | BSD | BSD 3-Clause License Copyright (c) 2024 Poly… |  |
| torch | torch | 12 | compound expression (check parts) | Apache-2.0 AND Apache-2.0 WITH LLVM-exceptio… |  |
| torch-geometric | torch_geometric | 3 | MIT | MIT |  |
| universal-brain | universal_brain | 0 | MIT | MIT | no non-test import |
| wandb | wandb | 0 | MIT | MIT License Copyright (c) 2021 Weights and B… | no non-test import |
| yasa | yasa | 0 | BSD | BSD-3-Clause | no non-test import |

**neuromaps: unresolved conflict.** Three sources say CC BY-NC-SA 4.0: the project `LICENSE` on the `main` branch (read 2026-12-30; the path `neuromaps/LICENSE` returns 404, but the root file exists), the PyPI licence field for version 0.0.7, and the GitHub README. Two say BSD: the PyPI classifier and `README.md` line 436 in this repository, which lists neuromaps as BSD-3. The PyPI release was not downloaded (out of scope for this pass), so the text inside the installed version is unverified. Until the owner decides, do not treat neuromaps as BSD-3; the non-commercial reading is the one the upstream text supports.

**Owner statement (30 December 2026):** the repository owner states that this repository is non-commercial. That bears on the neuromaps item, whose CC BY-NC-SA 4.0 text permits non-commercial use with credit and under share-alike conditions. This records the owner's statement only. It is not a legal finding, does not choose a licence for this repository, does not resolve the CC BY-NC-SA versus BSD conflict, is not use authorization for any dataset, and does not cover commercial use by anyone else.

**Compound expressions** (for example numpy and torch) combine several licences. Check each part before redistributing a bundle.

## 4. Imported in non-test code but absent from every manifest

| Import | PyPI name | Licence category | PyPI licence text | Non-test imports | First sites |
|---|---|---|---|---|---|
| bids | pybids | MIT | The MIT License (MIT) Copyright (c) 2015-201… | 2 | data/bids_ingest.py:576; data/bids_ingest.py:884 |
| bids_validator | bids-validator | MIT | MIT License | 4 | data/bids_ingest.py:582; data/bids_ingest.py:587; data/bids_ingest.py:862 |
| brainflow | brainflow | no licence text on PyPI |  | 1 | shared/interop/adapters/probes.py:54 |
| datalad | datalad | MIT | MIT | 3 | dual_engine/anesthesia_signed_winding_pipeline.py:327; dual_engine/anesthesia_signed_winding_pipeline.py:347; dual_engine/anesthesia_signed_winding_pipeline.py:90 |
| dipy | dipy | BSD | Unless otherwise specified by LICENSE.txt fi… | 6 | tools/motion_correction.py:152; tools/motion_correction.py:153; tools/spatial_normalization.py:123 |
| git | gitpython | BSD | BSD-3-Clause | 1 | scripts/run_all_deployments.py:291 |
| gtda | giotto-tda | AGPL-3.0 (strong copyleft) | GNU AGPLv3 | 3 | tools/tda_reproducibility/runners.py:211; topo_monitor/tda_adapters/backends.py:304; topo_monitor/tda_adapters/backends.py:333 |
| numba | numba | BSD | BSD License | 1 | sim/pitnn/kernels_fast.py:13 |
| paho | paho-mqtt | compound expression (check parts) | EPL-2.0 OR BSD-3-Clause | 1 | external/ecosystem.py:121 |
| pydantic | pydantic | MIT | MIT | 2 | apps/awareness_studio/src/awareness_studio/web/app.py:34; dashboard/adapters/artifact_reader.py:8 |
| pylsl | pylsl | MIT | MIT | 1 | shared/interop/adapters/probes.py:79 |
| pyscf | pyscf | Apache-2.0 | Apache-2.0 | 1 | scripts/run_tddft.py:63 |
| pythonosc | python-osc | public domain / CC0 / Unlicense | This is free and unencumbered software relea… | 1 | tools/visualization/osc_broadcaster.py:44 |
| ripserplusplus | ripserplusplus | MIT | License :: OSI Approved :: MIT License | 3 | tools/tda_reproducibility/runners.py:241; topo_monitor/tda_adapters/backends.py:223; topo_monitor/tda_adapters/backends.py:252 |
| tvb | tvb-library | GPL (strong copyleft) | TheVirtualBrain is a brain-simulation softwa… | 1 | scripts/tvb_validation_synthetic_check.py:44 |
| websocket | websocket-client | Apache-2.0 | Apache-2.0 | 1 | external/ecosystem.py:170 |

Imported in non-test code and declared only in a sub-project manifest:

- `anthropic` (`anthropic`): `"anthropic>=0.28",` in `apps/awareness_studio/pyproject.toml`.
- `dotenv` (`python-dotenv`): `"python-dotenv>=1.0",` in `apps/awareness_studio/pyproject.toml`.
- `mcp` (`mcp`): `chatgpt_app = ["mcp>=1.10"]` in `apps/awareness_studio/pyproject.toml`.
- `uvicorn` (`uvicorn`): `"uvicorn[standard]>=0.29",` in `apps/awareness_studio/pyproject.toml`.

Flagged for review:

- **giotto-tda (`gtda`, AGPL-3.0):** imported lazily inside functions in optional backends: `tools/tda_reproducibility/runners.py:211`, `topo_monitor/tda_adapters/backends.py:304`, `topo_monitor/tda_adapters/backends.py:333`. It is in no manifest, so a standard install does not pull it in. The repository policy (`README.md` line 436) says it is flagged as copyleft and not the default.
- **tvb-library (`tvb`, GPL-3.0+):** imported only in a script: `scripts/tvb_validation_synthetic_check.py:44`.
- **datalad (MIT):** imported inside functions in `dual_engine/anesthesia_signed_winding_pipeline.py:327`, `dual_engine/anesthesia_signed_winding_pipeline.py:347`, `dual_engine/anesthesia_signed_winding_pipeline.py:90`. It is in no manifest.
- **pydantic:** imported directly (`apps/awareness_studio/src/awareness_studio/web/app.py:34`, `dashboard/adapters/artifact_reader.py:8`) and declared in no manifest. It may arrive transitively through fastapi or anthropic; the repository does not say so.

## 5. Repository text that bears on licensing (quoted from the files)

`README.md` line 436:

> - **Dependencies**: Add only when justified (documented license, peer-reviewed, active maintainers). GUDHI (MIT), neuromaps (BSD-3), TemplateFlow (Apache-2.0) are approved; giotto-tda (AGPLv3) flagged as copyleft, not default.

`analysis/connectivity_topology.py`, lines 131–133 (docstring of `compute_granger_causality`):

```text
    prediction of `x` beyond `x`'s own past) via `statsmodels` (already a
    dependency) -- deliberately not IDTxl/JIDT (GPLv3), which this repo's
    tool-adoption policy excludes for transfer-entropy/directed-connectivity
```

`validation/pci_validation.py`, lines 74–77 (docstring of `pcist`):

```text
    stimulations", Brain Stimulation. https://doi.org/10.1016/j.brs.2019.05.013
    (Written from the published method description, not derived from or
    copied from the authors' GPLv3-licensed reference implementation, to avoid
    pulling a copyleft dependency into this repository.)
```

## 6. Open items for the owner

1. Choose and add a project licence. None is declared, and the README section is still template text.
2. Resolve neuromaps. The non-commercial text (main-branch `LICENSE`, PyPI licence field, GitHub README) conflicts with the BSD classification (PyPI classifier and README policy line). The owner's non-commercial statement is recorded in section 3; the conflict itself and how share-alike applies to anything distributed stay open. Check the text of the version actually installed.
3. Decide how `giotto-tda` (AGPL-3.0) and `tvb-library` (GPL-3.0+) are used. Options include keeping them as documented optional extras, moving them out of the repository, or accepting the copyleft terms.
4. Declare or remove the undeclared imports in section 4. `datalad` is used in a pipeline; `pydantic` is used directly.
5. Check the licences of the pinned versions that differ from the latest release (listed in the software table notes). This pass read the latest releases only.
6. Name the PhysioNet GABA source and record its terms before using the pipeline on real data.
7. Fill the `[Citation TBD]` placeholder in `OPENNEURO_DATA_ACCESS.md` line 234.

## 7. Limits

- PyPI licence fields are maintainer-declared. Packages can bundle other licences; numpy and torch do.
- OpenNeuro and DANDI values are for the snapshot read on the check date. Pinned dataset versions may differ.
- Only latest PyPI releases were read. Licences of pinned versions were not verified unless the note says so.
- The neuromaps release on PyPI was not downloaded. The text read is the `main` branch LICENSE and the README.
- Use authorization was not checked for any dataset (section 2). Licence metadata is not a grant of access.
- Coverage is main commit `e4361ea1` as merged into this branch. Commits added to main later are not covered.
- No code was run against any dataset, and no dependency was installed.
- Not covered: the FreeSurfer fsaverage5 surface data tracked at `apps/awareness_studio/src/awareness_studio/web/static/data/fsaverage5_pial.json`, browser libraries loaded from a CDN, model weights fetched by the encoder tools, and candidate datasets such as L-FAME (recorded as CC-BY-NC-4.0 in `dataset_importers/external_sources_seed.json`). Their terms need a separate check.

