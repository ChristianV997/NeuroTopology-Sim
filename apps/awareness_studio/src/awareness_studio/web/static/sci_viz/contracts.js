(function (globalScope) {
  "use strict";

  const STANDING = "HOLD / CONDITIONAL";
  const SCIENTIFIC_PASS = false;
  const ASANKHATA_FIREWALL_INTACT = true;
  const DIAGNOSTIC_FLOAT_ONLY = true;

  const SURFACE_DEFS = Object.freeze([
    Object.freeze({ key: "N", label: "φ_N Neural", desc: "Conditioned neural response summary" }),
    Object.freeze({ key: "F", label: "φ_F Perturbation", desc: "Fluctuation / perturbation response" }),
    Object.freeze({ key: "A", label: "φ_A Sensitivity (d′)", desc: "Objective task sensitivity" }),
    Object.freeze({ key: "C", label: "φ_C Confidence", desc: "Metacognitive confidence calibration" }),
    Object.freeze({ key: "R", label: "φ_R Explicit Report", desc: "Reported state / self-report timing" }),
    Object.freeze({ key: "P", label: "φ_P Action", desc: "History-conditioned behavioral action" }),
  ]);

  const SURFACE_KEYS = Object.freeze(SURFACE_DEFS.map(function (d) { return d.key; }));

  function isPlainObject(v) {
    return v !== null && typeof v === "object" && !Array.isArray(v);
  }

  function finiteOrNull(v) {
    return typeof v === "number" && Number.isFinite(v) ? v : null;
  }

  function nonEmptyString(v) {
    return typeof v === "string" && v.trim().length > 0 ? v.trim() : null;
  }

  function normalizeDataMode(rawMode) {
    const s = nonEmptyString(rawMode);
    if (!s) return "unavailable";
    const lower = s.toLowerCase();
    if (lower === "unavailable") return "unavailable";
    if (lower === "artifact_backed") return "artifact_backed";
    if (lower.indexOf("synthetic") !== -1 || lower.indexOf("fixture") !== -1) {
      return "synthetic_fixture";
    }
    return "unknown";
  }

  function normalizeSurface(def, raw) {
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
    const series = Array.isArray(raw.series)
      ? raw.series.map(finiteOrNull)
      : [];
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
  }

  /**
   * Adapt documented read-only contracts into normalized panel models.
   * Never fabricates missing numbers or infers scientific validation.
   */
  function adaptReadOnlyContracts(payloads) {
    const src = isPlainObject(payloads) ? payloads : {};
    const overview = isPlainObject(src.overview) ? src.overview : null;
    const integration = isPlainObject(src.integration) ? src.integration : null;
    const challenge = isPlainObject(src.challenge) ? src.challenge : null;
    const rawSurfaces = isPlainObject(src.surfaces) ? src.surfaces : {};

    const surfaces = SURFACE_DEFS.map(function (def) {
      return normalizeSurface(def, rawSurfaces[def.key]);
    });

    const pairedItems = Array.isArray(src.pairedComparisons)
      ? src.pairedComparisons
          .filter(isPlainObject)
          .map(function (item) {
            const baseline = finiteOrNull(item.baseline);
            const candidate = finiteOrNull(item.candidate);
            const unit = nonEmptyString(item.unit);
            const baselineUnit = nonEmptyString(item.baseline_unit);
            const candidateUnit = nonEmptyString(item.candidate_unit);
            const unitMismatch = Boolean(
              baselineUnit &&
              candidateUnit &&
              baselineUnit.toLowerCase() !== candidateUnit.toLowerCase()
            );
            const effectiveUnit = unit || baselineUnit || candidateUnit || "";
            const rawDelta = finiteOrNull(item.delta);
            const delta = unitMismatch
              ? null
              : (rawDelta !== null
                  ? rawDelta
                  : (baseline !== null && candidate !== null ? candidate - baseline : null));
            const ciLow = finiteOrNull(item.ci_low);
            const ciHigh = finiteOrNull(item.ci_high);
            const provenanceSha = nonEmptyString(item.provenance_sha256);

            let ciValid = false;
            let ciSuppressedReason = null;
            if (unitMismatch) {
              ciSuppressedReason = "unit_mismatch";
            } else if (ciLow === null || ciHigh === null) {
              ciSuppressedReason = "missing_bounds";
            } else if (delta === null || !(ciLow <= delta && delta <= ciHigh)) {
              ciSuppressedReason = "invalid_ci_order";
            } else if (!provenanceSha) {
              ciSuppressedReason = "missing_provenance";
            } else if (!effectiveUnit) {
              ciSuppressedReason = "missing_unit";
            } else {
              ciValid = true;
            }

            return {
              id: typeof item.id === "string" ? item.id : "unnamed",
              label: typeof item.label === "string" ? item.label : "Unnamed comparison",
              baseline: baseline,
              candidate: candidate,
              delta: delta,
              unit: effectiveUnit,
              baselineUnit: baselineUnit || "",
              candidateUnit: candidateUnit || "",
              unitMismatch: unitMismatch,
              status: unitMismatch ? "UNIT_MISMATCH" : (delta !== null ? "PRESENT" : "UNAVAILABLE"),
              ciLow: ciLow,
              ciHigh: ciHigh,
              ciValid: ciValid,
              ciSuppressedReason: ciSuppressedReason,
              metric: typeof item.metric === "string" ? item.metric : "log_loss_delta",
              nUnits: finiteOrNull(item.n_units),
              unitKind: typeof item.unit_kind === "string" ? item.unit_kind : "held_out_items",
              dataMode: normalizeDataMode(item.data_mode),
              provenanceSha: provenanceSha,
            };
          })
          .filter(function (item) {
            return item.delta !== null || item.unitMismatch === true;
          })
      : [];

    const reconMse = finiteOrNull(
      integration && integration.signal_error_mse !== undefined
        ? integration.signal_error_mse
        : (challenge && isPlainObject(challenge.signal_error) ? challenge.signal_error.mse : null)
    );
    const reconL2 = finiteOrNull(
      challenge && isPlainObject(challenge.signal_error) ? challenge.signal_error.l2 : null
    );
    const flipRate = finiteOrNull(
      integration && integration.prediction_flip_rate !== undefined
        ? integration.prediction_flip_rate
        : (challenge ? challenge.prediction_flip_rate : null)
    );
    const cleanLoss = finiteOrNull(
      integration && integration.clean_log_loss !== undefined
        ? integration.clean_log_loss
        : (challenge && isPlainObject(challenge.task_log_loss) ? challenge.task_log_loss.clean : null)
    );
    const pertLoss = finiteOrNull(
      integration && integration.perturbed_log_loss !== undefined
        ? integration.perturbed_log_loss
        : (challenge && isPlainObject(challenge.task_log_loss) ? challenge.task_log_loss.perturbed : null)
    );

    const splitSrc = isPlainObject(src.splitLineage)
      ? src.splitLineage
      : (integration ? {
          train_count: Array.isArray(integration.train_participants) ? integration.train_participants.length : null,
          validation_count: null,
          test_count: Array.isArray(integration.test_participants) ? integration.test_participants.length : null,
          purged_count: Array.isArray(integration.rejected_window_ids) ? integration.rejected_window_ids.length : null,
          unit: "participants_or_windows",
          participant_disjoint:
            Array.isArray(integration.train_participants) && Array.isArray(integration.test_participants)
              ? !integration.train_participants.some(function (p) { return integration.test_participants.indexOf(p) !== -1; })
              : null,
          abstention_reasons: Array.isArray(integration.rejected_window_ids)
            ? integration.rejected_window_ids.map(function (id) { return "rejected_window:" + String(id); })
            : [],
        } : null);

    const splitLineage = splitSrc
      ? {
          status:
            finiteOrNull(splitSrc.train_count) !== null ||
            finiteOrNull(splitSrc.test_count) !== null
              ? "PRESENT"
              : "UNAVAILABLE",
          trainCount: finiteOrNull(splitSrc.train_count),
          validationCount: finiteOrNull(splitSrc.validation_count),
          testCount: finiteOrNull(splitSrc.test_count),
          purgedCount: finiteOrNull(splitSrc.purged_count),
          unit: typeof splitSrc.unit === "string" ? splitSrc.unit : "windows",
          participantDisjoint: typeof splitSrc.participant_disjoint === "boolean" ? splitSrc.participant_disjoint : null,
          abstentionReasons: Array.isArray(splitSrc.abstention_reasons)
            ? splitSrc.abstention_reasons.map(String)
            : [],
          strategy: typeof splitSrc.strategy === "string" ? splitSrc.strategy : null,
        }
      : {
          status: "UNAVAILABLE",
          trainCount: null,
          validationCount: null,
          testCount: null,
          purgedCount: null,
          unit: "windows",
          participantDisjoint: null,
          abstentionReasons: [],
          strategy: null,
        };

    const rawDataMode = typeof src.dataMode === "string"
      ? src.dataMode
      : (overview && typeof overview.data_mode === "string" ? overview.data_mode : "unavailable");
    const dataMode = normalizeDataMode(rawDataMode);

    return {
      standing: STANDING,
      scientificPass: SCIENTIFIC_PASS,
      asankhataFirewallIntact: ASANKHATA_FIREWALL_INTACT,
      diagnosticFloatOnly: DIAGNOSTIC_FLOAT_ONLY,
      dataMode: dataMode,
      schemaVersion: typeof src.schemaVersion === "string"
        ? src.schemaVersion
        : (integration && typeof integration.schema_version === "string" ? integration.schema_version : "NTS.SciVizSuite.v1"),
      provenanceSha: typeof src.provenanceSha === "string"
        ? src.provenanceSha
        : (integration && typeof integration.provenance_sha256 === "string" ? integration.provenance_sha256 : null),
      surfaces: surfaces,
      pairedComparisons: pairedItems,
      signalPreservation: {
        reconstruction: {
          status: reconMse !== null || reconL2 !== null ? "PRESENT" : "UNAVAILABLE",
          mse: reconMse,
          l2: reconL2,
        },
        predictionFlips: {
          status: flipRate !== null ? "PRESENT" : "UNAVAILABLE",
          flipRate: flipRate,
        },
        taskLoss: {
          status: cleanLoss !== null || pertLoss !== null ? "PRESENT" : "UNAVAILABLE",
          cleanLogLoss: cleanLoss,
          perturbedLogLoss: pertLoss,
        },
      },
      splitLineage: splitLineage,
    };
  }

  // Deterministic synthetic fixtures strictly for development/preview.
  const SYNTHETIC_FIXTURES = Object.freeze({
    dataMode: "synthetic_fixture",
    schemaVersion: "NTS.SciVizSuite.SyntheticFixture.v1",
    provenanceSha: "00000000000000000000000000000000000000000000000000000000fixture1",
    surfaces: {
      N: { value: 0.42, unit: "a.u.", series: [0.31, 0.35, 0.44, 0.41, 0.42], synthetic: true, provenance: "synthetic_fixture" },
      F: { value: 0.28, unit: "norm", series: [0.22, 0.25, 0.29, 0.27, 0.28], synthetic: true, provenance: "synthetic_fixture" },
      A: { value: 1.34, unit: "d'", series: [1.18, 1.24, 1.31, 1.29, 1.34], synthetic: true, provenance: "synthetic_fixture" },
      // Intentionally missing to demonstrate explicit missingness handling
      C: { status: "MISSING", missingReason: "confidence_probe_not_collected" },
      R: { status: "UNAVAILABLE", missingReason: "report_marker_clock_skew" },
      P: { value: 0.67, unit: "acc", series: [0.60, 0.63, 0.66, 0.65, 0.67], synthetic: true, provenance: "synthetic_fixture" },
    },
    pairedComparisons: [
      {
        id: "psd_vs_pairwise",
        label: "PSD -> Pairwise FC (null slope fixture)",
        baseline: 0.642,
        candidate: 0.638,
        delta: -0.004,
        unit: "nats",
        baseline_unit: "nats",
        candidate_unit: "nats",
        ci_low: -0.041,
        ci_high: 0.032,
        metric: "log_loss_delta",
        n_units: 6,
        unit_kind: "synthetic_participants",
        data_mode: "synthetic_fixture",
        provenance_sha256: "fixture_pair_01",
      },
      {
        id: "psd_vs_triadic",
        label: "PSD -> Triadic (planted positive control)",
        baseline: 0.691,
        candidate: 0.512,
        delta: -0.179,
        unit: "nats",
        baseline_unit: "nats",
        candidate_unit: "nats",
        ci_low: -0.246,
        ci_high: -0.112,
        metric: "log_loss_delta",
        n_units: 6,
        unit_kind: "synthetic_participants",
        data_mode: "synthetic_fixture",
        provenance_sha256: "fixture_pair_02",
      },
    ],
    integration: {
      schema_version: "NTS.SignalPipelineIntegration.v1",
      signal_error_mse: 0.1425,
      prediction_flip_rate: 0.1875,
      clean_log_loss: 0.341,
      perturbed_log_loss: 0.712,
      provenance_sha256: "fixture_integ_01",
    },
    challenge: {
      signal_error: { mse: 0.1425, l2: 1.901 },
    },
    splitLineage: {
      strategy: "subject-held-out + purged-forward-time",
      train_count: 144,
      validation_count: 48,
      test_count: 48,
      purged_count: 12,
      unit: "windows",
      participant_disjoint: true,
      abstention_reasons: [
        "w014: all_channels_flat (no zero-fill)",
        "w029: clock_skew_exceeds_tolerance",
        "w041: horizon_overlap_purged",
      ],
    },
  });

  const api = {
    STANDING: STANDING,
    SCIENTIFIC_PASS: SCIENTIFIC_PASS,
    ASANKHATA_FIREWALL_INTACT: ASANKHATA_FIREWALL_INTACT,
    DIAGNOSTIC_FLOAT_ONLY: DIAGNOSTIC_FLOAT_ONLY,
    SURFACE_DEFS: SURFACE_DEFS,
    SURFACE_KEYS: SURFACE_KEYS,
    adaptReadOnlyContracts: adaptReadOnlyContracts,
    SYNTHETIC_FIXTURES: SYNTHETIC_FIXTURES,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSSciVizContracts = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
