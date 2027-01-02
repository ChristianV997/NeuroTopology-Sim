/**
 * Barrel export for NeuroTopology-Sim spatial interoperability adapters
 * (functional connectome + volumetric/NiiVue overlays).
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */

export * from './connectome_atlas_adapter.mjs';
export {
  NIFTI_SPATIAL_UNITS,
  SPATIAL_UNIT_TO_MM,
  NIFTI_TEMPORAL_UNITS,
  TEMPORAL_UNIT_TO_S,
  NIFTI_SPACE_CODES,
  decodeNiftiXyztUnits,
  classifyNiftiSpaceCode,
  analyzeAffine4x4Mm,
  extractAffineFromNiftiHeader,
  validateVolumetricMask,
  validateVolumeDescriptor,
  prepareVolumetricOverlay,
} from './volumetric_overlay_adapter.mjs';
