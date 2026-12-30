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
  - HCP1065 white-matter tract templates (Yeh 2022), CC BY-SA 4.0

## Accuracy

Gross-anatomy teaching model, not for clinical or surgical use. The added deep
nuclei and tracts are approximate (about 7 mm, per the source project's
`docs/registration.md`). It is a generic reference brain: it is not any study
participant's anatomy and is not registered to this repository's EEG or fMRI
data.
