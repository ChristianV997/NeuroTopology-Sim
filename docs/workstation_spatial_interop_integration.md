# Workstation Spatial Interoperability Integration (`#752` ↔ `#764`)

> **Governance:** `HOLD / CONDITIONAL` · `scientific_pass = false` · `asankhata_firewall_intact = true` · `DIAGNOSTIC_FLOAT_ONLY` · `clinical_claim_allowed = false`.

Integrates PR `#764`'s connectome/volumetric interoperability contracts (`c02739c86e3b07e301c4d4a903ff00fae6ccc141`) with PR `#752`'s native workstation scenes (`7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5`) without duplicating validators, editing shared shell files, or relaxing anatomical abstention gates.

## Dependency Pins & Module Ownership

- **Base PR `#752`:** `codex/unified-atlas-workstation-integration-20270103` @ `7bde247d75f3ade8cb51e195b13bc7e3a2e8dad5`
- **Sibling Dependency PR `#764`:** `antigravity/connectome-volume-adapters-20270103` @ `c02739c86e3b07e301c4d4a903ff00fae6ccc141`
- **Related Native Contracts Reused (Read-Only):** `#750` (`67863b40`), `#751` (`1b749fe7`), `#753` (`ffd5209b`), `#757` (`650d4177`), `#762` (`14edd0a9`)
- **Isolated New Modules Owned Here:**
  - `apps/awareness_studio/src/awareness_studio/web/static/spatial_adapters/synthetic_nifti_fixture.mjs`
  - `apps/awareness_studio/src/awareness_studio/web/static/spatial_adapters/workstation_interop_adapter.mjs`
  - `apps/awareness_studio/tests/test_workstation_interop_adapter.mjs`
  - `apps/awareness_studio/tests/test_workstation_interop_adapter.py`
  - `docs/workstation_spatial_interop_integration.md`

## Coordinate Evidence Taxonomy (`COORDINATE_EVIDENCE_LEVELS`)

| Tier | Meaning in Code | Physical Anatomy Verified? | Workstation Behavior |
|---|---|---|---|
| `verified` | Cryptographic JSON/graph/sidecar SHA-256 digests (`nts.native-connectome-frame/v1` + `nts.native-connectome-provenance/v1`) or NIfTI header affine + unit + orientation / SHA-pinned `affine_4x4` contract passed | `false` (external fiducials/authentication still absent) | Allowed in native MNI / NIfTI slice / contract-verified overlay views |
| `declared` | Frame metadata (`coordinate_frame`, `nts.spatial-export-provenance/v1`, NIfTI space code) present without complete digest/contract chain | `false` | `loadEvidence` abstains (`DECLARED_ONLY_FRAME_EVIDENCE_INSUFFICIENT`) with separate preview option |
| `inferred` | Artifact omits frame/units metadata; `MNI152NLin6Asym_mm` inferred only from exporter convention (`ds006644` legacy JSON) | `false` | `loadEvidence` abstains (`LEGACY_FRAME_EVIDENCE_UNAVAILABLE`) and points to `/static/unified_connectome.html` |
| `unavailable` | Missing/malformed export, `ds005917` native KMeans, `sform_code=0 && qform_code=0`, wrong subject/session, aborted or superseded request | `false` | `ABSTAIN`; `ds005917` routes separately to `/fmri-connectome?dataset=ds005917` |

## Wiring `loadEvidence` into `mountUnifiedConnectome` (`unified_spatial.mjs`)

```js
import { createConnectomeEvidenceLoader } from './spatial_adapters/workstation_interop_adapter.mjs';

const loadEvidence = createConnectomeEvidenceLoader({
  loadArtifact: (signal) => fetchText('/static/data/connectome.json', { signal }),
  loadFrameEvidence: (signal) => fetchText('/static/data/connectome.frame.json', { signal }),
  loadProvenanceEnvelope: (signal) => fetchJson('/static/data/connectome.provenance.json', { signal }),
  subjectId: state.subject,
  threshold: state.threshold,
});

// When frame sidecar or provenance is absent, loadEvidence throws structured ABSTAIN metadata
// so mountUnifiedConnectome returns { status: 'ABSTAIN', reason } and preserves legacy fallback.
connectomePromise = mountUnifiedConnectome(connectomeHost, {
  loadEvidence,
  onSelect: (hit) => selectNativeParcel(hit.index, hit.label),
});
```

## Known Limitations

1. **Single-Subject Sidecar in `mountUnifiedConnectome`:** `unified_native_connectome_scene.mjs` invokes `loadEvidence` once at mount and spreads one static `frameEvidenceJson` across `update(subjectId, threshold)` calls; `evidenceMetadata.unboundSubjectIds` explicitly records subjects not bound by that sidecar.
2. **Real NIfTI Server Files:** `/volumetric/{subject_id}` serves raw `.nii.gz` files without a sidecar affine manifest; decompression (`gzip`) and production NIfTI header decoding remain outside this pure-JS adapter.
3. **Standalone `#764` Resolution:** Until `#764` merges into `#752`, cross-frame GLB/volumetric overlay orchestration returns `DEPENDENCY_SPATIAL_ADAPTERS_UNAVAILABLE` unless `#764`'s modules are co-located or injected via `adapters`.
