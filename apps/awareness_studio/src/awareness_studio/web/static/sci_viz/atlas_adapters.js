(function (globalScope) {
  "use strict";

  const STANDING = "HOLD / CONDITIONAL";
  const SCIENTIFIC_PASS = false;
  const ASANKHATA_FIREWALL_INTACT = true;
  const DIAGNOSTIC_FLOAT_ONLY = true;
  const ATLAS_NAMESPACE = "nts-atlas";
  const CONNECTOME_EXPORT_FLOOR = 0.3;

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

  function nonEmptyString(v) {
    return typeof v === "string" && v.trim().length > 0 ? v.trim() : null;
  }

  function normalizeUnitToken(v) {
    const s = nonEmptyString(v);
    return s ? s.toLowerCase() : null;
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

    const zones = [];
    if (Array.isArray(src.values)) {
      src.values.forEach(function (entry) {
        if (!isPlainObject(entry)) return;
        const zoneName = nonEmptyString(entry.zone);
        if (!zoneName) return;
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
      unit: rawUnit || bandMeta.unit,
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
    if (new Set(graph.labels).size !== n) {
      return { present: true, valid: false, reason: "ambiguous_parcel_labels" };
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
      return { status: "UNAVAILABLE", graphValid: false, graphReason: "unit_undeclared",
        unit: null, expectedUnit: "Pearson r", unitMismatch: false, threshold,
        selectedParcel: selectedLabel ? { label: selectedLabel, index: null, mniCoords: null, incidentEdges: [], status: "UNAVAILABLE" } : null, dataset, subject, detail,
        boundaryWarning: COORDINATE_FRAMES.connectome.warning };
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
        unit: rawUnit || "Pearson r",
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
          .sort(function (a, b) { return Math.abs(b.weight) - Math.abs(a.weight); });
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
    const rawWind = isPlainObject(src.defects) && Array.isArray(src.defects.signed_winding)
      ? src.defects.signed_winding
      : null;
    if (rawWind && rawWind.every(function (v) { return typeof v === "number" && Number.isFinite(v); })) {
      posWindings = 0;
      negWindings = 0;
      netWinding = 0;
      rawWind.forEach(function (v) {
        if (v > 0) posWindings += 1;
        else if (v < 0) negWindings += 1;
        netWinding += v;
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

  function normalizeProvenance(raw) {
    const src = isPlainObject(raw) ? raw : {};
    const schemaVersion = nonEmptyString(src.schemaVersion || src.schema_version);
    const provenanceSha = nonEmptyString(src.provenanceSha || src.provenance_sha256);
    const pipeline = nonEmptyString(src.pipeline);
    const exportedAt = nonEmptyString(src.exportedAt || src.exported_at);
    const missingFields = [];
    if (!schemaVersion) missingFields.push("schema_version");
    if (!provenanceSha) missingFields.push("provenance_sha256");
    if (!pipeline) missingFields.push("pipeline");
    if (!exportedAt) missingFields.push("exported_at");
    return {
      available: Boolean(schemaVersion || provenanceSha || pipeline || exportedAt),
      schemaVersion: schemaVersion,
      provenanceSha: provenanceSha,
      pipeline: pipeline,
      exportedAt: exportedAt,
      missingFields: missingFields,
    };
  }

  function adaptPostMessageEnvelope(env) {
    const frame = env.frame;
    const type = env.type;
    if (frame === "anatomy" && type === "selected") {
      return {
        view: "anatomy",
        dataMode: "unknown",
        anatomy: { id: env.id || null, label: env.label || env.id || null, category: env.category || null, side: env.side || null },
        provenance: env.provenance || null,
      };
    }
    if (frame === "graph" && type === "selection") {
      return {
        view: "connectome",
        dataMode: "unknown",
        dataset: "ds006644",
        connectome: {
          selectedLabel: env.label || null,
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
        dataset: "ds006644",
        subject: st.subject || null,
        threshold: st.threshold,
        connectome: {
          subject: st.subject || null,
          threshold: st.threshold,
          graph: env.graph || null,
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
          dataset: "ds005620",
          subject: st.subject || null,
          condition: st.condition || null,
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
          detail: env.detail || null,
          provenance: env.provenance || null,
        };
      }
      return {
        view: "eeg",
        dataMode: "unknown",
        dataset: "ds005620",
        subject: st.subject || null,
        condition: st.condition || null,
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
   * Canonical adapter for both PR #704 postMessage envelopes and direct
   * inspector payloads. Never fabricates missing values or provenance.
   */
  function adaptAtlasSelectionEvent(rawInput) {
    const src = isPlainObject(rawInput)
      ? (rawInput.namespace === ATLAS_NAMESPACE ? adaptPostMessageEnvelope(rawInput) : rawInput)
      : {};

    const rawView = nonEmptyString(src.view);
    const view = rawView && Object.prototype.hasOwnProperty.call(COORDINATE_FRAMES, rawView)
      ? rawView
      : "anatomy";
    const coordinateFrame = COORDINATE_FRAMES[view];
    const dataOrigin = classifyDataOrigin(src.dataMode || src.data_mode);
    const provenance = normalizeProvenance(src.provenance);
    const surfaces = resolveSurfaces(src.surfaces);

    const eegSummary = view === "eeg" || isPlainObject(src.eeg)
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

    const connectomeSummary = view === "connectome" || isPlainObject(src.connectome)
      ? adaptConnectomePayload(
          Object.assign(
            {
              dataset: src.dataset,
              subject: src.subject,
              threshold: src.threshold,
              selectedLabel: isPlainObject(src.selection) ? src.selection.label : undefined,
            },
            isPlainObject(src.connectome) ? src.connectome : {}
          )
        )
      : null;

    const topologySummary = view === "topology" || isPlainObject(src.topology)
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

    const anatomySummary = view === "anatomy" || isPlainObject(src.anatomy)
      ? adaptAnatomySelection(isPlainObject(src.anatomy) ? src.anatomy : {})
      : null;

    let selectedEntity = {
      kind: view,
      label: "None selected",
      value: null,
      unit: "",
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
        valueStatus: eegSummary.status,
        missingReason: eegSummary.status === "PRESENT"
          ? null
          : (eegSummary.unitMismatch ? "unit_mismatch" : "no_valid_zone_power"),
      };
    } else if (view === "connectome" && connectomeSummary) {
      const p = connectomeSummary.selectedParcel;
      selectedEntity = {
        kind: "parcel",
        label: p ? p.label : (connectomeSummary.subject || "Connectome graph"),
        mniCoords: p ? p.mniCoords : null,
        value: connectomeSummary.status === "PRESENT" && p && p.incidentEdges.length > 0
          ? p.incidentEdges[0].weight
          : null,
        unit: connectomeSummary.unit,
        valueStatus: connectomeSummary.unitMismatch
          ? "UNIT_MISMATCH"
          : (connectomeSummary.status === "PRESENT" && p && p.incidentEdges.length > 0 ? "PRESENT" : "UNAVAILABLE"),
        missingReason: connectomeSummary.unitMismatch
          ? "unit_mismatch"
          : (connectomeSummary.status === "PRESENT" && p && p.incidentEdges.length > 0
              ? null
              : (p ? "no_displayed_incident_edges" : "parcel_not_selected_or_graph_absent")),
      };
    } else if (view === "topology" && topologySummary) {
      selectedEntity = {
        kind: "topology",
        label: "Sensor winding & H1 birth pairs",
        value: topologySummary.h1BirthPairs,
        unit: topologySummary.h1BirthPairs !== null ? "birth pairs" : "",
        valueStatus: topologySummary.status,
        missingReason: topologySummary.missingReason,
      };
    } else if (view === "mapper") {
      selectedEntity = {
        kind: "mapper",
        label: "Feature-space Mapper graph",
        value: null,
        unit: "",
        valueStatus: "UNAVAILABLE",
        missingReason: "non_spatial_layout_no_coordinate_value",
      };
    }

    const limitations = [coordinateFrame.warning];
    GLOBAL_BOUNDARIES.forEach(function (b) {
      if (limitations.indexOf(b) === -1) limitations.push(b);
    });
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
      view: view,
      dataOrigin: dataOrigin,
      context: {
        dataset: nonEmptyString(src.dataset)
          || (eegSummary && eegSummary.dataset)
          || (connectomeSummary && connectomeSummary.dataset)
          || (topologySummary && topologySummary.dataset)
          || null,
        subject: nonEmptyString(src.subject)
          || (eegSummary && eegSummary.subject)
          || (connectomeSummary && connectomeSummary.subject)
          || (topologySummary && topologySummary.subject)
          || null,
        condition: nonEmptyString(src.condition)
          || (eegSummary && eegSummary.condition)
          || (topologySummary && topologySummary.condition)
          || null,
      },
      selectedEntity: selectedEntity,
      coordinateFrame: coordinateFrame,
      provenance: provenance,
      limitations: limitations,
      eegSummary: eegSummary,
      connectomeSummary: connectomeSummary,
      topologySummary: topologySummary,
      anatomySummary: anatomySummary,
      surfaces: surfaces,
    };
  }

  const ATLAS_SYNTHETIC_FIXTURES = Object.freeze({
    anatomy: Object.freeze({
      view: "anatomy",
      dataMode: "synthetic_fixture",
      dataset: "reference_glb_synthetic_preview",
      subject: null,
      condition: null,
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
      dataset: "ds005620_synthetic_fixture",
      subject: "sub-SYN01",
      condition: "awake",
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
      dataset: "ds006644_synthetic_fixture",
      subject: "sub-SYN02",
      condition: "rest",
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
      dataset: "ds005620_synthetic_fixture",
      subject: "sub-SYN01",
      condition: "sedated",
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
  });

  const api = {
    STANDING: STANDING,
    SCIENTIFIC_PASS: SCIENTIFIC_PASS,
    ASANKHATA_FIREWALL_INTACT: ASANKHATA_FIREWALL_INTACT,
    DIAGNOSTIC_FLOAT_ONLY: DIAGNOSTIC_FLOAT_ONLY,
    ATLAS_NAMESPACE: ATLAS_NAMESPACE,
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

