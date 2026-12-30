# Brain anatomy model: source, credits and licence

`brain.glb` and `manifest.json` are unmodified copies from
[itayinbarr/brainproject](https://github.com/itayinbarr/brainproject), path
`brain-atlas/models/`, commit `2929e94f521a8ddceab26bc100a98dc06b0da060`.

| File | SHA-256 |
|---|---|
| `brain.glb` | `76a49ea4526a4880613aec7a02756bd7301b0b9d0680d7cae33e197b672c5453` |
| `manifest.json` | `66c32355e02c3ba5fadf3b3bdb61b18c619162d6c5ee2083262e59bed4274d93` |

## Licence

The model and its metadata are licensed
[Creative Commons Attribution-ShareAlike 4.0 International](https://creativecommons.org/licenses/by-sa/4.0/)
(full text in `LICENSE-CC-BY-SA-4.0.txt`). A modified version of the model that
is shared must stay under CC BY-SA 4.0 and keep this credit. The licence covers
these model files, not the rest of this repository.

The viewer page (`../brain_anatomy.html`) was written for this repository; it
does not include the source project's viewer code.

## Credits

- Z-Anatomy contributors, <https://www.z-anatomy.com/>
- BodyParts3D, (c) The Database Center for Life Science (DBCLS),
  <https://lifesciencedb.jp/bp3d/>
- Structures added by the source project by fitting open atlases onto the model:
  - CIT168 subcortical atlas, Pauli, Nili & Tyszka 2018, CC BY 4.0, <https://osf.io/jkzwp/>
  - CIT168 amygdala atlas, Tyszka & Pauli 2016, CC BY-SA 4.0, <https://osf.io/hksa6/>
  - Thalamic atlas, Najdenovska et al. 2018, CC BY-SA 4.0, <https://doi.org/10.5281/zenodo.1405484>
  - Hypothalamic atlas, Neudorfer et al. 2020, CC BY 4.0, <https://doi.org/10.5281/zenodo.3942115>
  - HCP1065 white-matter tract templates, CC BY-SA 4.0,
    <https://brain.labsolver.org/hcp_trk_atlas.html>. Yeh, FC. Population-based
    tract-to-region connectome of the human brain and its hierarchical topology.
    Nat Commun 13, 4933 (2022). <https://doi.org/10.1038/s41467-022-32595-4>

### Human Connectome Project acknowledgment

The HCP1065 atlas page says: "The data are derived from imaging data of the Human
Connectome Project. Using them requires additional acknowledgment." It links to
the [WU-Minn HCP Open Access Data Use Terms](https://www.humanconnectome.org/study/hcp-young-adult/document/wu-minn-hcp-consortium-open-access-data-use-terms),
which require this wording:

> Data were provided [in part] by the Human Connectome Project, WU-Minn Consortium (Principal Investigators: David Van Essen and Kamil Ugurbil; 1U54MH091657) funded by the 16 NIH Institutes and Centers that support the NIH Blueprint for Neuroscience Research; and by the McDonnell Center for Systems Neuroscience at Washington University.

Those terms also apply to redistribution: HCP data and any data derived from it,
including the 54 tracts in this model, may be redistributed only "under these same
Data Use Terms". Anyone passing the model on should pass on this notice too.

### Further models listed by Z-Anatomy

Z-Anatomy lists these as "used as reference/included and adapted"
([License.txt, commit 5a07944](https://github.com/Z-Anatomy/Models-of-human-anatomy/blob/5a07944a0c73f4802450ec6d2adb4a171e8cdb30/License.txt)).
It does not say which meshes they contributed to. Only the entries that bear on
brain structures are repeated here.

- Brainder: "Brain for Blender" by Anderson Winkler, CC BY-SA 3.0,
  <https://brainder.org/brain-for-blender>
- "White matter" from the University of Washington: Z-Anatomy states no licence
  and gives no link, and no source page was found, so its licence is unknown. An
  [open report to Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy/issues/7)
  says this credit is a mistake and the white matter is Brainder's; Z-Anatomy
  had not answered there when this was checked (30 December 2026).
- "Cranial Nerves and Foramina" by University of Dundee, CAHID, CC BY 4.0 as
  stated by Z-Anatomy. The
  [model page](https://sketchfab.com/3d-models/cranial-nerves-and-foramina-a9358ee7a6dd4ea18a3622114405a4c7)
  credits Sophia Lappe and says it is based on BodyParts3D.

## Accuracy

Gross-anatomy teaching model, not for clinical or surgical use. The added deep
nuclei and tracts are approximate (about 7 mm, per the source project's
`docs/registration.md`). It is a generic reference brain: it is not any study
participant's anatomy and is not registered to this repository's EEG or fMRI
data.
