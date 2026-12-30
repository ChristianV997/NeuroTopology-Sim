# Brain anatomy model: source, credits and licence

`brain.glb` and `manifest.json` are **modified** copies of the files from
[itayinbarr/brainproject](https://github.com/itayinbarr/brainproject), path
`brain-atlas/models/`, commit `2929e94f521a8ddceab26bc100a98dc06b0da060`.

## Changes made

64 meshes were removed, with their geometry and manifest entries; the other 373
are unchanged. White-matter tracts are therefore not included.

- The 54 white-matter tract tubes (HCP1065), which carry Human Connectome Project
  data-use terms.
- All 10 meshes that use the material named "White matter" in the file, because
  Z-Anatomy lists a "White matter" source with no stated licence (see below):
  "White matter of telencephalon" (left, right), fornix (left, right), anterior
  commissure, hippocampal commissure, posterior commissure, septum pellucidum and
  stria medullaris thalami (left, right). The shared material name is the only
  link the file gives to that source; it does not record where each mesh came from.

The corpus callosum and stria terminalis use other materials and are kept.

Source checksums before the change: `brain.glb`
`76a49ea4526a4880613aec7a02756bd7301b0b9d0680d7cae33e197b672c5453`,
`manifest.json` `66c32355e02c3ba5fadf3b3bdb61b18c619162d6c5ee2083262e59bed4274d93`.

| File | SHA-256 |
|---|---|
| `brain.glb` | `4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec` |
| `manifest.json` | `a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0` |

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

All four added atlases were built from Human Connectome Project (HCP) scans, so
these 42 meshes are HCP-derived:

| Atlas | Meshes | HCP scans used |
|---|---|---|
| CIT168 subcortical (Pauli 2018) | 10 | S500 release |
| CIT168 amygdala (Tyszka 2016) | 8 | S500 release |
| Thalamic (Najdenovska 2018) | 14 | [70 HCP subjects](https://pmc.ncbi.nlm.nih.gov/articles/PMC6257045) |
| Hypothalamic (Neudorfer 2020) | 10 | [990 scans, S1200 release](https://www.nature.com/articles/s41597-020-00644-6) |

The HCP-derived meshes are redistributed under the HCP Open Access Data Use
Terms, in addition to the atlas licences above. Anyone who redistributes them, or
data derived from them, must do so under the same terms. The [WU-Minn HCP Open Access Data Use Terms](https://www.humanconnectome.org/study/hcp-young-adult/document/wu-minn-hcp-consortium-open-access-data-use-terms)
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
- "White matter" from the University of Washington (meshes using this material were
  removed, see above): Z-Anatomy states no licence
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
