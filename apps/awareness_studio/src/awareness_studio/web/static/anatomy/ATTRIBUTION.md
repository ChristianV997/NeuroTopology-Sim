# Brain anatomy model: source, credits and licence

`brain.glb` and `manifest.json` are **modified** copies of the files from
[itayinbarr/brainproject](https://github.com/itayinbarr/brainproject), path
`brain-atlas/models/`, commit `2929e94f521a8ddceab26bc100a98dc06b0da060`.

## Changes made

56 meshes were removed, with their geometry and manifest entries; the other 381
are unchanged.

- The 54 white-matter tract tubes (HCP1065), which carry Human Connectome Project
  data-use terms.
- "White matter of telencephalon", left and right, as a precaution: Z-Anatomy
  lists a "White matter" source with no stated licence (see below). The anterior
  and hippocampal commissures, fornix, septum pellucidum, posterior commissure and
  stria medullaris use the same material in the file and are kept.

Source checksums before the change: `brain.glb`
`76a49ea4526a4880613aec7a02756bd7301b0b9d0680d7cae33e197b672c5453`,
`manifest.json` `66c32355e02c3ba5fadf3b3bdb61b18c619162d6c5ee2083262e59bed4274d93`.

| File | SHA-256 |
|---|---|
| `brain.glb` | `9d3c78591407bf5ba7bd8f749ea04e24148a8cac7f114ed9d13c77fb3ff3a48c` |
| `manifest.json` | `4b297aaaec6ab27136d29401315098bbf4e7f6e2b06b4b208ef2175e4c6e5fb3` |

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

### Human Connectome Project acknowledgment

The CIT168 atlases were built from Human Connectome Project scans (S500
release). The [WU-Minn HCP Open Access Data Use Terms](https://www.humanconnectome.org/study/hcp-young-adult/document/wu-minn-hcp-consortium-open-access-data-use-terms)
ask for this wording, and say that data derived from HCP data is redistributed
under the same terms:

> Data were provided [in part] by the Human Connectome Project, WU-Minn Consortium (Principal Investigators: David Van Essen and Kamil Ugurbil; 1U54MH091657) funded by the 16 NIH Institutes and Centers that support the NIH Blueprint for Neuroscience Research; and by the McDonnell Center for Systems Neuroscience at Washington University.

### Further models listed by Z-Anatomy

Z-Anatomy lists these as "used as reference/included and adapted"
([License.txt, commit 5a07944](https://github.com/Z-Anatomy/Models-of-human-anatomy/blob/5a07944a0c73f4802450ec6d2adb4a171e8cdb30/License.txt)).
It does not say which meshes they contributed to. Only the entries that bear on
brain structures are repeated here.

- Brainder: "Brain for Blender" by Anderson Winkler, CC BY-SA 3.0,
  <https://brainder.org/brain-for-blender>
- "White matter" from the University of Washington: Z-Anatomy states no licence
  and gives no link, and no source page was found, so its licence is unknown. An
  [open issue at Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy/issues/10)
  asks about it; there was no maintainer reply when this was checked (30 December
  2026).
- "Cranial Nerves and Foramina" by University of Dundee, CAHID, CC BY 4.0 as
  stated by Z-Anatomy. The
  [model page](https://sketchfab.com/3d-models/cranial-nerves-and-foramina-a9358ee7a6dd4ea18a3622114405a4c7)
  credits Sophia Lappe and says it is based on BodyParts3D.

## Accuracy

Gross-anatomy teaching model, not for clinical or surgical use. The added deep
nuclei are approximate (about 7 mm, per the source project's
`docs/registration.md`). It is a generic reference brain: it is not any study
participant's anatomy and is not registered to this repository's EEG or fMRI
data.
