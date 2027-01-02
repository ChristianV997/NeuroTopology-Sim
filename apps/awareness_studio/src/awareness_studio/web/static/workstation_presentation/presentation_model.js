(function (globalScope) {
  "use strict";

  const STANDING = "HOLD / CONDITIONAL";
  const SCIENTIFIC_PASS = false;
  const ASANKHATA_FIREWALL_INTACT = true;
  const DIAGNOSTIC_FLOAT_ONLY = true;

  const EEG_COLOR_STOPS = Object.freeze([
    "#071a50",
    "#147bb2",
    "#29c7a1",
    "#f0c64d",
    "#e34337",
  ]);

  const CAMERA_PRESETS = Object.freeze([
    Object.freeze({ id: "anterior", label: "Anterior", shortLabel: "ANT" }),
    Object.freeze({ id: "posterior", label: "Posterior", shortLabel: "POS" }),
    Object.freeze({ id: "left_lateral", label: "Left lateral", shortLabel: "L" }),
    Object.freeze({ id: "right_lateral", label: "Right lateral", shortLabel: "R" }),
    Object.freeze({ id: "superior", label: "Superior", shortLabel: "SUP" }),
    Object.freeze({ id: "reset", label: "Reset", shortLabel: "RST" }),
  ]);

  const VIEWS = Object.freeze({
    anatomy: Object.freeze({
      id: "anatomy",
      index: "01",
      title: "Anatomy",
      shortDesc: "Reference named structures",
      coordinateFrame: "Reference anatomy · GLB",
      coordinateUncertainty: "Reference template only (not participant-specific; deep structures approximate).",
      semanticKind: "REFERENCE_GEOMETRY",
      legendKind: "anatomy",
      cameraSupported: true,
      boundaryNote: "Reference anatomy is not an individual scan or surgical coordinate system.",
      allowedOverlays: Object.freeze([
        Object.freeze({ id: "cortex_surface", label: "Cortex surface" }),
        Object.freeze({ id: "deep_nuclei", label: "Deep structures" }),
        Object.freeze({ id: "hemisphere_split", label: "Hemisphere labels" }),
      ]),
    }),
    connectome: Object.freeze({
      id: "connectome",
      index: "02",
      title: "Functional Connectome",
      shortDesc: "Schaefer centroids & Pearson r",
      coordinateFrame: "Declared MNI centroids (unverified binding)",
      coordinateUncertainty: "Atlas correspondence unverified; |r| ≥ 0.30 export floor omits weaker edges.",
      semanticKind: "DERIVED",
      legendKind: "connectome",
      cameraSupported: true,
      boundaryNote: "Functional correlations are not anatomical white-matter tracts or causal pathways.",
      allowedOverlays: Object.freeze([
        Object.freeze({ id: "positive_edges", label: "Positive edges (r ≥ 0)" }),
        Object.freeze({ id: "negative_edges", label: "Negative edges (r < 0)" }),
        Object.freeze({ id: "parcel_nodes", label: "Parcel centroids" }),
      ]),
    }),
    eeg: Object.freeze({
      id: "eeg",
      index: "03",
      title: "EEG Projection",
      shortDesc: "Relative scalp-zone band power",
      coordinateFrame: "EEG projection · fsaverage5 (display only)",
      coordinateUncertainty: "Illustrative scalp-to-template projection; not cortical source localization.",
      semanticKind: "DERIVED",
      legendKind: "eeg",
      cameraSupported: true,
      boundaryNote: "Scalp power projections are not cortical source localization. Missing bands remain UNAVAILABLE.",
      allowedOverlays: Object.freeze([
        Object.freeze({ id: "winding_rings", label: "Same-recording winding rings" }),
        Object.freeze({ id: "h1_birth_pairs", label: "Same-recording H1 birth pairs" }),
        Object.freeze({ id: "phase_arrows", label: "Phase arrows (glyphs)" }),
      ]),
    }),
    topology: Object.freeze({
      id: "topology",
      index: "04",
      title: "Topology",
      shortDesc: "Winding & H1 birth-cell pairs",
      coordinateFrame: "Sensor topology · template display",
      coordinateUncertainty: "Derived display glyphs over montage triangles; birth-cell pairs are not traced cycles.",
      semanticKind: "DERIVED",
      legendKind: "topology",
      cameraSupported: true,
      boundaryNote: "H1 line segments mark birth-cell electrode pairs, not traced cycles or neural pathways.",
      allowedOverlays: Object.freeze([
        Object.freeze({ id: "winding_rings", label: "Winding rings" }),
        Object.freeze({ id: "h1_birth_pairs", label: "H1 birth-cell pairs" }),
        Object.freeze({ id: "phase_arrows", label: "Phase arrows (glyphs)" }),
      ]),
    }),
    mapper: Object.freeze({
      id: "mapper",
      index: "05",
      title: "Mapper",
      shortDesc: "Feature-space graph (non-spatial)",
      coordinateFrame: "Feature space · non-spatial layout",
      coordinateUncertainty: "Force-directed embedding; distances carry no anatomical or physical scale.",
      semanticKind: "DERIVED",
      legendKind: "mapper",
      cameraSupported: false,
      boundaryNote: "Non-spatial feature-space layout. Spatial camera presets and anatomical overlays do not apply.",
      allowedOverlays: Object.freeze([
        Object.freeze({ id: "cluster_edges", label: "Feature-space overlap edges" }),
        Object.freeze({ id: "node_labels", label: "Node cluster IDs" }),
      ]),
    }),
  });

  const VIEW_ORDER = Object.freeze(["anatomy", "connectome", "eeg", "topology", "mapper"]);

  function isPlainObject(v) {
    return v !== null && typeof v === "object" && !Array.isArray(v);
  }

  function finiteOrNull(v) {
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  }

  function nonEmptyString(v) {
    return typeof v === "string" && v.trim().length > 0 ? v.trim() : null;
  }

  function classifyDataOrigin(rawMode) {
    const s = nonEmptyString(rawMode);
    if (!s) {
      return { code: "UNAVAILABLE", label: "UNAVAILABLE", isSynthetic: false, isArtifact: false };
    }
    const lower = s.toLowerCase();
    if (lower === "unavailable") {
      return { code: "UNAVAILABLE", label: "UNAVAILABLE", isSynthetic: false, isArtifact: false };
    }
    if (lower === "artifact_backed") {
      return { code: "ARTIFACT_BACKED", label: "ARTIFACT-BACKED", isSynthetic: false, isArtifact: true };
    }
    if (lower.indexOf("synthetic") !== -1 || lower.indexOf("fixture") !== -1) {
      return { code: "SYNTHETIC_FIXTURE", label: "SYNTHETIC FIXTURE", isSynthetic: true, isArtifact: false };
    }
    // Never classify "live" or unrecognized strings as verified artifacts.
    return { code: "UNKNOWN", label: "UNKNOWN ORIGIN", isSynthetic: false, isArtifact: false };
  }

  function normalizeValueKind(rawKind, fallback) {
    const s = nonEmptyString(rawKind);
    if (!s) return fallback || "UNAVAILABLE";
    const lower = s.toLowerCase();
    if (lower === "measured") return "MEASURED";
    if (lower === "derived") return "DERIVED";
    if (lower === "reference_geometry" || lower === "reference geometry") return "REFERENCE_GEOMETRY";
    return "UNAVAILABLE";
  }

  function normalizeSelection(rawSel, viewDef) {
    if (!isPlainObject(rawSel)) {
      return {
        present: false,
        label: "No active selection",
        kind: "UNAVAILABLE",
        value: null,
        unit: null,
        dataset: null,
        subject: null,
        recording: null,
        condition: null,
        preprocessingVersion: null,
        provenanceSha: null,
        coordinateUncertainty: viewDef.coordinateUncertainty,
        missingReason: "no_selection",
      };
    }
    const label = nonEmptyString(rawSel.label);
    const val = finiteOrNull(rawSel.value);
    const unit = nonEmptyString(rawSel.unit);
    const hasScalar = val !== null && unit !== null;
    const defaultKind = hasScalar
      ? viewDef.semanticKind
      : (viewDef.id === "anatomy" && label ? "REFERENCE_GEOMETRY" : "UNAVAILABLE");
    return {
      present: Boolean(label || hasScalar),
      label: label || "No active selection",
      kind: normalizeValueKind(rawSel.kind || rawSel.valueKind || rawSel.value_kind, defaultKind),
      value: hasScalar ? val : null,
      unit: unit,
      dataset: nonEmptyString(rawSel.dataset),
      subject: nonEmptyString(rawSel.subject),
      recording: nonEmptyString(rawSel.recording || rawSel.recording_id),
      condition: nonEmptyString(rawSel.condition),
      preprocessingVersion: nonEmptyString(rawSel.preprocessingVersion || rawSel.preprocessing_version),
      provenanceSha: nonEmptyString(rawSel.provenanceSha || rawSel.provenance_sha256),
      coordinateUncertainty: nonEmptyString(rawSel.coordinateUncertainty) || viewDef.coordinateUncertainty,
      missingReason: hasScalar
        ? null
        : (nonEmptyString(rawSel.missingReason) || (val !== null && !unit ? "unit_undeclared" : "value_unavailable")),
    };
  }

  function normalizePresentationState(raw) {
    const src = isPlainObject(raw) ? raw : {};
    const rawView = nonEmptyString(src.view);
    const viewId = rawView && Object.prototype.hasOwnProperty.call(VIEWS, rawView) ? rawView : "anatomy";
    const viewDef = VIEWS[viewId];
    const allowedIds = viewDef.allowedOverlays.map(function (o) { return o.id; });
    const rawOverlays = Array.isArray(src.activeOverlays) ? src.activeOverlays : [];
    const activeOverlays = rawOverlays.filter(function (id) {
      return typeof id === "string" && allowedIds.indexOf(id) !== -1;
    });
    const rawCam = nonEmptyString(src.activeCameraPreset);
    const validCamIds = CAMERA_PRESETS.map(function (c) { return c.id; });
    const activeCameraPreset = viewDef.cameraSupported && rawCam && validCamIds.indexOf(rawCam) !== -1
      ? rawCam
      : (viewDef.cameraSupported ? "reset" : null);

    const legendRows = Array.isArray(src.legendRows)
      ? src.legendRows
          .filter(isPlainObject)
          .map(function (r) {
            const v = finiteOrNull(r.value);
            return {
              label: nonEmptyString(r.label) || "Unnamed",
              value: v,
              unit: nonEmptyString(r.unit),
              status: v !== null ? "PRESENT" : "UNAVAILABLE",
              missingReason: v !== null ? null : (nonEmptyString(r.missingReason) || "missing_value"),
            };
          })
      : [];

    const edgeSummary = isPlainObject(src.edgeSummary)
      ? {
          positiveCount: finiteOrNull(src.edgeSummary.positiveCount),
          negativeCount: finiteOrNull(src.edgeSummary.negativeCount),
          threshold: finiteOrNull(src.edgeSummary.threshold),
          exportFloor: 0.3,
        }
      : null;

    const topologySummary = isPlainObject(src.topologySummary)
      ? {
          h1BirthPairs: finiteOrNull(src.topologySummary.h1BirthPairs),
          posWindings: finiteOrNull(src.topologySummary.posWindings),
          negWindings: finiteOrNull(src.topologySummary.negWindings),
        }
      : null;

    return {
      standing: STANDING,
      scientificPass: SCIENTIFIC_PASS,
      asankhataFirewallIntact: ASANKHATA_FIREWALL_INTACT,
      diagnosticFloatOnly: DIAGNOSTIC_FLOAT_ONLY,
      view: viewId,
      viewDef: viewDef,
      dataOrigin: classifyDataOrigin(src.dataMode || src.data_mode),
      activeOverlays: activeOverlays,
      activeCameraPreset: activeCameraPreset,
      selectedEntity: normalizeSelection(src.selectedEntity, viewDef),
      legendRows: legendRows,
      edgeSummary: edgeSummary,
      topologySummary: topologySummary,
      reducedMotion: src.reducedMotion === true,
    };
  }

  const SYNTHETIC_FIXTURES = Object.freeze({
    anatomy: Object.freeze({
      view: "anatomy",
      dataMode: "synthetic_fixture",
      activeOverlays: ["cortex_surface", "deep_nuclei"],
      activeCameraPreset: "anterior",
      selectedEntity: {
        label: "Hippocampus (Left · Reference GLB)",
        value_kind: "reference_geometry",
        dataset: "reference_glb_synthetic_preview",
        preprocessing_version: "ref-glb-v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000wp_anat1",
        missingReason: "reference_geometry_only_no_scalar_attached",
      },
    }),
    connectome: Object.freeze({
      view: "connectome",
      dataMode: "synthetic_fixture",
      activeOverlays: ["positive_edges", "negative_edges", "parcel_nodes"],
      activeCameraPreset: "left_lateral",
      selectedEntity: {
        label: "17Networks_LH_DefaultA_PFCm_1",
        value_kind: "derived",
        value: 0.71,
        unit: "Pearson r",
        dataset: "ds006644_synthetic_fixture",
        subject: "sub-SYN02",
        recording_id: "rec-SYN02-rest",
        condition: "rest",
        preprocessing_version: "synthetic-fc-v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000wp_conn1",
      },
      edgeSummary: { positiveCount: 2, negativeCount: 1, threshold: 0.35 },
    }),
    eeg: Object.freeze({
      view: "eeg",
      dataMode: "synthetic_fixture",
      activeOverlays: ["winding_rings"],
      activeCameraPreset: "superior",
      selectedEntity: {
        label: "Alpha (8–13 Hz) · Occipital",
        value_kind: "derived",
        value: 0.72,
        unit: "relative power (0–1)",
        dataset: "ds005620_synthetic_fixture",
        subject: "sub-SYN01",
        recording_id: "rec-SYN01-awake",
        condition: "awake",
        preprocessing_version: "synthetic-eeg-v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000wp_eeg01",
      },
      legendRows: [
        { label: "Frontal", value: 0.21, unit: "rel" },
        { label: "Central", value: 0.34, unit: "rel" },
        { label: "Parietal", value: 0.58, unit: "rel" },
        { label: "Occipital", value: 0.72, unit: "rel" },
        { label: "Temporal", value: null, missingReason: "channel_group_rejected" },
      ],
    }),
    topology: Object.freeze({
      view: "topology",
      dataMode: "synthetic_fixture",
      activeOverlays: ["winding_rings", "h1_birth_pairs"],
      activeCameraPreset: "posterior",
      selectedEntity: {
        label: "Sensor winding & H1 birth pairs",
        value_kind: "derived",
        value: 4,
        unit: "birth pairs",
        dataset: "ds005620_synthetic_fixture",
        subject: "sub-SYN01",
        recording_id: "rec-SYN01-sedated",
        condition: "sedated",
        preprocessing_version: "synthetic-topo-v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000wp_topo1",
      },
      topologySummary: { h1BirthPairs: 4, posWindings: 3, negWindings: 2 },
    }),
    mapper: Object.freeze({
      view: "mapper",
      dataMode: "synthetic_fixture",
      activeOverlays: ["cluster_edges"],
      activeCameraPreset: null,
      selectedEntity: {
        label: "Cluster Node #07 (Feature space)",
        value_kind: "unavailable",
        dataset: "ds005620_synthetic_fixture",
        preprocessing_version: "synthetic-mapper-v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000wp_map01",
        missingReason: "non_spatial_layout_no_scalar_attached",
      },
    }),
  });

  const api = {
    STANDING: STANDING,
    SCIENTIFIC_PASS: SCIENTIFIC_PASS,
    ASANKHATA_FIREWALL_INTACT: ASANKHATA_FIREWALL_INTACT,
    DIAGNOSTIC_FLOAT_ONLY: DIAGNOSTIC_FLOAT_ONLY,
    EEG_COLOR_STOPS: EEG_COLOR_STOPS,
    CAMERA_PRESETS: CAMERA_PRESETS,
    VIEWS: VIEWS,
    VIEW_ORDER: VIEW_ORDER,
    classifyDataOrigin: classifyDataOrigin,
    normalizePresentationState: normalizePresentationState,
    SYNTHETIC_FIXTURES: SYNTHETIC_FIXTURES,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSWorkstationPresentationModel = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
