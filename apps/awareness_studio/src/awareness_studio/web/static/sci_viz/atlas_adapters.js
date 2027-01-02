(function (globalScope) {
  "use strict";

  const STANDING = "HOLD / CONDITIONAL";
  const SCIENTIFIC_PASS = false;
  const ASANKHATA_FIREWALL_INTACT = true;
  const DIAGNOSTIC_FLOAT_ONLY = true;
  const ATLAS_NAMESPACE = "nts-atlas";
  const CONNECTOME_EXPORT_FLOOR = 0.3;

  const VALUE_KINDS = Object.freeze({
    MEASURED: "MEASURED",
    DERIVED: "DERIVED",
    REFERENCE_GEOMETRY: "REFERENCE_GEOMETRY",
    UNAVAILABLE: "UNAVAILABLE",
  });

  const EEG_COLOR_STOPS = Object.freeze([
    "#071a50",
    "#147bb2",
    "#29c7a1",
    "#f0c64d",
    "#e34337",
  ]);

  const EEG_BANDS = Object.freeze({
    delta: Object.freeze({ key: "delta", label: "Delta", rangeHz: "1–4 Hz", scaleMin: 0, scaleMax: 1, unit: "relative power (0–1)" }),
    theta: Object.freeze({ key: "theta", label: "Theta", rangeHz: "4–8 Hz", scaleMin: 0, scaleMax: 1, unit: "relative power (0–1)" }),
    alpha: Object.freeze({ key: "alpha", label: "Alpha", rangeHz: "8–13 Hz", scaleMin: 0, scaleMax: 1, unit: "relative power (0–1)" }),
    beta: Object.freeze({ key: "beta", label: "Beta", rangeHz: "13–30 Hz", scaleMin: 0, scaleMax: 1, unit: "relative power (0–1)" }),
    gamma_low: Object.freeze({ key: "gamma_low", label: "Low gamma", rangeHz: "30–45 Hz", scaleMin: 0, scaleMax: 1, unit: "relative power (0–1)" }),
  });

  const EEG_BAND_KEYS = Object.freeze(Object.keys(EEG_BANDS));

  const VALID_EEG_UNITS = Object.freeze([
    "relative_power",
    "relative power (0-1)",
    "relative power (0–1)",
    "ratio",
  ]);

  const VALID_CONNECTOME_UNITS = Object.freeze([
    "pearson r",
    "pearson_r",
    "r",
    "correlation",
  ]);

  const COORDINATE_FRAMES = Object.freeze({
    anatomy: Object.freeze({
      id: "reference_glb",
      label: "Reference anatomy · GLB",
      warning: "Reference anatomy is not an individual scan. Deep atlas structures are approximate.",
    }),
    eeg: Object.freeze({
      id: "fsaverage5_scalp_projection",
      label: "EEG projection · fsaverage5",
      warning: "Scalp projections are not source localization. No interpolated condition is a recording.",
    }),
    connectome: Object.freeze({
      id: "mni_schaefer100_centroids",
      label: "Functional connectivity · MNI centroids",
      warning: "Functional correlations are not causal tracts. Export retains |r| >= 0.30; slider cannot recover omitted edges.",
    }),
    topology: Object.freeze({
      id: "sensor_topology_template",
      label: "Sensor topology · template display",
      warning: "H1 lines mark birth-cell channel pairs, not traced cycles. Rings and phase arrows are display glyphs.",
    }),
    mapper: Object.freeze({
      id: "feature_space_non_spatial",
      label: "Feature space · non-spatial",
      warning: "Force-directed feature-space layout has no anatomical interpretation.",
    }),
  });

  const GLOBAL_BOUNDARIES = Object.freeze([
    "Reference anatomy is not an individual scan.",
    "Scalp projections are not source localization.",
    "Functional correlations are not causal tracts.",
    "Missing values remain unavailable, not zero.",
    "Synthetic fixtures must never appear as real measurements.",
  ]);

  const SURFACE_FALLBACK_DEFS = Object.freeze([
    Object.freeze({ key: "N", label: "φ_N Neural", desc: "Conditioned neural response summary" }),
    Object.freeze({ key: "F", label: "φ_F Perturbation", desc: "Fluctuation / perturbation response" }),
    Object.freeze({ key: "A", label: "φ_A Sensitivity (d′)", desc: "Objective task sensitivity" }),
    Object.freeze({ key: "C", label: "φ_C Confidence", desc: "Metacognitive confidence calibration" }),
    Object.freeze({ key: "R", label: "φ_R Explicit Report", desc: "Reported state / self-report timing" }),
    Object.freeze({ key: "P", label: "φ_P Action", desc: "History-conditioned behavioral action" }),
  ]);

  function isPlainObject(v) {
    return v !== null && typeof v === "object" && !Array.isArray(v);
  }

  function finiteOrNull(v) {
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  }

  function finiteIntOrNull(v) {
    return typeof v === "number" && Number.isSafeInteger(v) ? v : null;
  }

  function nonEmptyString(v) {
    return typeof v === "string" && v.trim().length > 0 ? v.trim() : null;
  }

  function normalizeUnitToken(v) {
    const s = nonEmptyString(v);
    return s ? s.toLowerCase() : null;
  }

  function normalizeValueKind(rawKind, fallback) {
    const s = normalizeUnitToken(rawKind);
    if (s === "measured") return VALUE_KINDS.MEASURED;
    if (s === "derived") return VALUE_KINDS.DERIVED;
    if (s === "reference_geometry" || s === "reference geometry") return VALUE_KINDS.REFERENCE_GEOMETRY;
    if (s === "unavailable") return VALUE_KINDS.UNAVAILABLE;
    return fallback || VALUE_KINDS.UNAVAILABLE;
  }

  function classifyDataOrigin(rawMode) {
    const s = normalizeUnitToken(rawMode);
    if (!s || s === "unavailable") {
      return {
        code: "UNAVAILABLE",
        label: "unavailable",
        isSynthetic: false,
        isMeasuredArtifact: false,
      };
    }
    if (s === "artifact_backed") {
      return {
        code: "ARTIFACT_BACKED",
        label: "artifact_backed",
        isSynthetic: false,
        isMeasuredArtifact: true,
      };
    }
    if (s.indexOf("synthetic") !== -1 || s.indexOf("fixture") !== -1) {
      return {
        code: "SYNTHETIC_FIXTURE",
        label: "synthetic_fixture",
        isSynthetic: true,
        isMeasuredArtifact: false,
      };
    }
    // Never classify "live" or unrecognized modes as verified measurements.
    return {
      code: "UNKNOWN",
      label: "unknown",
      isSynthetic: false,
      isMeasuredArtifact: false,
    };
  }

  function validateRelPower(raw) {
    if (typeof raw !== "number" || !Number.isFinite(raw)) {
      return { value: null, status: "UNAVAILABLE", missingReason: raw === null || raw === undefined ? "missing_value" : "non_finite_or_non_numeric" };
    }
    if (raw < 0 || raw > 1) {
      return { value: null, status: "UNAVAILABLE", missingReason: "out_of_relative_power_range" };
    }
    return { value: raw, status: "PRESENT", missingReason: null };
  }

  function adaptEegBandPayload(payload) {
    const src = isPlainObject(payload) ? payload : {};
    const rawBand = nonEmptyString(src.band);
    const bandKey = rawBand && Object.prototype.hasOwnProperty.call(EEG_BANDS, rawBand) ? rawBand : null;
    const bandMeta = bandKey ? EEG_BANDS[bandKey] : null;
    const rawUnit = nonEmptyString(src.unit);
    const normUnit = normalizeUnitToken(rawUnit);
    const unitMismatch = normUnit !== null && VALID_EEG_UNITS.indexOf(normUnit) === -1;
    const dataset = nonEmptyString(src.dataset);
    const subject = nonEmptyString(src.subject);
    const condition = nonEmptyString(src.condition);
    const detail = nonEmptyString(src.detail);

    if (unitMismatch) {
      return {
        status: "UNIT_MISMATCH",
        band: bandKey || rawBand,
        bandMeta: bandMeta,
        unit: rawUnit,
        expectedUnit: "relative power (0–1)",
        unitMismatch: true,
        scaleMin: 0,
        scaleMax: 1,
        colorStops: EEG_COLOR_STOPS.slice(),
        zones: [],
        validCount: 0,
        unavailableCount: 0,
        min: null,
        max: null,
        mean: null,
        condition: condition,
        subject: subject,
        dataset: dataset,
        detail: detail || "Incompatible EEG unit; cannot display on fixed [0, 1] relative power scale.",
        boundaryWarning: COORDINATE_FRAMES.eeg.warning,
      };
    }

    if (!bandKey) {
      return {
        status: "UNAVAILABLE",
        band: rawBand,
        bandMeta: null,
        unit: rawUnit || "relative power (0–1)",
        expectedUnit: "relative power (0–1)",
        unitMismatch: false,
        scaleMin: 0,
        scaleMax: 1,
        colorStops: EEG_COLOR_STOPS.slice(),
        zones: [],
        validCount: 0,
        unavailableCount: 0,
        min: null,
        max: null,
        mean: null,
        condition: condition,
        subject: subject,
        dataset: dataset,
        detail: detail || "Unknown or missing EEG band.",
        boundaryWarning: COORDINATE_FRAMES.eeg.warning,
      };
    }

    if (src.available === false) {
      return {
        status: "UNAVAILABLE", valueKind: VALUE_KINDS.UNAVAILABLE,
        band: bandKey, bandMeta: bandMeta, unit: rawUnit, unitMismatch: false,
        scaleMin: 0, scaleMax: 1, colorStops: EEG_COLOR_STOPS.slice(),
        zones: [], validCount: 0, unavailableCount: 0, min: null, max: null, mean: null,
        missingReason: "source_unavailable", condition: condition, subject: subject, dataset: dataset,
        detail: detail || "Source unavailable; values suppressed.", boundaryWarning: COORDINATE_FRAMES.eeg.warning,
      };
    }

    const zones = [];
    const seenZones = new Set();
    const duplicateZones = [];
    if (Array.isArray(src.values)) {
      src.values.forEach(function (entry) {
        if (!isPlainObject(entry)) return;
        const zoneName = nonEmptyString(entry.zone);
        if (!zoneName) return;
        const zoneKey = zoneName.toLowerCase();
        if (seenZones.has(zoneKey)) {
          if (duplicateZones.indexOf(zoneName) === -1) duplicateZones.push(zoneName);
          return;
        }
        seenZones.add(zoneKey);
        const checked = validateRelPower(entry.value);
        zones.push({
          zone: zoneName,
          value: checked.value,
          status: checked.status,
          missingReason: entry.missingReason ? String(entry.missingReason) : checked.missingReason,
        });
      });
    } else if (isPlainObject(src.zone_band_power)) {
      Object.keys(src.zone_band_power).forEach(function (zoneName) {
        const z = src.zone_band_power[zoneName];
        const rawVal = isPlainObject(z) && isPlainObject(z.bands_power_rel)
          ? z.bands_power_rel[bandKey]
          : undefined;
        const checked = validateRelPower(rawVal);
        zones.push({
          zone: zoneName,
          value: checked.value,
          status: checked.status,
          missingReason: checked.missingReason,
        });
      });
    }

    if (duplicateZones.length > 0) {
      return {
        status: "UNAVAILABLE",
        valueKind: VALUE_KINDS.UNAVAILABLE,
        band: bandKey,
        bandMeta: bandMeta,
        unit: rawUnit || null,
        unitDeclared: normUnit !== null,
        expectedUnit: "relative power (0–1)",
        unitMismatch: false,
        duplicateZones: duplicateZones,
        missingReason: "duplicate_zone_labels",
        scaleMin: 0,
        scaleMax: 1,
        colorStops: EEG_COLOR_STOPS.slice(),
        zones: [],
        validCount: 0,
        unavailableCount: 0,
        min: null,
        max: null,
        mean: null,
        condition: condition,
        subject: subject,
        dataset: dataset,
        detail: "Duplicate EEG zone labels detected (" + duplicateZones.join(", ") + "); abstaining rather than binding ambiguously.",
        boundaryWarning: COORDINATE_FRAMES.eeg.warning,
      };
    }

    const validVals = [];
    let unavailableCount = 0;
    zones.forEach(function (z) {
      if (z.status === "PRESENT" && z.value !== null) {
        validVals.push(z.value);
      } else {
        unavailableCount += 1;
      }
    });

    const min = validVals.length ? Math.min.apply(null, validVals) : null;
    const max = validVals.length ? Math.max.apply(null, validVals) : null;
    const mean = validVals.length
      ? validVals.reduce(function (a, b) { return a + b; }, 0) / validVals.length
      : null;

    const status = src.available === false
      ? "UNAVAILABLE"
      : (validVals.length > 0 ? "PRESENT" : "UNAVAILABLE");

    return {
      status: status,
      band: bandKey,
      bandMeta: bandMeta,
      unit: rawUnit || null,
      unitDeclared: normUnit !== null,
      expectedUnit: "relative power (0–1)",
      unitMismatch: false,
      scaleMin: 0,
      scaleMax: 1,
      colorStops: EEG_COLOR_STOPS.slice(),
      zones: zones,
      validCount: validVals.length,
      unavailableCount: unavailableCount,
      min: min,
      max: max,
      mean: mean,
      condition: condition,
      subject: subject,
      dataset: dataset,
      detail: detail,
      boundaryWarning: COORDINATE_FRAMES.eeg.warning,
    };
  }

  function validateConnectomeGraph(graph) {
    if (!isPlainObject(graph)) {
      return { present: false, valid: false, reason: "graph_absent" };
    }
    if (
      !Array.isArray(graph.centroids) ||
      !Array.isArray(graph.labels) ||
      !Array.isArray(graph.edges) ||
      graph.centroids.length === 0 ||
      graph.labels.length !== graph.centroids.length
    ) {
      return { present: true, valid: false, reason: "graph_shape_invalid" };
    }
    const n = graph.centroids.length;
    const centroidsOk = graph.centroids.every(function (p) {
      return Array.isArray(p) && p.length === 3 && p.every(function (c) {
        return typeof c === "number" && Number.isFinite(c);
      });
    });
    if (!centroidsOk) {
      return { present: true, valid: false, reason: "invalid_centroid_coords" };
    }
    const labelsOk = graph.labels.every(function (lbl) {
      return typeof lbl === "string" && lbl.trim().length > 0;
    });
    if (!labelsOk) {
      return { present: true, valid: false, reason: "invalid_parcel_labels" };
    }
    const labelSet = new Set();
    for (let i = 0; i < graph.labels.length; i += 1) {
      const key = graph.labels[i].trim().toLowerCase();
      if (labelSet.has(key)) {
        return { present: true, valid: false, reason: "duplicate_parcel_labels" };
      }
      labelSet.add(key);
    }
    const edgesOk = graph.edges.every(function (e) {
      return (
        isPlainObject(e) &&
        Number.isInteger(e.source) &&
        Number.isInteger(e.target) &&
        e.source >= 0 &&
        e.target >= 0 &&
        e.source < n &&
        e.target < n &&
        typeof e.weight === "number" &&
        Number.isFinite(e.weight) &&
        Math.abs(e.weight) <= 1
      );
    });
    if (!edgesOk) {
      return { present: true, valid: false, reason: "invalid_edge_entry" };
    }
    return { present: true, valid: true, reason: null };
  }

  function adaptConnectomePayload(payload) {
    const src = isPlainObject(payload) ? payload : {};
    const rawUnit = nonEmptyString(src.unit);
    const normUnit = normalizeUnitToken(rawUnit);
    const unitMismatch = normUnit !== null && VALID_CONNECTOME_UNITS.indexOf(normUnit) === -1;
    const rawThresh = finiteOrNull(src.threshold);
    const threshold = rawThresh !== null
      ? Math.max(CONNECTOME_EXPORT_FLOOR, Math.min(1, rawThresh))
      : CONNECTOME_EXPORT_FLOOR;
    const dataset = nonEmptyString(src.dataset);
    const subject = nonEmptyString(src.subject);
    const detail = nonEmptyString(src.detail);
    const selectedLabel = nonEmptyString(
      src.selectedLabel !== undefined
        ? src.selectedLabel
        : (isPlainObject(src.selection) ? src.selection.label : src.label)
    );

    if (!normUnit) {
      return {
        status: "UNAVAILABLE",
        graphValid: false,
        graphReason: "unit_undeclared",
        unit: null,
        expectedUnit: "Pearson r",
        unitMismatch: false,
        exportFloor: CONNECTOME_EXPORT_FLOOR,
        threshold: threshold,
        parcelCount: null,
        totalExportedEdges: null,
        displayedEdgeCount: null,
        positiveCount: null,
        negativeCount: null,
        minWeight: null,
        maxWeight: null,
        selectedParcel: selectedLabel
          ? { label: selectedLabel, index: null, mniCoords: null, incidentEdges: [], status: "UNAVAILABLE" }
          : null,
        dataset: dataset,
        subject: subject,
        detail: detail || "Connectome unit undeclared; abstaining rather than assuming Pearson r.",
        boundaryWarning: COORDINATE_FRAMES.connectome.warning,
      };
    }

    if (unitMismatch) {
      return {
        status: "UNIT_MISMATCH",
        graphValid: false,
        graphReason: "unit_mismatch",
        unit: rawUnit,
        expectedUnit: "Pearson r",
        unitMismatch: true,
        exportFloor: CONNECTOME_EXPORT_FLOOR,
        threshold: threshold,
        parcelCount: null,
        totalExportedEdges: null,
        displayedEdgeCount: null,
        positiveCount: null,
        negativeCount: null,
        minWeight: null,
        maxWeight: null,
        selectedParcel: selectedLabel
          ? { label: selectedLabel, index: null, mniCoords: null, incidentEdges: [], status: "UNAVAILABLE" }
          : null,
        dataset: dataset,
        subject: subject,
        detail: detail || "Incompatible edge unit; expected Pearson r in [-1, 1].",
        boundaryWarning: COORDINATE_FRAMES.connectome.warning,
      };
    }

    const check = validateConnectomeGraph(src.graph);
    if (!check.valid) {
      return {
        status: "UNAVAILABLE",
        graphValid: false,
        graphReason: check.reason,
        unit: rawUnit || null,
        expectedUnit: "Pearson r",
        unitMismatch: false,
        exportFloor: CONNECTOME_EXPORT_FLOOR,
        threshold: threshold,
        parcelCount: null,
        totalExportedEdges: null,
        displayedEdgeCount: null,
        positiveCount: null,
        negativeCount: null,
        minWeight: null,
        maxWeight: null,
        selectedParcel: selectedLabel
          ? { label: selectedLabel, index: null, mniCoords: null, incidentEdges: [], status: "UNAVAILABLE" }
          : null,
        dataset: dataset,
        subject: subject,
        detail: detail,
        boundaryWarning: COORDINATE_FRAMES.connectome.warning,
      };
    }

    const g = src.graph;
    const displayedEdges = g.edges.filter(function (e) {
      return Math.abs(e.weight) >= threshold;
    });
    let positiveCount = 0;
    let negativeCount = 0;
    let minWeight = null;
    let maxWeight = null;
    displayedEdges.forEach(function (e) {
      if (e.weight >= 0) positiveCount += 1;
      else negativeCount += 1;
      if (minWeight === null || e.weight < minWeight) minWeight = e.weight;
      if (maxWeight === null || e.weight > maxWeight) maxWeight = e.weight;
    });

    let selectedParcel = null;
    if (selectedLabel) {
      const idx = g.labels.indexOf(selectedLabel);
      if (idx !== -1) {
        const incident = displayedEdges
          .filter(function (e) { return e.source === idx || e.target === idx; })
          .map(function (e) {
            const other = e.source === idx ? e.target : e.source;
            return {
              partnerLabel: g.labels[other],
              partnerIndex: other,
              weight: e.weight,
              sign: e.weight >= 0 ? "positive" : "negative",
            };
          })
          .sort(function (a, b) {
            const delta = Math.abs(b.weight) - Math.abs(a.weight);
            return delta || (a.partnerLabel < b.partnerLabel ? -1 : a.partnerLabel > b.partnerLabel ? 1 : 0);
          });
        selectedParcel = {
          label: g.labels[idx],
          index: idx,
          mniCoords: g.centroids[idx].slice(),
          incidentEdges: incident,
          status: "PRESENT",
        };
      } else {
        selectedParcel = {
          label: selectedLabel,
          index: null,
          mniCoords: null,
          incidentEdges: [],
          status: "UNAVAILABLE",
        };
      }
    }

    return {
      status: "PRESENT",
      graphValid: true,
      graphReason: null,
      unit: rawUnit || "Pearson r",
      expectedUnit: "Pearson r",
      unitMismatch: false,
      exportFloor: CONNECTOME_EXPORT_FLOOR,
      threshold: threshold,
      parcelCount: g.centroids.length,
      totalExportedEdges: g.edges.length,
      displayedEdgeCount: displayedEdges.length,
      positiveCount: positiveCount,
      negativeCount: negativeCount,
      minWeight: minWeight,
      maxWeight: maxWeight,
      selectedParcel: selectedParcel,
      dataset: dataset,
      subject: subject,
      detail: detail,
      boundaryWarning: COORDINATE_FRAMES.connectome.warning,
    };
  }

  // Numerical zero tolerance is separate from the renderer's |w| > 0.06 glyph cutoff.
  const WINDING_ZERO_TOLERANCE = 1e-8;
  const WINDING_GLYPH_CUTOFF = 0.06;
  function adaptTopologyPayload(payload) {
    const src = isPlainObject(payload) ? payload : {};
    const layers = isPlainObject(src.layers) ? src.layers : {};
    const activeLayers = [];
    if (layers.betti === true) activeLayers.push("winding_rings");
    if (layers.h1 === true) activeLayers.push("h1_birth_pairs");
    if (layers.phase === true) activeLayers.push("phase_arrows");

    const dataset = nonEmptyString(src.dataset);
    const subject = nonEmptyString(src.subject);
    const condition = nonEmptyString(src.condition);
    const detail = nonEmptyString(src.detail);

    if (src.aligned === false || src.available === false) {
      return {
        status: "UNAVAILABLE",
        missingReason: "montage_or_snapshot_unavailable",
        h1BirthPairs: null,
        posWindings: null,
        negWindings: null,
        netWinding: null,
        triangleCount: null,
        ringEligiblePositive: null,
        ringEligibleNegative: null,
        windingZeroTolerance: WINDING_ZERO_TOLERANCE,
        windingGlyphCutoff: WINDING_GLYPH_CUTOFF,
        activeLayers: activeLayers,
        dataset: dataset,
        subject: subject,
        condition: condition,
        detail: detail || "Snapshot unavailable or montage/triangle ordering misaligned; abstaining.",
        boundaryWarning: COORDINATE_FRAMES.topology.warning,
      };
    }

    let h1BirthPairs = null;
    if (Number.isInteger(src.cycles) && src.cycles >= 0) {
      h1BirthPairs = src.cycles;
    } else if (Array.isArray(src.h1_cycles)) {
      h1BirthPairs = src.h1_cycles.length;
    }

    let posWindings = null;
    let negWindings = null;
    let netWinding = null;
    let triangleCount = null;
    let ringEligiblePositive = null, ringEligibleNegative = null;
    const rawWind = isPlainObject(src.defects) && Array.isArray(src.defects.signed_winding)
      ? src.defects.signed_winding
      : null;
    if (rawWind && rawWind.every(function (v) { return typeof v === "number" && Number.isFinite(v); })) {
      posWindings = 0;
      negWindings = 0;
      netWinding = 0;
      ringEligiblePositive = 0;
      ringEligibleNegative = 0;
      rawWind.forEach(function (v) {
        if (v > WINDING_ZERO_TOLERANCE) posWindings += 1;
        else if (v < -WINDING_ZERO_TOLERANCE) negWindings += 1;
        if (v > WINDING_GLYPH_CUTOFF) ringEligiblePositive += 1;
        else if (v < -WINDING_GLYPH_CUTOFF) ringEligibleNegative += 1;
        if (Math.abs(v) > WINDING_ZERO_TOLERANCE) netWinding += v;
      });
      triangleCount = rawWind.length;
    }

    const hasAny = h1BirthPairs !== null || posWindings !== null || negWindings !== null;
    return {
      status: hasAny ? "PRESENT" : "UNAVAILABLE",
      missingReason: hasAny ? null : "no_topology_counts_exported",
      h1BirthPairs: h1BirthPairs,
      posWindings: posWindings,
      negWindings: negWindings,
      netWinding: netWinding,
      triangleCount: triangleCount,
      ringEligiblePositive: ringEligiblePositive,
      ringEligibleNegative: ringEligibleNegative,
      windingZeroTolerance: WINDING_ZERO_TOLERANCE,
      windingGlyphCutoff: WINDING_GLYPH_CUTOFF,
      activeLayers: activeLayers,
      dataset: dataset,
      subject: subject,
      condition: condition,
      detail: detail,
      boundaryWarning: COORDINATE_FRAMES.topology.warning,
    };
  }

  function adaptAnatomySelection(payload) {
    const src = isPlainObject(payload) ? payload : {};
    let part = null;
    if (nonEmptyString(src.id) || nonEmptyString(src.label)) {
      part = src;
    } else if (nonEmptyString(src.selectedId) && Array.isArray(src.parts)) {
      part = src.parts.find(function (p) {
        return isPlainObject(p) && p.id === src.selectedId;
      }) || null;
    }

    const linkedVal = finiteOrNull(src.value);
    const linkedUnit = nonEmptyString(src.unit);
    const hasLinkedMeasurement = linkedVal !== null && linkedUnit !== null;

    return {
      status: part ? "PRESENT" : "UNAVAILABLE",
      id: part ? nonEmptyString(part.id) : nonEmptyString(src.selectedId),
      label: part ? (nonEmptyString(part.label) || nonEmptyString(part.id)) : null,
      category: part ? nonEmptyString(part.category) : null,
      side: part ? nonEmptyString(part.side) : nonEmptyString(src.hemisphere),
      hemisphere: nonEmptyString(src.hemisphere),
      opacity: finiteOrNull(src.opacity),
      attributionUrl: nonEmptyString(src.attributionUrl) || "/static/anatomy/ATTRIBUTION.md",
      value: hasLinkedMeasurement ? linkedVal : null,
      unit: hasLinkedMeasurement ? linkedUnit : "",
      valueStatus: hasLinkedMeasurement ? "PRESENT" : "UNAVAILABLE",
      boundaryWarning: COORDINATE_FRAMES.anatomy.warning,
    };
  }

  function normalizeSurfacesFallback(rawSurfaces) {
    const src = isPlainObject(rawSurfaces) ? rawSurfaces : {};
    return SURFACE_FALLBACK_DEFS.map(function (def) {
      const raw = src[def.key];
      if (!isPlainObject(raw)) {
        return {
          key: def.key,
          label: def.label,
          desc: def.desc,
          status: "UNAVAILABLE",
          value: null,
          unit: "",
          series: [],
          missingReason: "surface_absent",
          provenance: null,
        };
      }
      const value = finiteOrNull(raw.value);
      const series = Array.isArray(raw.series) ? raw.series.map(finiteOrNull) : [];
      const hasFinitePoint = series.some(function (p) { return p !== null; });
      const unavailable =
        raw.status === "UNAVAILABLE" ||
        raw.status === "MISSING" ||
        (value === null && !hasFinitePoint);
      return {
        key: def.key,
        label: def.label,
        desc: def.desc,
        status: unavailable ? "UNAVAILABLE" : (raw.synthetic === true ? "SYNTHETIC" : "PRESENT"),
        value: unavailable ? null : value,
        unit: typeof raw.unit === "string" ? raw.unit : "",
        series: unavailable ? [] : series,
        missingReason: unavailable ? (typeof raw.missingReason === "string" ? raw.missingReason : "no_finite_observation") : null,
        provenance: typeof raw.provenance === "string" ? raw.provenance : null,
      };
    });
  }

  function resolveSurfaces(rawSurfaces) {
    if (globalScope && globalScope.NTSSciVizContracts && typeof globalScope.NTSSciVizContracts.adaptReadOnlyContracts === "function") {
      return globalScope.NTSSciVizContracts.adaptReadOnlyContracts({ surfaces: rawSurfaces }).surfaces;
    }
    if (typeof require === "function") {
      try {
        const c = require("./contracts.js");
        if (c && typeof c.adaptReadOnlyContracts === "function") {
          return c.adaptReadOnlyContracts({ surfaces: rawSurfaces }).surfaces;
        }
      } catch (_err) {
        // Fall through to local normalizer.
      }
    }
    return normalizeSurfacesFallback(rawSurfaces);
  }

  function normalizeProvenance(primary, secondary) {
    const src = isPlainObject(primary) ? primary : {};
    const alt = isPlainObject(secondary) ? secondary : null;
    const schemaVersion = nonEmptyString(src.schemaVersion || src.schema_version);
    const provenanceSha = nonEmptyString(src.provenanceSha || src.provenance_sha256);
    const pipeline = nonEmptyString(src.pipeline);
    const exportedAt = nonEmptyString(src.exportedAt || src.exported_at);
    const preprocessingVersion = nonEmptyString(src.preprocessingVersion || src.preprocessing_version);

    const conflictFields = [];
    if (alt) {
      const altSchema = nonEmptyString(alt.schemaVersion || alt.schema_version);
      const altSha = nonEmptyString(alt.provenanceSha || alt.provenance_sha256);
      const altPrep = nonEmptyString(alt.preprocessingVersion || alt.preprocessing_version);
      if (schemaVersion && altSchema && schemaVersion !== altSchema) {
        conflictFields.push("schema_version");
      }
      if (provenanceSha && altSha && provenanceSha !== altSha) {
        conflictFields.push("provenance_sha256");
      }
      if (preprocessingVersion && altPrep && preprocessingVersion !== altPrep) {
        conflictFields.push("preprocessing_version");
      }
    }

    const effectiveSchema = schemaVersion || (alt ? nonEmptyString(alt.schemaVersion || alt.schema_version) : null);
    const effectiveSha = provenanceSha || (alt ? nonEmptyString(alt.provenanceSha || alt.provenance_sha256) : null);
    const effectivePipeline = pipeline || (alt ? nonEmptyString(alt.pipeline) : null);
    const effectiveExportedAt = exportedAt || (alt ? nonEmptyString(alt.exportedAt || alt.exported_at) : null);
    const effectivePrep = preprocessingVersion || (alt ? nonEmptyString(alt.preprocessingVersion || alt.preprocessing_version) : null);

    const missingFields = [];
    if (!effectiveSchema) missingFields.push("schema_version");
    if (!effectiveSha) missingFields.push("provenance_sha256");
    if (!effectivePipeline) missingFields.push("pipeline");
    if (!effectiveExportedAt) missingFields.push("exported_at");
    if (!effectivePrep) missingFields.push("preprocessing_version");

    const conflict = conflictFields.length > 0;
    const available = Boolean(effectiveSchema || effectiveSha || effectivePipeline || effectiveExportedAt || effectivePrep);
    return {
      available: available,
      status: conflict ? "CONFLICT" : (available ? "PRESENT" : "UNAVAILABLE"),
      conflict: conflict,
      conflictFields: conflictFields,
      schemaVersion: effectiveSchema,
      provenanceSha: effectiveSha,
      pipeline: effectivePipeline,
      exportedAt: effectiveExportedAt,
      preprocessingVersion: effectivePrep,
      missingFields: missingFields,
    };
  }

  function adaptPairedUncertainty(rawUnc, provenance, unit, unitMismatch, blocked, selectionCtx) {
    if (!isPlainObject(rawUnc)) {
      return {
        provided: false,
        valid: false,
        delta: null,
        ciLow: null,
        ciHigh: null,
        intervalLabel: null,
        contrastLabel: null,
        unit: unit || "",
        suppressedReason: null,
      };
    }
    const sel = isPlainObject(selectionCtx) ? selectionCtx : {};
    const baseline = finiteOrNull(rawUnc.baseline);
    const candidate = finiteOrNull(rawUnc.candidate);
    const isPaired = rawUnc.isPaired === true || rawUnc.is_paired === true || (baseline !== null && candidate !== null);
    const rawDelta = finiteOrNull(rawUnc.delta);
    const delta = rawDelta !== null ? rawDelta : (baseline !== null && candidate !== null ? candidate - baseline : null);
    const ciLow = finiteOrNull(rawUnc.ciLow !== undefined ? rawUnc.ciLow : rawUnc.ci_low);
    const ciHigh = finiteOrNull(rawUnc.ciHigh !== undefined ? rawUnc.ciHigh : rawUnc.ci_high);
    const intervalLabel = nonEmptyString(rawUnc.intervalLabel || rawUnc.interval_label);
    const uncUnit = nonEmptyString(rawUnc.unit) || nonEmptyString(unit);
    const baselineUnit = normalizeUnitToken(rawUnc.baselineUnit || rawUnc.baseline_unit);
    const candidateUnit = normalizeUnitToken(rawUnc.candidateUnit || rawUnc.candidate_unit);
    const selUnitNorm = normalizeUnitToken(unit);
    const uncUnitNorm = normalizeUnitToken(rawUnc.unit);
    const baselineSubject = nonEmptyString(rawUnc.baselineSubject || rawUnc.baseline_subject);
    const candidateSubject = nonEmptyString(rawUnc.candidateSubject || rawUnc.candidate_subject);
    const uncSubject = nonEmptyString(rawUnc.subject);
    const selSubject = nonEmptyString(sel.subject);
    const uncMetricId = nonEmptyString(rawUnc.metricId || rawUnc.metric_id);
    const selMetricId = nonEmptyString(sel.metricId);
    const baselineCondition = nonEmptyString(rawUnc.baselineCondition || rawUnc.baseline_condition);
    const candidateCondition = nonEmptyString(rawUnc.candidateCondition || rawUnc.candidate_condition);
    const contrastLabel = baselineCondition && candidateCondition
      ? baselineCondition + " → " + candidateCondition
      : nonEmptyString(rawUnc.contrastLabel || rawUnc.contrast_label);

    const pairedUnitConflict = Boolean(
      (baselineUnit && candidateUnit && baselineUnit !== candidateUnit) ||
      (uncUnitNorm && selUnitNorm && uncUnitNorm !== selUnitNorm)
    );
    const pairedSubjectConflict = Boolean(
      (baselineSubject && candidateSubject && rawUnc.withinSubject !== false && baselineSubject !== candidateSubject) ||
      (uncSubject && selSubject && uncSubject !== selSubject)
    );
    const pairedMetricConflict = Boolean(uncMetricId && selMetricId && uncMetricId !== selMetricId);
    const identicalConditions = Boolean(
      baselineCondition && candidateCondition &&
      baselineCondition.toLowerCase() === candidateCondition.toLowerCase()
    );

    let suppressedReason = null;
    if (blocked) {
      suppressedReason = "identity_or_provenance_blocked";
    } else if (unitMismatch || pairedUnitConflict) {
      suppressedReason = "unit_mismatch";
    } else if (pairedSubjectConflict) {
      suppressedReason = "incompatible_paired_subject";
    } else if (pairedMetricConflict) {
      suppressedReason = "incompatible_paired_metric";
    } else if (identicalConditions) {
      suppressedReason = "identical_paired_conditions";
    } else if (!isPaired) {
      suppressedReason = "not_paired_estimate";
    } else if (delta === null) {
      suppressedReason = "missing_delta";
    } else if (ciLow === null || ciHigh === null) {
      suppressedReason = "missing_interval_bounds";
    } else if (!(ciLow <= delta && delta <= ciHigh)) {
      suppressedReason = "invalid_interval_order";
    } else if (!intervalLabel) {
      suppressedReason = "missing_interval_label";
    } else if (!uncUnit) {
      suppressedReason = "missing_unit";
    } else if (!provenance || provenance.conflict === true) {
      suppressedReason = "provenance_conflict";
    } else if (!provenance.provenanceSha) {
      suppressedReason = "missing_provenance";
    }

    return {
      provided: true,
      valid: suppressedReason === null,
      isPaired: isPaired,
      delta: suppressedReason === null ? delta : null,
      ciLow: suppressedReason === null ? ciLow : null,
      ciHigh: suppressedReason === null ? ciHigh : null,
      intervalLabel: intervalLabel,
      contrastLabel: suppressedReason === null ? contrastLabel : null,
      unit: uncUnit || "",
      suppressedReason: suppressedReason,
    };
  }

  function adaptComparisonSmallMultiples(rawComparisons, activeView, activeFrameId) {
    if (!Array.isArray(rawComparisons) || rawComparisons.length === 0) {
      return {
        present: false,
        comparable: false,
        reason: null,
        warning: null,
        view: activeView || null,
        unit: null,
        scaleMin: null,
        scaleMax: null,
        scaleLabel: null,
        items: [],
      };
    }

    const entries = rawComparisons.filter(isPlainObject);
    if (entries.length === 0) {
      return {
        present: false,
        comparable: false,
        reason: null,
        warning: null,
        view: activeView || null,
        unit: null,
        scaleMin: null,
        scaleMax: null,
        scaleLabel: null,
        items: [],
      };
    }

    const views = new Set();
    const frames = new Set();
    const unitTokens = new Set();
    let anyUndeclaredUnit = false;
    let firstUnitLabel = null;

    entries.forEach(function (entry) {
      const v = nonEmptyString(entry.view) || activeView || "unknown";
      views.add(v);
      const cfRaw = isPlainObject(entry.coordinate_frame || entry.coordinateFrame)
        ? nonEmptyString((entry.coordinate_frame || entry.coordinateFrame).id)
        : nonEmptyString(entry.coordinate_frame || entry.coordinateFrame);
      const defaultFrameId = Object.prototype.hasOwnProperty.call(COORDINATE_FRAMES, v)
        ? COORDINATE_FRAMES[v].id
        : activeFrameId || "unknown";
      frames.add(cfRaw || defaultFrameId);
      const u = nonEmptyString(entry.unit);
      if (u) {
        unitTokens.add(u.toLowerCase());
        if (!firstUnitLabel) firstUnitLabel = u;
      } else {
        anyUndeclaredUnit = true;
      }
    });

    if (views.size > 1 || frames.size > 1) {
      return {
        present: true,
        comparable: false,
        reason: "cross_frame_comparison_unsupported",
        warning: "Cross-frame overlays/comparisons are unsupported; keep separate coordinate frames.",
        view: null,
        unit: null,
        scaleMin: null,
        scaleMax: null,
        scaleLabel: null,
        items: [],
      };
    }

    const sharedView = Array.from(views)[0];
    if (["eeg", "connectome", "topology"].indexOf(sharedView) === -1) {
      return {
        present: true,
        comparable: false,
        reason: "view_comparison_unsupported",
        warning: "Small-multiple comparison is only supported for EEG, connectome, or topology views.",
        view: sharedView,
        unit: null,
        scaleMin: null,
        scaleMax: null,
        scaleLabel: null,
        items: [],
      };
    }

    if (unitTokens.size > 1) {
      return {
        present: true,
        comparable: false,
        reason: "unit_mismatch",
        warning: "Cannot compare entries with mismatched units (" + Array.from(unitTokens).join(" vs ") + ").",
        view: sharedView,
        unit: null,
        scaleMin: null,
        scaleMax: null,
        scaleLabel: null,
        items: [],
      };
    }

    if (sharedView !== "topology" && anyUndeclaredUnit) {
      return {
        present: true,
        comparable: false,
        reason: "unit_undeclared",
        warning: "Cannot place entries with undeclared units on a shared comparison scale.",
        view: sharedView,
        unit: null,
        scaleMin: null,
        scaleMax: null,
        scaleLabel: null,
        items: [],
      };
    }

    let scaleMin = 0;
    let scaleMax = 1;
    let scaleLabel = "";
    const normalized = [];

    if (sharedView === "eeg") {
      scaleMin = 0;
      scaleMax = 1;
      scaleLabel = "Shared fixed scale: 0.00–1.00 " + (firstUnitLabel || "relative power (0–1)");
      entries.forEach(function (entry, idx) {
        const adapted = adaptEegBandPayload(entry);
        normalized.push({
          id: nonEmptyString(entry.id) || ("cmp-" + idx),
          label: nonEmptyString(entry.label) || [entry.condition, entry.band].filter(Boolean).join(" · ") || ("Comparison " + (idx + 1)),
          status: adapted.status,
          condition: adapted.condition,
          band: adapted.band,
          subject: adapted.subject,
          unit: adapted.unit,
          missingReason: adapted.status === "PRESENT" ? null : (adapted.missingReason || "band_or_values_unavailable"),
          zones: adapted.zones,
          mean: adapted.mean,
          detail: adapted.detail,
        });
      });
    } else if (sharedView === "connectome") {
      scaleMin = -1;
      scaleMax = 1;
      scaleLabel = "Shared fixed scale: −1.00 to +1.00 " + (firstUnitLabel || "Pearson r");
      entries.forEach(function (entry, idx) {
        const adapted = adaptConnectomePayload(entry);
        normalized.push({
          id: nonEmptyString(entry.id) || ("cmp-" + idx),
          label: nonEmptyString(entry.label) || entry.subject || ("Comparison " + (idx + 1)),
          status: adapted.status,
          subject: adapted.subject,
          unit: adapted.unit,
          threshold: adapted.threshold,
          displayedEdgeCount: adapted.displayedEdgeCount,
          positiveCount: adapted.positiveCount,
          negativeCount: adapted.negativeCount,
          minWeight: adapted.minWeight,
          maxWeight: adapted.maxWeight,
          missingReason: adapted.status === "PRESENT" ? null : (adapted.graphReason || "graph_unavailable"),
          detail: adapted.detail,
        });
      });
    } else {
      let maxCycles = 1;
      entries.forEach(function (entry, idx) {
        const adapted = adaptTopologyPayload(entry);
        if (typeof adapted.h1BirthPairs === "number" && adapted.h1BirthPairs > maxCycles) {
          maxCycles = adapted.h1BirthPairs;
        }
        normalized.push({
          id: nonEmptyString(entry.id) || ("cmp-" + idx),
          label: nonEmptyString(entry.label) || [entry.condition, entry.subject].filter(Boolean).join(" · ") || ("Comparison " + (idx + 1)),
          status: adapted.status,
          condition: adapted.condition,
          subject: adapted.subject,
          h1BirthPairs: adapted.h1BirthPairs,
          posWindings: adapted.posWindings,
          negWindings: adapted.negWindings,
          netWinding: adapted.netWinding,
          missingReason: adapted.missingReason,
          detail: adapted.detail,
        });
      });
      scaleMin = 0;
      scaleMax = maxCycles;
      scaleLabel = "Shared fixed scale: 0–" + maxCycles + " H1 birth pairs";
    }

    return {
      present: true,
      comparable: true,
      reason: null,
      warning: null,
      view: sharedView,
      unit: firstUnitLabel || (sharedView === "topology" ? "birth pairs" : null),
      scaleMin: scaleMin,
      scaleMax: scaleMax,
      scaleLabel: scaleLabel,
      items: normalized,
    };
  }

  function adaptPostMessageEnvelope(env) {
    const frame = env.frame;
    const type = env.type;
    const reqId = finiteIntOrNull(
      env.requestId !== undefined
        ? env.requestId
        : (isPlainObject(env.state) ? env.state.requestId : null)
    );
    if (frame === "anatomy" && type === "selected") {
      return {
        view: "anatomy",
        dataMode: "unknown",
        requestId: reqId,
        source: nonEmptyString(env.source) || "reference_glb_anatomy",
        parcelCleared: !env.id && !env.label,
        anatomy: { id: env.id || null, label: env.label || env.id || null, category: env.category || null, side: env.side || null },
        provenance: env.provenance || null,
      };
    }
    if (frame === "graph" && type === "selection") {
      const isCleared = env.index === null || env.label === "";
      return {
        view: "connectome",
        dataMode: "unknown",
        requestId: reqId,
        dataset: "ds006644",
        source: nonEmptyString(env.source) || "ds006644",
        subject: env.subject || null,
        recording: env.recording || env.recording_id || null,
        preprocessingVersion: env.preprocessing_version || null,
        threshold: env.threshold,
        parcelCleared: isCleared,
        connectome: {
          selectedLabel: isCleared ? null : (nonEmptyString(env.label) || null),
          selectedIndex: Number.isInteger(env.index) ? env.index : null,
          subject: env.subject || null,
          graph: env.graph || null,
          threshold: env.threshold,
          detail: env.detail || null,
          unit: env.unit || null,
        },
        provenance: env.provenance || null,
      };
    }
    if (frame === "graph" && type === "state") {
      const st = isPlainObject(env.state) ? env.state : {};
      return {
        view: "connectome",
        dataMode: "unknown",
        requestId: reqId,
        dataset: "ds006644",
        source: nonEmptyString(env.source) || "ds006644",
        subject: st.subject || null,
        threshold: st.threshold,
        connectome: {
          subject: st.subject || null,
          threshold: st.threshold,
          graph: env.graph || null,
          available: env.available,
          parcels: Array.isArray(env.parcels) ? env.parcels : null,
          detail: env.detail || null,
          unit: env.unit || null,
        },
        provenance: env.provenance || null,
      };
    }
    if (frame === "data" && type === "state") {
      const st = isPlainObject(env.state) ? env.state : {};
      const view = nonEmptyString(st.view) || "eeg";
      if (view === "topology") {
        return {
          view: "topology",
          dataMode: "unknown",
          requestId: reqId,
          dataset: "ds005620",
          source: nonEmptyString(env.source) || "ds005620",
          subject: st.subject || null,
          recording: env.recording || env.recording_id || null,
          condition: st.condition || null,
          preprocessingVersion: env.preprocessing_version || null,
          topology: {
            dataset: "ds005620",
            subject: st.subject || null,
            condition: st.condition || null,
            cycles: env.cycles,
            layers: st.layers,
            available: env.available,
            detail: env.detail || null,
            defects: env.defects || null,
          },
          provenance: env.provenance || null,
        };
      }
      if (view === "mapper") {
        return {
          view: "mapper",
          dataMode: "unknown",
          requestId: reqId,
          source: nonEmptyString(env.source) || "ds005620",
          detail: env.detail || null,
          provenance: env.provenance || null,
        };
      }
      return {
        view: "eeg",
        dataMode: "unknown",
        requestId: reqId,
        dataset: "ds005620",
        source: nonEmptyString(env.source) || "ds005620",
        subject: st.subject || null,
        recording: env.recording || env.recording_id || null,
        condition: st.condition || null,
        preprocessingVersion: env.preprocessing_version || null,
        band: st.band || null,
        eeg: {
          dataset: "ds005620",
          subject: st.subject || null,
          condition: st.condition || null,
          band: st.band || null,
          values: env.values,
          available: env.available,
          detail: env.detail || null,
          unit: env.unit || null,
        },
        provenance: env.provenance || null,
      };
    }
    return {};
  }

  /**
   * Canonical adapter for both PR #704/#705 postMessage envelopes and direct
   * inspector payloads. Never fabricates missing values or provenance.
   */
  function adaptAtlasSelectionEvent(rawInput) {
    const isClear = rawInput === null || rawInput === undefined || (isPlainObject(rawInput) && rawInput.clear === true);
    if (isClear) {
      return {
        standing: STANDING,
        scientificPass: SCIENTIFIC_PASS,
        asankhataFirewallIntact: ASANKHATA_FIREWALL_INTACT,
        diagnosticFloatOnly: DIAGNOSTIC_FLOAT_ONLY,
        cleared: true,
        view: "anatomy",
        dataOrigin: classifyDataOrigin("unavailable"),
        identityStatus: "UNAVAILABLE",
        identityWarning: null,
        context: {
          dataset: null,
          source: null,
          subject: null,
          recording: null,
          condition: null,
          metricId: null,
          metricLabel: null,
          preprocessingVersion: null,
        },
        requestId: null,
        selectedEntity: {
          kind: "none",
          label: "No active selection",
          value: null,
          unit: "",
          valueKind: VALUE_KINDS.UNAVAILABLE,
          valueStatus: "UNAVAILABLE",
          missingReason: "selection_cleared",
        },
        coordinateFrame: {
          id: "none",
          label: "UNAVAILABLE",
          warning: "No active coordinate frame. Selection was cleared.",
        },
        provenance: normalizeProvenance(null, null),
        uncertainty: adaptPairedUncertainty(null, null, "", false, true),
        comparisons: adaptComparisonSmallMultiples(null, null, null),
        limitations: GLOBAL_BOUNDARIES.slice(),
        eegSummary: null,
        connectomeSummary: null,
        topologySummary: null,
        anatomySummary: null,
        surfaces: resolveSurfaces(null),
      };
    }

    const src = isPlainObject(rawInput)
      ? (rawInput.namespace === ATLAS_NAMESPACE ? adaptPostMessageEnvelope(rawInput) : rawInput)
      : {};

    const rawView = nonEmptyString(src.view);
    const view = rawView && Object.prototype.hasOwnProperty.call(COORDINATE_FRAMES, rawView)
      ? rawView
      : "anatomy";
    const baseFrame = COORDINATE_FRAMES[view];
    const explicitFrame = isPlainObject(src.coordinateFrame || src.coordinate_frame)
      ? (src.coordinateFrame || src.coordinate_frame)
      : null;
    const explicitFrameStr = nonEmptyString(src.coordinateFrame || src.coordinate_frame);
    let coordinateFrame = explicitFrame
      ? {
          id: nonEmptyString(explicitFrame.id) || baseFrame.id,
          label: nonEmptyString(explicitFrame.label) || baseFrame.label,
          warning: baseFrame.warning,
        }
      : (explicitFrameStr
          ? { id: explicitFrameStr, label: explicitFrameStr, warning: baseFrame.warning }
          : baseFrame);
    if (view === "connectome") {
      const declared = src.connectome && src.connectome.graph && src.connectome.graph.coordinate_frame;
      coordinateFrame = { ...coordinateFrame,
        label: declared === "MNI152NLin6Asym_mm"
          ? "Declared MNI152NLin6Asym (mm) · atlas correspondence unverified"
          : "Atlas centroid frame unverified (legacy or missing declaration)" };
    }

    const dataOrigin = classifyDataOrigin(src.dataMode || src.data_mode);
    const nestedObj = (view === "eeg" && isPlainObject(src.eeg))
      ? src.eeg
      : (view === "connectome" && isPlainObject(src.connectome))
        ? src.connectome
        : (view === "topology" && isPlainObject(src.topology))
          ? src.topology
          : (view === "anatomy" && isPlainObject(src.anatomy))
            ? src.anatomy
            : null;
    const provenance = normalizeProvenance(
      src.provenance,
      src.secondaryProvenance || (nestedObj ? nestedObj.provenance : null)
    );
    const surfaces = resolveSurfaces(src.surfaces);

    const outerSubject = nonEmptyString(src.subject);
    const nestedSubject = nestedObj ? nonEmptyString(nestedObj.subject) : null;
    const outerDataset = nonEmptyString(src.dataset);
    const nestedDataset = nestedObj ? nonEmptyString(nestedObj.dataset) : null;
    const outerCondition = nonEmptyString(src.condition);
    const nestedCondition = nestedObj ? nonEmptyString(nestedObj.condition) : null;
    const aliasValues = (obj, keys, frame = false) => obj ? keys.map(key => {
      const value = obj[key];
      return frame && isPlainObject(value) ? nonEmptyString(value.id) : nonEmptyString(value);
    }).filter(Boolean) : [];
    const recordingKeys = ["recording_id", "recordingId", "recording"];
    const frameKeys = ["coordinateFrame", "coordinate_frame"];
    const recordingId = obj => aliasValues(obj, recordingKeys)[0] || null;
    const outerRecording = recordingId(src);
    const nestedRecording = recordingId(nestedObj);
    const recordingAliasConflict = new Set([...aliasValues(src, recordingKeys), ...aliasValues(nestedObj, recordingKeys)]).size > 1;
    const metricConflict = new Set([...aliasValues(src, ["metricId", "metric_id"]), ...aliasValues(nestedObj, ["metricId", "metric_id"])]).size > 1;
    const prepValues = [...aliasValues(src, ["preprocessingVersion", "preprocessing_version"]),
      ...aliasValues(nestedObj, ["preprocessingVersion", "preprocessing_version"])];
    if (provenance.preprocessingVersion) prepValues.push(provenance.preprocessingVersion);
    const prepConflict = new Set(prepValues).size > 1;
    const frameConflict = [...aliasValues(src, frameKeys, true), ...aliasValues(nestedObj, frameKeys, true)]
      .some(id => id !== baseFrame.id);
    let identityStatus = "VERIFIED";
    let identityWarning = null;
    if (src.identityVerified === false || src.identity_verified === false ||
        nestedObj?.identityVerified === false || nestedObj?.identity_verified === false) {
      identityStatus = "UNVERIFIED";
      identityWarning = "Selection identity is explicitly marked unverified; scalar values and uncertainty suppressed.";
    } else if (outerDataset && nestedDataset && outerDataset !== nestedDataset) {
      identityStatus = "CONFLICT";
      identityWarning = "Dataset mismatch between outer context and payload; values suppressed.";
    } else if (outerSubject && nestedSubject && outerSubject !== nestedSubject) {
      identityStatus = "CONFLICT";
      identityWarning = "Subject mismatch between outer context (" + outerSubject + ") and payload (" + nestedSubject + ").";
    } else if (outerCondition && nestedCondition && outerCondition !== nestedCondition) {
      identityStatus = "CONFLICT";
      identityWarning = "Condition mismatch between outer context (" + outerCondition + ") and payload (" + nestedCondition + ").";
    } else if (recordingAliasConflict || metricConflict || prepConflict) {
      identityStatus = "CONFLICT";
      identityWarning = "Conflicting selection metadata (" + [
        recordingAliasConflict && "recording_id", metricConflict && "metric_id",
        prepConflict && "preprocessing_version"
      ].filter(Boolean).join(", ") + "); values suppressed.";
    }
    const identityBlocked = identityStatus !== "VERIFIED" || frameConflict;

    const eegSummary = view === "eeg"
      ? adaptEegBandPayload(
          Object.assign(
            {
              dataset: src.dataset,
              subject: src.subject,
              condition: src.condition,
              band: src.band,
            },
            isPlainObject(src.eeg) ? src.eeg : {}
          )
        )
      : null;

    const connectomeSummary = view === "connectome"
      ? adaptConnectomePayload(
          Object.assign(
            {
              dataset: src.dataset,
              subject: src.subject,
              threshold: src.threshold,
              selectedLabel: isPlainObject(src.selection) ? src.selection.label : undefined,
            },
            isPlainObject(src.connectome) ? src.connectome : {},
            src.parcelCleared === true ? { selectedLabel: null, selection: null, label: null } : {}
          )
        )
      : null;

    const topologySummary = view === "topology"
      ? adaptTopologyPayload(
          Object.assign(
            {
              dataset: src.dataset,
              subject: src.subject,
              condition: src.condition,
            },
            isPlainObject(src.topology) ? src.topology : {}
          )
        )
      : null;

    const anatomySummary = view === "anatomy"
      ? adaptAnatomySelection(isPlainObject(src.anatomy) ? src.anatomy : {})
      : null;

    const explicitValueKind = src.valueKind !== undefined
      ? src.valueKind
      : (src.value_kind !== undefined ? src.value_kind : (nestedObj ? (nestedObj.valueKind || nestedObj.value_kind) : undefined));

    let selectedEntity = {
      kind: view,
      label: "None selected",
      value: null,
      unit: "",
      valueKind: VALUE_KINDS.UNAVAILABLE,
      valueStatus: "UNAVAILABLE",
      missingReason: "no_selection_or_measurement",
    };

    if (view === "anatomy" && anatomySummary) {
      selectedEntity = {
        kind: "structure",
        label: anatomySummary.label || "No structure selected",
        category: anatomySummary.category,
        side: anatomySummary.side,
        value: anatomySummary.value,
        unit: anatomySummary.unit,
        valueKind: anatomySummary.valueStatus === "PRESENT"
          ? normalizeValueKind(explicitValueKind, VALUE_KINDS.DERIVED)
          : (anatomySummary.status === "PRESENT" ? VALUE_KINDS.REFERENCE_GEOMETRY : VALUE_KINDS.UNAVAILABLE),
        valueStatus: anatomySummary.valueStatus,
        missingReason: anatomySummary.valueStatus === "PRESENT" ? null : "reference_geometry_only_no_scalar_attached",
      };
    } else if (view === "eeg" && eegSummary) {
      selectedEntity = {
        kind: "eeg_band",
        label: eegSummary.bandMeta
          ? eegSummary.bandMeta.label + " (" + eegSummary.bandMeta.rangeHz + ")"
          : (eegSummary.band || "Unselected band"),
        value: eegSummary.unitMismatch ? null : eegSummary.mean,
        unit: eegSummary.unit,
        valueKind: eegSummary.status === "PRESENT"
          ? normalizeValueKind(explicitValueKind, VALUE_KINDS.DERIVED)
          : VALUE_KINDS.UNAVAILABLE,
        valueStatus: eegSummary.status,
        missingReason: eegSummary.status === "PRESENT"
          ? null
          : (eegSummary.unitMismatch ? "unit_mismatch" : (eegSummary.missingReason || "no_valid_zone_power")),
      };
    } else if (view === "connectome" && connectomeSummary) {
      const p = src.parcelCleared === true ? null : connectomeSummary.selectedParcel;
      const hasVal = connectomeSummary.status === "PRESENT" && p && p.incidentEdges.length > 0;
      selectedEntity = {
        kind: "parcel",
        label: src.parcelCleared ? "No parcel selected" : (p ? p.label : (connectomeSummary.subject || "Connectome graph")),
        valueLabel: hasVal ? "Strongest displayed incident edge · " + p.incidentEdges[0].partnerLabel +
          (p.incidentEdges.filter(e => Math.abs(e.weight) === Math.abs(p.incidentEdges[0].weight)).length > 1
            ? " (equal-magnitude tie; label-order tie-break)" : "") : null,
        mniCoords: p ? p.mniCoords : null,
        value: hasVal ? p.incidentEdges[0].weight : null,
        unit: connectomeSummary.unit,
        valueKind: hasVal
          ? normalizeValueKind(explicitValueKind, VALUE_KINDS.DERIVED)
          : VALUE_KINDS.UNAVAILABLE,
        valueStatus: connectomeSummary.unitMismatch
          ? "UNIT_MISMATCH"
          : (hasVal ? "PRESENT" : "UNAVAILABLE"),
        missingReason: connectomeSummary.unitMismatch
          ? "unit_mismatch"
          : (hasVal
              ? null
              : (src.parcelCleared
                  ? "parcel_selection_cleared"
                  : (connectomeSummary.graphReason === "unit_undeclared"
                      ? "unit_undeclared"
                      : (connectomeSummary.graphReason === "duplicate_parcel_labels"
                          ? "duplicate_parcel_labels"
                          : (p ? "no_displayed_incident_edges" : "parcel_not_selected_or_graph_absent"))))),
      };
    } else if (view === "topology" && topologySummary) {
      selectedEntity = {
        kind: "topology",
        label: "Sensor winding & H1 birth pairs",
        valueLabel: "H1 count covers all exported pairs (up to 24 drawn). " +
          (topologySummary.ringEligiblePositive === null ? "Ring eligibility unavailable." :
            "Ring-eligible windings (|w| > " + WINDING_GLYPH_CUTOFF + "): +" +
            topologySummary.ringEligiblePositive + " / −" + topologySummary.ringEligibleNegative + "."),
        value: topologySummary.h1BirthPairs,
        unit: topologySummary.h1BirthPairs !== null ? "birth pairs" : "",
        valueKind: topologySummary.status === "PRESENT"
          ? normalizeValueKind(explicitValueKind, VALUE_KINDS.DERIVED)
          : VALUE_KINDS.UNAVAILABLE,
        valueStatus: topologySummary.h1BirthPairs === null ? "UNAVAILABLE" : "PRESENT",
        missingReason: topologySummary.h1BirthPairs === null ? "h1_birth_pairs_unavailable" : null,
      };
    } else if (view === "mapper") {
      selectedEntity = {
        kind: "mapper",
        label: "Feature-space Mapper graph",
        value: null,
        unit: "",
        valueKind: VALUE_KINDS.UNAVAILABLE,
        valueStatus: "UNAVAILABLE",
        missingReason: "non_spatial_layout_no_coordinate_value",
      };
    }

    if (provenance.conflict) {
      selectedEntity.value = null;
      selectedEntity.valueKind = VALUE_KINDS.UNAVAILABLE;
      selectedEntity.valueStatus = "PROVENANCE_CONFLICT";
      selectedEntity.missingReason = "conflicting_provenance:" + provenance.conflictFields.join(",");
    } else if (frameConflict) {
      selectedEntity.value = null;
      selectedEntity.valueKind = VALUE_KINDS.UNAVAILABLE;
      selectedEntity.valueStatus = "COORDINATE_FRAME_CONFLICT";
      selectedEntity.missingReason = "coordinate_frame_conflict";
    } else if (identityBlocked) {
      selectedEntity.value = null;
      selectedEntity.valueKind = VALUE_KINDS.UNAVAILABLE;
      selectedEntity.valueStatus = "UNAVAILABLE";
      selectedEntity.missingReason = identityStatus === "CONFLICT"
        ? "identity_conflict:" + [
            outerDataset && nestedDataset && outerDataset !== nestedDataset && "dataset",
            outerSubject && nestedSubject && outerSubject !== nestedSubject && "subject",
            outerCondition && nestedCondition && outerCondition !== nestedCondition && "condition",
            recordingAliasConflict && "recording_id", metricConflict && "metric_id",
            prepConflict && "preprocessing_version"
          ].filter(Boolean).join(",")
        : "identity_unverified";
    }

    const resolvedDataset = nonEmptyString(src.dataset)
      || (eegSummary && eegSummary.dataset)
      || (connectomeSummary && connectomeSummary.dataset)
      || (topologySummary && topologySummary.dataset)
      || null;
    const resolvedSubject = nonEmptyString(src.subject)
      || (eegSummary && eegSummary.subject)
      || (connectomeSummary && connectomeSummary.subject)
      || (topologySummary && topologySummary.subject)
      || null;
    const resolvedMetricId = nonEmptyString(src.metricId || src.metric_id)
      || (nestedObj ? nonEmptyString(nestedObj.metricId || nestedObj.metric_id) : null)
      || null;
    const resolvedSource = nonEmptyString(src.source)
      || (isPlainObject(src.provenance) ? nonEmptyString(src.provenance.source) : null)
      || resolvedDataset
      || null;
    const resolvedRequestId = finiteIntOrNull(
      src.requestId !== undefined
        ? src.requestId
        : (isPlainObject(src.state) ? src.state.requestId : null)
    );

    const uncertainty = adaptPairedUncertainty(
      src.uncertainty,
      provenance,
      selectedEntity.unit,
      selectedEntity.valueStatus === "UNIT_MISMATCH",
      provenance.conflict || identityBlocked,
      { subject: resolvedSubject, metricId: resolvedMetricId }
    );
    const comparisons = adaptComparisonSmallMultiples(identityBlocked || provenance.conflict ? null : src.comparisons, view, coordinateFrame.id);

    const limitations = [coordinateFrame.warning];
    GLOBAL_BOUNDARIES.forEach(function (b) {
      if (limitations.indexOf(b) === -1) limitations.push(b);
    });
    if (provenance.conflict) {
      limitations.push("PROVENANCE CONFLICT: " + provenance.conflictFields.join(", ") + " disagree; value and uncertainty suppressed.");
    }
    if (identityWarning) {
      limitations.push(identityWarning);
    }
    if (frameConflict) limitations.push("Coordinate frame is incompatible with this view; values and uncertainty suppressed.");
    if (dataOrigin.isSynthetic) {
      limitations.push("ACTIVE DATA ORIGIN: SYNTHETIC FIXTURE (preview/development only, not real measurements).");
    } else if (dataOrigin.code === "UNKNOWN") {
      limitations.push("Data origin is UNKNOWN; do not interpret as verified artifact-backed or live data.");
    }

    return {
      standing: STANDING,
      scientificPass: SCIENTIFIC_PASS,
      asankhataFirewallIntact: ASANKHATA_FIREWALL_INTACT,
      diagnosticFloatOnly: DIAGNOSTIC_FLOAT_ONLY,
      cleared: false,
      requestId: resolvedRequestId,
      view: view,
      dataOrigin: dataOrigin,
      identityStatus: identityStatus,
      identityWarning: identityWarning,
      context: {
        dataset: resolvedDataset,
        source: resolvedSource,
        subject: resolvedSubject,
        recording: outerRecording || nestedRecording || null,
        condition: nonEmptyString(src.condition)
          || (eegSummary && eegSummary.condition)
          || (topologySummary && topologySummary.condition)
          || null,
        metricId: resolvedMetricId,
        metricLabel: nonEmptyString(src.metricLabel || src.metric_label)
          || (nestedObj ? nonEmptyString(nestedObj.metricLabel || nestedObj.metric_label) : null)
          || null,
        preprocessingVersion: nonEmptyString(src.preprocessingVersion || src.preprocessing_version)
          || provenance.preprocessingVersion
          || null,
      },
      selectedEntity: selectedEntity,
      coordinateFrame: frameConflict ? { ...coordinateFrame, status: "CONFLICT" } : coordinateFrame,
      provenance: provenance,
      uncertainty: uncertainty,
      comparisons: comparisons,
      limitations: limitations,
      eegSummary: identityBlocked || provenance.conflict ? null : eegSummary,
      connectomeSummary: identityBlocked || provenance.conflict ? null : connectomeSummary,
      topologySummary: identityBlocked || provenance.conflict ? null : topologySummary,
      anatomySummary: identityBlocked || provenance.conflict ? null : anatomySummary,
      surfaces: identityBlocked || provenance.conflict ? resolveSurfaces(null) : surfaces,
    };
  }

  const ATLAS_SYNTHETIC_FIXTURES = Object.freeze({
    anatomy: Object.freeze({
      view: "anatomy",
      dataMode: "synthetic_fixture",
      value_kind: "reference_geometry",
      metric_id: "reference_glb_mesh",
      dataset: "reference_glb_synthetic_preview",
      source: "reference_glb_synthetic_preview",
      subject: null,
      recording_id: null,
      condition: null,
      preprocessing_version: "ref-glb-v1",
      anatomy: {
        id: "hippocampus_l",
        label: "Hippocampus (Left)",
        category: "subcortical_limbic",
        side: "left",
        hemisphere: "left",
        opacity: 0.95,
        attributionUrl: "/static/anatomy/ATTRIBUTION.md",
      },
      provenance: {
        schema_version: "NTS.AtlasInspector.SyntheticFixture.v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000anatfix1",
        pipeline: "reference_glb_preview",
        exported_at: "2026-12-31T00:00:00Z",
      },
      surfaces: {
        N: { value: 0.42, unit: "a.u.", series: [0.31, 0.35, 0.44, 0.41, 0.42], synthetic: true, provenance: "synthetic_fixture" },
        F: { value: 0.28, unit: "norm", series: [0.22, 0.25, 0.29, 0.27, 0.28], synthetic: true, provenance: "synthetic_fixture" },
        A: { value: 1.34, unit: "d'", series: [1.18, 1.24, 1.31, 1.29, 1.34], synthetic: true, provenance: "synthetic_fixture" },
        C: { status: "MISSING", missingReason: "confidence_probe_not_collected" },
        R: { status: "UNAVAILABLE", missingReason: "report_marker_clock_skew" },
        P: { value: 0.67, unit: "acc", series: [0.60, 0.63, 0.66, 0.65, 0.67], synthetic: true, provenance: "synthetic_fixture" },
      },
    }),
    eeg: Object.freeze({
      view: "eeg",
      dataMode: "synthetic_fixture",
      value_kind: "derived",
      metric_id: "scalp_zone_rel_band_power",
      metric_label: "Relative scalp-zone band power",
      dataset: "ds005620_synthetic_fixture",
      source: "ds005620_synthetic_fixture",
      subject: "sub-SYN01",
      recording_id: "rec-SYN01-awake",
      condition: "awake",
      preprocessing_version: "synthetic-eeg-v1",
      band: "alpha",
      eeg: {
        band: "alpha",
        unit: "relative power (0–1)",
        values: [
          { zone: "frontal", value: 0.21 },
          { zone: "central", value: 0.34 },
          { zone: "parietal", value: 0.58 },
          { zone: "occipital", value: 0.72 },
          { zone: "temporal", value: null, missingReason: "channel_group_rejected" },
        ],
        detail: "Synthetic scalp-zone fixture on fixed [0, 1] relative power scale (not real EEG or source localization).",
      },
      comparisons: [
        {
          id: "awake_alpha",
          label: "Awake · Alpha (Synthetic)",
          view: "eeg",
          condition: "awake",
          band: "alpha",
          subject: "sub-SYN01",
          unit: "relative power (0–1)",
          values: [
            { zone: "frontal", value: 0.21 },
            { zone: "central", value: 0.34 },
            { zone: "parietal", value: 0.58 },
            { zone: "occipital", value: 0.72 },
          ],
        },
        {
          id: "sedated_alpha",
          label: "Sedated · Alpha (Synthetic)",
          view: "eeg",
          condition: "sedated",
          band: "alpha",
          subject: "sub-SYN01",
          unit: "relative power (0–1)",
          values: [
            { zone: "frontal", value: 0.49 },
            { zone: "central", value: 0.39 },
            { zone: "parietal", value: 0.28 },
            { zone: "occipital", value: 0.22 },
          ],
        },
        {
          id: "sedated_beta_missing",
          label: "Sedated · Beta (Missing Band)",
          view: "eeg",
          condition: "sedated",
          band: "beta",
          subject: "sub-SYN01",
          unit: "relative power (0–1)",
          available: false,
          values: [],
          detail: "Intentionally missing band fixture (never zero-filled).",
        },
      ],
      provenance: {
        schema_version: "NTS.AtlasInspector.SyntheticFixture.v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000eegfix01",
        pipeline: "synthetic_fixture_generator",
        exported_at: "2026-12-31T00:00:00Z",
      },
      surfaces: {
        N: { value: 0.58, unit: "rel", series: [0.49, 0.52, 0.55, 0.57, 0.58], synthetic: true, provenance: "synthetic_fixture" },
        F: { value: 0.24, unit: "norm", series: [0.20, 0.21, 0.23, 0.24, 0.24], synthetic: true, provenance: "synthetic_fixture" },
        A: { status: "UNAVAILABLE", missingReason: "not_in_eeg_band_export" },
        C: { status: "MISSING", missingReason: "confidence_probe_not_collected" },
        R: { status: "UNAVAILABLE", missingReason: "report_marker_clock_skew" },
        P: { status: "UNAVAILABLE", missingReason: "passive_window_no_action_probe" },
      },
    }),
    connectome: Object.freeze({
      view: "connectome",
      dataMode: "synthetic_fixture",
      value_kind: "derived",
      metric_id: "schaefer100_pearson_r",
      metric_label: "Thresholded Pearson r",
      dataset: "ds006644_synthetic_fixture",
      source: "ds006644_synthetic_fixture",
      subject: "sub-SYN02",
      recording_id: "rec-SYN02-rest",
      condition: "rest",
      preprocessing_version: "synthetic-fc-v1",
      threshold: 0.35,
      connectome: {
        unit: "Pearson r",
        threshold: 0.35,
        selectedLabel: "LH_Default_PFC_1",
        graph: {
          centroids: [
            [-8, 52, 18],
            [-4, -52, 26],
            [-46, -64, 30],
            [42, 24, 34],
          ],
          labels: [
            "LH_Default_PFC_1",
            "LH_Default_PCC_1",
            "LH_Default_pCun_1",
            "RH_Cont_PFCl_1",
          ],
          edges: [
            { source: 0, target: 1, weight: 0.68 },
            { source: 0, target: 2, weight: 0.44 },
            { source: 0, target: 3, weight: -0.52 },
            { source: 1, target: 2, weight: 0.77 },
            { source: 1, target: 3, weight: -0.31 },
          ],
        },
        detail: "Synthetic Schaefer-like centroids and signed Pearson r edges (not anatomical tracts).",
      },
      provenance: {
        schema_version: "NTS.AtlasInspector.SyntheticFixture.v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000connfix1",
        pipeline: "synthetic_fixture_generator",
        exported_at: "2026-12-31T00:00:00Z",
      },
    }),
    topology: Object.freeze({
      view: "topology",
      dataMode: "synthetic_fixture",
      value_kind: "derived",
      metric_id: "sensor_h1_winding_summary",
      metric_label: "H1 birth pairs & signed winding",
      dataset: "ds005620_synthetic_fixture",
      source: "ds005620_synthetic_fixture",
      subject: "sub-SYN01",
      recording_id: "rec-SYN01-sedated",
      condition: "sedated",
      preprocessing_version: "synthetic-topo-v1",
      topology: {
        available: true,
        aligned: true,
        cycles: 4,
        layers: { betti: true, h1: true, phase: false },
        defects: { signed_winding: [1, -1, 0, 1, 0, -1, 1] },
        detail: "Synthetic winding defects and H1 birth-cell electrode pairs (display glyphs only).",
      },
      provenance: {
        schema_version: "NTS.AtlasInspector.SyntheticFixture.v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000topofix1",
        pipeline: "synthetic_fixture_generator",
        exported_at: "2026-12-31T00:00:00Z",
      },
    }),
    long_parcel_connectome: Object.freeze({
      view: "connectome",
      dataMode: "synthetic_fixture",
      value_kind: "derived",
      metric_id: "schaefer100_pearson_r",
      metric_label: "Thresholded Pearson r",
      dataset: "ds006644_synthetic_fixture",
      source: "ds006644_synthetic_fixture",
      subject: "sub-SYN02_LongCohortIdentifier",
      recording_id: "rec-SYN02-rest-run01",
      condition: "rest",
      preprocessing_version: "synthetic-fc-v1",
      threshold: 0.3,
      connectome: {
        unit: "Pearson r",
        threshold: 0.3,
        selectedLabel: "17Networks_LH_DefaultA_PFCm_1",
        graph: {
          centroids: [
            [-8, 52, 18],
            [-4, -52, 26],
            [-46, -64, 30],
            [42, 24, 34],
          ],
          labels: [
            "17Networks_LH_DefaultA_PFCm_1",
            "17Networks_LH_DefaultA_pCunPCC_1",
            "17Networks_LH_DefaultB_IPL_1",
            "17Networks_RH_ContA_PFCl_1",
          ],
          edges: [
            { source: 0, target: 1, weight: 0.71 },
            { source: 0, target: 2, weight: 0.46 },
            { source: 0, target: 3, weight: -0.58 },
          ],
        },
        detail: "Synthetic long Schaefer parcel identifier fixture for narrow-panel wrapping checks.",
      },
      provenance: {
        schema_version: "NTS.AtlasInspector.SyntheticFixture.v1",
        provenance_sha256: "00000000000000000000000000000000000000000000000000000000longfc01",
        pipeline: "synthetic_fixture_generator",
        preprocessing_version: "synthetic-fc-v1",
        exported_at: "2026-12-31T00:00:00Z",
      },
    }),
  });

  const api = {
    STANDING: STANDING,
    SCIENTIFIC_PASS: SCIENTIFIC_PASS,
    ASANKHATA_FIREWALL_INTACT: ASANKHATA_FIREWALL_INTACT,
    DIAGNOSTIC_FLOAT_ONLY: DIAGNOSTIC_FLOAT_ONLY,
    ATLAS_NAMESPACE: ATLAS_NAMESPACE,
    VALUE_KINDS: VALUE_KINDS,
    CONNECTOME_EXPORT_FLOOR: CONNECTOME_EXPORT_FLOOR,
    EEG_COLOR_STOPS: EEG_COLOR_STOPS,
    EEG_BANDS: EEG_BANDS,
    EEG_BAND_KEYS: EEG_BAND_KEYS,
    COORDINATE_FRAMES: COORDINATE_FRAMES,
    GLOBAL_BOUNDARIES: GLOBAL_BOUNDARIES,
    classifyDataOrigin: classifyDataOrigin,
    adaptEegBandPayload: adaptEegBandPayload,
    validateConnectomeGraph: validateConnectomeGraph,
    adaptConnectomePayload: adaptConnectomePayload,
    adaptTopologyPayload: adaptTopologyPayload,
    adaptAnatomySelection: adaptAnatomySelection,
    adaptPairedUncertainty: adaptPairedUncertainty,
    adaptComparisonSmallMultiples: adaptComparisonSmallMultiples,
    adaptAtlasSelectionEvent: adaptAtlasSelectionEvent,
    ATLAS_SYNTHETIC_FIXTURES: ATLAS_SYNTHETIC_FIXTURES,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSAtlasAdapters = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
