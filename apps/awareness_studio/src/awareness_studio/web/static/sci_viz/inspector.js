(function (globalScope) {
  "use strict";

  function escapeHtml(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtNum(value, digits) {
    if (typeof value !== "number" || !Number.isFinite(value)) {
      return "—";
    }
    const abs = Math.abs(value);
    if (abs >= 1e5 || (abs > 0 && abs < 1e-4)) {
      return value.toExponential(2);
    }
    return value.toFixed(digits === undefined ? 3 : digits);
  }

  function originBadgeClass(origin) {
    if (!origin) return "sv-badge--unavailable";
    if (origin.code === "ARTIFACT_BACKED") return "sv-badge--ok";
    if (origin.code === "SYNTHETIC_FIXTURE") return "sv-badge--fixture";
    return "sv-badge--unavailable";
  }

  function originBadgeText(origin) {
    if (!origin) return "UNAVAILABLE";
    if (origin.code === "ARTIFACT_BACKED") return "ARTIFACT-BACKED";
    if (origin.code === "SYNTHETIC_FIXTURE") return "SYNTHETIC FIXTURE";
    if (origin.code === "UNKNOWN") return "UNKNOWN ORIGIN";
    return "UNAVAILABLE";
  }

  function renderInspectorHeader(model) {
    const origin = model && model.dataOrigin ? model.dataOrigin : null;
    return (
      '<header class="sv-inspector-head" role="region" aria-label="Inspector governance and data origin">' +
      '<div class="sv-banner-badges">' +
      '<span class="sv-badge sv-badge--lock">' + escapeHtml((model && model.standing) || "HOLD / CONDITIONAL") + "</span>" +
      '<span class="sv-badge ' + originBadgeClass(origin) + '">' + escapeHtml(originBadgeText(origin)) + "</span>" +
      "<span>scientific_pass=false</span>" +
      "<span>asankhata_firewall_intact=true</span>" +
      "<span>DIAGNOSTIC_FLOAT_ONLY</span>" +
      "</div>" +
      '<div class="sv-metric-meta">Evidence-aware inspector · Read-only · Not a competing renderer</div>' +
      "</header>"
    );
  }

  function valueKindBadgeClass(kind) {
    if (kind === "MEASURED") return "sv-badge--ok";
    if (kind === "DERIVED") return "sv-badge--fixture";
    if (kind === "REFERENCE_GEOMETRY") return "sv-badge--lock";
    return "sv-badge--unavailable";
  }

  function valueKindLabel(kind) {
    if (kind === "REFERENCE_GEOMETRY") return "REFERENCE GEOMETRY";
    if (kind === "MEASURED" || kind === "DERIVED") return kind;
    return "UNAVAILABLE";
  }

  function renderSelectedEntityCard(model) {
    const entity = model && model.selectedEntity ? model.selectedEntity : {};
    const ctx = model && model.context ? model.context : {};
    const frame = model && model.coordinateFrame ? model.coordinateFrame : { label: "UNAVAILABLE", warning: "" };
    const prov = model && model.provenance ? model.provenance : { available: false, missingFields: [] };
    const unc = model && model.uncertainty ? model.uncertainty : null;
    const limitations = model && Array.isArray(model.limitations) ? model.limitations : [];
    const kind = entity.valueKind || "UNAVAILABLE";

    let valueHtml = "";
    if (entity.valueStatus === "COORDINATE_FRAME_CONFLICT") {
      valueHtml = '<span class="sv-badge sv-badge--danger">COORDINATE FRAME CONFLICT</span>' +
        (entity.missingReason ? ' <span class="sv-metric-meta">' + escapeHtml(entity.missingReason) + "</span>" : "");
    } else if (entity.valueStatus === "PROVENANCE_CONFLICT") {
      valueHtml = '<span class="sv-badge sv-badge--danger">PROVENANCE CONFLICT</span>' +
        (entity.missingReason ? ' <span class="sv-metric-meta">' + escapeHtml(entity.missingReason) + "</span>" : "");
    } else if (entity.valueStatus === "UNIT_MISMATCH") {
      valueHtml = '<span class="sv-badge sv-badge--danger">UNIT MISMATCH</span>' +
        (entity.unit ? ' <span class="sv-metric-meta">(' + escapeHtml(entity.unit) + ")</span>" : "");
    } else if (entity.valueStatus === "PRESENT" && typeof entity.value === "number" && Number.isFinite(entity.value)) {
      valueHtml = '<span class="sv-inspector-val">' + escapeHtml(fmtNum(entity.value, 3)) + "</span>" +
        (entity.unit ? ' <span class="sv-metric-meta">' + escapeHtml(entity.unit) + "</span>" : "");
    } else {
      valueHtml = '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>' +
        (entity.missingReason ? ' <span class="sv-metric-meta">' + escapeHtml(entity.missingReason) + "</span>" : "");
    }

    const identityBadge = (model && model.identityStatus && model.identityStatus !== "VERIFIED" && model.identityStatus !== "UNAVAILABLE")
      ? ' <span class="sv-badge sv-badge--danger">' + escapeHtml(model.identityStatus === "CONFLICT" ? "IDENTITY CONFLICT" : "UNVERIFIED IDENTITY") + "</span>"
      : "";

    let uncHtml = '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>';
    if (unc && unc.valid) {
      uncHtml = escapeHtml(
        (unc.contrastLabel ? unc.contrastLabel + " · " : "") +
        unc.intervalLabel + " [" + fmtNum(unc.ciLow, 3) + ", " + fmtNum(unc.ciHigh, 3) + "] Δ=" +
        fmtNum(unc.delta, 3) + (unc.unit ? " " + unc.unit : "")
      );
    } else if (unc && unc.provided && unc.suppressedReason) {
      uncHtml = '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span> <span class="sv-metric-meta">suppressed: ' + escapeHtml(unc.suppressedReason) + "</span>";
    }

    const shaTitle = prov.provenanceSha ? ' title="' + escapeHtml(prov.provenanceSha) + '"' : "";
    const provHtml = prov.conflict
      ? '<span class="sv-badge sv-badge--danger">PROVENANCE CONFLICT</span>' +
        ' <span class="sv-metric-meta">fields: ' + escapeHtml((prov.conflictFields || []).join(", ")) + "</span>"
      : (prov.available
          ? '<div class="sv-id-text">schema: ' + escapeHtml(prov.schemaVersion || "UNAVAILABLE") + "</div>" +
            '<div class="sv-id-text"' + shaTitle + ">sha256: " + escapeHtml(prov.provenanceSha ? prov.provenanceSha.slice(0, 16) : "UNAVAILABLE") + "</div>" +
            '<div class="sv-id-text">pipeline: ' + escapeHtml(prov.pipeline || "UNAVAILABLE") + "</div>" +
            '<div class="sv-id-text">preprocessing: ' + escapeHtml(prov.preprocessingVersion || "UNAVAILABLE") + "</div>" +
            (prov.missingFields && prov.missingFields.length
              ? '<div class="sv-metric-meta">missing: ' + escapeHtml(prov.missingFields.join(", ")) + "</div>"
              : "")
          : '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>' +
            ' <span class="sv-metric-meta">missing: ' + escapeHtml((prov.missingFields || ["schema_version", "provenance_sha256"]).join(", ")) + "</span>");

    const limItems = limitations.map(function (msg) {
      return "<li>" + escapeHtml(msg) + "</li>";
    }).join("");

    return (
      '<section class="sv-inspector-section" aria-labelledby="sv-insp-entity-title">' +
      '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-entity-title">Selected Entity &amp; Provenance</h3>' +
      '<span class="sv-badge ' + valueKindBadgeClass(kind) + '">' + escapeHtml(valueKindLabel(kind)) + "</span></div>" +
      '<dl class="sv-inspector-kv">' +
      '<dt>Selection</dt><dd class="sv-id-text">' + escapeHtml(entity.label || "None selected") +
        (entity.side ? ' <span class="sv-metric-meta">· ' + escapeHtml(entity.side) + "</span>" : "") +
        (entity.category ? ' <span class="sv-metric-meta">· ' + escapeHtml(entity.category) + "</span>" : "") +
        identityBadge +
      "</dd>" +
      '<dt>Metric Identity</dt><dd class="sv-id-text">' + escapeHtml(ctx.metricLabel || ctx.metricId || "UNAVAILABLE") +
        (ctx.metricId && ctx.metricLabel ? ' <span class="sv-metric-meta">(' + escapeHtml(ctx.metricId) + ")</span>" : "") +
      "</dd>" +
      '<dt>Source</dt><dd class="sv-id-text">' + escapeHtml(ctx.source || "UNAVAILABLE") + "</dd>" +
      '<dt>Dataset / Subject / Rec. / Cond.</dt><dd class="sv-id-text">' +
        escapeHtml(ctx.dataset || "UNAVAILABLE") + " / " +
        escapeHtml(ctx.subject || "UNAVAILABLE") + " / " +
        escapeHtml(ctx.recording || "UNAVAILABLE") + " / " +
        escapeHtml(ctx.condition || "UNAVAILABLE") +
      "</dd>" +
      "<dt>Value &amp; Units</dt><dd>" + valueHtml + "</dd>" +
      "<dt>Paired Uncertainty</dt><dd>" + uncHtml + "</dd>" +
      '<dt>Preprocessing Version</dt><dd class="sv-id-text">' + escapeHtml(ctx.preprocessingVersion || "UNAVAILABLE") + "</dd>" +
      '<dt>Coordinate Frame</dt><dd class="sv-id-text">' + escapeHtml(frame.label) +
        (frame.status === "CONFLICT" ? ' <span class="sv-badge sv-badge--danger">COORDINATE FRAME CONFLICT</span>' : "") +
      "</dd>" +
      "<dt>Processing Provenance</dt><dd>" + provHtml + "</dd>" +
      "</dl>" +
      '<div class="sv-limitations" role="note" aria-label="Scientific limitations">' +
      '<div class="sv-limitations-title">Scientific Boundaries &amp; Limitations</div>' +
      "<ul>" + limItems + "</ul>" +
      "</div>" +
      "</section>"
    );
  }

  function renderEegBandLegend(eegSummary) {
    if (!eegSummary) {
      return "";
    }
    const bandLabel = eegSummary.bandMeta
      ? eegSummary.bandMeta.label + " · " + eegSummary.bandMeta.rangeHz
      : (eegSummary.band || "Unselected band");

    if (eegSummary.unitMismatch) {
      return (
        '<section class="sv-inspector-section" id="sv-insp-eeg" aria-labelledby="sv-insp-eeg-title">' +
        '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-eeg-title">EEG Band Legend (Fixed Scale)</h3>' +
        '<span class="sv-badge sv-badge--danger">UNIT MISMATCH</span></div>' +
        '<div class="sv-empty" role="alert">Incompatible unit "' + escapeHtml(eegSummary.unit || "unknown") +
        '". Expected "' + escapeHtml(eegSummary.expectedUnit || "relative power (0–1)") + '". Values suppressed.</div>' +
        '<p class="sv-metric-meta">' + escapeHtml(eegSummary.boundaryWarning || "Scalp projections are not source localization.") + "</p>" +
        "</section>"
      );
    }

    const rampBar =
      '<div class="sv-band-ramp" role="img" aria-label="Fixed relative power scale from 0.00 to 1.00"></div>' +
      '<div class="sv-scale-ticks"><span>0.00</span><span>0.25</span><span>0.50</span><span>0.75</span><span>1.00</span></div>';

    let rowsHtml = "";
    if (!eegSummary.zones || eegSummary.zones.length === 0) {
      rowsHtml = '<div class="sv-empty" role="status">UNAVAILABLE — no zone relative power values exported.</div>';
    } else {
      rowsHtml = '<ul class="sv-zone-list">' + eegSummary.zones.map(function (z) {
        const missing = z.status !== "PRESENT" || z.value === null;
        const pct = missing ? 0 : Math.max(0, Math.min(100, z.value * 100));
        const tip = missing
          ? z.zone + ": UNAVAILABLE (" + (z.missingReason || "missing") + "). Never zero-filled."
          : z.zone + ": " + fmtNum(z.value, 3) + " " + (eegSummary.unit || "relative power (0–1)");
        return (
          '<li class="sv-zone-row' + (missing ? " sv-zone-row--missing" : "") + '" tabindex="0" data-tooltip="' + escapeHtml(tip) + '" aria-label="' + escapeHtml(tip) + '">' +
          '<span class="sv-zone-name">' + escapeHtml(z.zone.replace(/_/g, " ")) + "</span>" +
          (missing
            ? '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>'
            : '<span class="sv-zone-bar"><span class="sv-zone-fill" style="width:' + pct.toFixed(1) + '%"></span></span>' +
              '<span class="sv-zone-val">' + escapeHtml(fmtNum(z.value, 3)) + "</span>") +
          "</li>"
        );
      }).join("") + "</ul>";
    }

    return (
      '<section class="sv-inspector-section" id="sv-insp-eeg" aria-labelledby="sv-insp-eeg-title">' +
      '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-eeg-title">EEG Band Legend (Fixed 0–1 Scale)</h3>' +
      '<span class="sv-badge ' + (eegSummary.status === "PRESENT" ? "sv-badge--ok" : "sv-badge--unavailable") + '">' +
      escapeHtml(bandLabel) + "</span></div>" +
      rampBar +
      '<div class="sv-metric-meta">Unit: ' + escapeHtml(eegSummary.unit || "UNAVAILABLE (undeclared)") +
      " · valid zones: " + eegSummary.validCount + " · unavailable: " + eegSummary.unavailableCount + "</div>" +
      rowsHtml +
      '<p class="sv-metric-meta">' + escapeHtml(eegSummary.boundaryWarning || "Scalp projections are not source localization.") + "</p>" +
      "</section>"
    );
  }

  function renderConnectomeEdgeSummary(connectomeSummary) {
    if (!connectomeSummary) {
      return "";
    }
    if (connectomeSummary.unitMismatch) {
      return (
        '<section class="sv-inspector-section" id="sv-insp-connectome" aria-labelledby="sv-insp-conn-title">' +
        '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-conn-title">Signed Correlation Edge Summary</h3>' +
        '<span class="sv-badge sv-badge--danger">UNIT MISMATCH</span></div>' +
        '<div class="sv-empty" role="alert">Incompatible unit "' + escapeHtml(connectomeSummary.unit || "unknown") +
        '". Expected "' + escapeHtml(connectomeSummary.expectedUnit || "Pearson r") + '". Edges suppressed.</div>' +
        '<p class="sv-metric-meta">' + escapeHtml(connectomeSummary.boundaryWarning || "Functional correlations are not causal tracts.") + "</p>" +
        "</section>"
      );
    }

    const scale =
      '<div class="sv-corr-ramp" role="img" aria-label="Signed Pearson correlation scale from -1.00 coral to +1.00 teal"></div>' +
      '<div class="sv-scale-ticks"><span>−1.00 (coral)</span><span>0.00</span><span>+1.00 (teal)</span></div>';

    let bodyHtml = "";
    if (!connectomeSummary.graphValid) {
      bodyHtml = '<div class="sv-empty" role="status">UNAVAILABLE — full connectome graph not supplied (' +
        escapeHtml(connectomeSummary.graphReason || "graph_absent") + ").</div>";
    } else {
      const disp = connectomeSummary.displayedEdgeCount || 0;
      const pos = connectomeSummary.positiveCount || 0;
      const neg = connectomeSummary.negativeCount || 0;
      const posPct = disp > 0 ? (pos / disp) * 100 : 0;
      const negPct = disp > 0 ? (neg / disp) * 100 : 0;
      bodyHtml =
        '<div class="sv-metric-meta">Parcels: ' + connectomeSummary.parcelCount +
        " · displayed edges: " + disp + " / " + connectomeSummary.totalExportedEdges +
        " (|r| ≥ " + fmtNum(connectomeSummary.threshold, 2) + ", export floor ≥ " + fmtNum(connectomeSummary.exportFloor, 2) + ")</div>" +
        '<div class="sv-split-bar" role="img" aria-label="Positive ' + pos + ' versus negative ' + neg + ' displayed edges">' +
        '<span class="sv-split-neg" style="width:' + negPct.toFixed(1) + '%"></span>' +
        '<span class="sv-split-pos" style="width:' + posPct.toFixed(1) + '%"></span>' +
        "</div>" +
        '<div class="sv-scale-ticks"><span>Negative r &lt; 0: ' + neg + "</span><span>Range: [" +
        escapeHtml(fmtNum(connectomeSummary.minWeight, 2)) + ", " +
        escapeHtml(fmtNum(connectomeSummary.maxWeight, 2)) + "]</span><span>Positive r ≥ 0: " + pos + "</span></div>";
    }

    let parcelHtml = "";
    const p = connectomeSummary.selectedParcel;
    if (p) {
      const coords = Array.isArray(p.mniCoords)
        ? "(" + p.mniCoords.map(function (c) { return fmtNum(c, 1); }).join(", ") + ") mm MNI"
        : "UNAVAILABLE";
      const edges = Array.isArray(p.incidentEdges) ? p.incidentEdges.slice(0, 6) : [];
      parcelHtml =
        '<div class="sv-parcel-box">' +
        '<div class="sv-card-head"><span class="sv-id-text">Parcel: ' + escapeHtml(p.label) + '</span>' +
        '<span class="sv-badge ' + (p.status === "PRESENT" ? "sv-badge--ok" : "sv-badge--unavailable") + '">' + escapeHtml(p.status) + "</span></div>" +
        '<div class="sv-metric-meta">MNI coords: ' + escapeHtml(coords) + "</div>" +
        (edges.length
          ? '<ul class="sv-edge-list">' + edges.map(function (e) {
              const cls = e.weight >= 0 ? "sv-edge-pos" : "sv-edge-neg";
              return '<li><span class="sv-id-text">' + escapeHtml(e.partnerLabel) + '</span><span class="' + cls + '">' +
                escapeHtml((e.weight >= 0 ? "+" : "") + fmtNum(e.weight, 3)) + "</span></li>";
            }).join("") + "</ul>"
          : '<div class="sv-metric-meta">Incident edges: UNAVAILABLE or none above threshold.</div>') +
        "</div>";
    }

    return (
      '<section class="sv-inspector-section" id="sv-insp-connectome" aria-labelledby="sv-insp-conn-title">' +
      '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-conn-title">Signed Correlation Edge Summary</h3>' +
      '<span class="sv-badge ' + (connectomeSummary.status === "PRESENT" ? "sv-badge--ok" : "sv-badge--unavailable") + '">' +
      escapeHtml(connectomeSummary.status) + "</span></div>" +
      scale +
      bodyHtml +
      parcelHtml +
      '<p class="sv-metric-meta">' + escapeHtml(connectomeSummary.boundaryWarning || "Functional correlations are not causal tracts.") + "</p>" +
      "</section>"
    );
  }

  function renderTopologyExplanationCard(topologySummary) {
    if (!topologySummary) {
      return "";
    }
    const layers = topologySummary.activeLayers && topologySummary.activeLayers.length
      ? topologySummary.activeLayers.join(", ")
      : "none active";
    return (
      '<section class="sv-inspector-section" id="sv-insp-topology" aria-labelledby="sv-insp-topo-title">' +
      '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-topo-title">Topology Glyphs &amp; Explanation</h3>' +
      '<span class="sv-badge ' + (topologySummary.status === "PRESENT" ? "sv-badge--ok" : "sv-badge--unavailable") + '">' +
      escapeHtml(topologySummary.status) + "</span></div>" +
      (topologySummary.status === "UNAVAILABLE"
        ? '<div class="sv-empty" role="status">UNAVAILABLE — ' + escapeHtml(topologySummary.missingReason || "no_topology_counts_exported") + "</div>"
        : '<dl class="sv-inspector-kv">' +
          "<dt>H1 Birth-Cell Pairs</dt><dd>" + escapeHtml(topologySummary.h1BirthPairs !== null ? String(topologySummary.h1BirthPairs) : "UNAVAILABLE") + "</dd>" +
          "<dt>Positive / Negative Windings</dt><dd>" + escapeHtml(
            topologySummary.posWindings !== null && topologySummary.negWindings !== null
              ? "+" + topologySummary.posWindings + " / −" + topologySummary.negWindings + " (net " + topologySummary.netWinding + ")"
              : "UNAVAILABLE (not in summary message)"
          ) + "</dd>" +
          "<dt>Active Glyph Layers</dt><dd>" + escapeHtml(layers) + "</dd>" +
          "</dl>") +
      '<p class="sv-metric-meta">H1 line segments mark birth-cell electrode pairs, not traced cycles. Winding rings and phase arrows are display glyphs — never interpreted as neural pathways or consciousness states.</p>' +
      "</section>"
    );
  }

  function renderCompactSixSurfaces(model) {
    const surfaces = model && Array.isArray(model.surfaces) ? model.surfaces : [];
    const cards = surfaces.map(function (s) {
      const missing = s.status === "UNAVAILABLE" || s.value === null;
      const badgeCls = missing ? "sv-badge--unavailable" : (s.status === "SYNTHETIC" ? "sv-badge--fixture" : "sv-badge--ok");
      const badgeText = missing ? "UNAVAILABLE" : s.status;
      const tip = missing
        ? s.label + ": UNAVAILABLE (" + (s.missingReason || "missing") + "). Never zero-filled."
        : s.label + ": " + fmtNum(s.value, 3) + (s.unit ? " " + s.unit : "") + " [" + s.status + "]";
      return (
        '<article class="sv-card sv-card--compact' + (missing ? " sv-card--missing" : "") + '" tabindex="0" data-surface="' + escapeHtml(s.key) + '" data-tooltip="' + escapeHtml(tip) + '" aria-label="' + escapeHtml(tip) + '">' +
        '<div class="sv-card-head"><span>' + escapeHtml(s.label) + '</span><span class="sv-badge ' + badgeCls + '">' + escapeHtml(badgeText) + "</span></div>" +
        (missing
          ? '<div class="sv-metric-value">—</div><div class="sv-metric-meta">MISSING / ' + escapeHtml(s.missingReason || "surface_absent") + "</div>"
          : '<div class="sv-metric-value">' + escapeHtml(fmtNum(s.value, 3)) + (s.unit ? ' <span class="sv-metric-meta">' + escapeHtml(s.unit) + "</span>" : "") + "</div>") +
        "</article>"
      );
    }).join("");
    return (
      '<section class="sv-inspector-section" id="sv-insp-surfaces" aria-labelledby="sv-insp-surf-title">' +
      '<h3 class="sv-inspector-title" id="sv-insp-surf-title">Six-Surface Readouts (N / F / A / C / R / P)</h3>' +
      '<div class="sv-grid-surfaces">' + cards + "</div>" +
      "</section>"
    );
  }

  function renderComparisonSmallMultiples(model, activeFilterId) {
    const cmp = model && model.comparisons ? model.comparisons : null;
    if (!cmp || !cmp.present) {
      return "";
    }
    if (!cmp.comparable) {
      return (
        '<section class="sv-inspector-section" id="sv-insp-comparisons" aria-labelledby="sv-insp-cmp-title">' +
        '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-cmp-title">Comparison Small Multiples</h3>' +
        '<span class="sv-badge sv-badge--danger">REFUSED</span></div>' +
        '<div class="sv-warning-banner" role="alert">' +
        escapeHtml(cmp.warning || "Comparison refused due to incompatible frames or units.") +
        " (" + escapeHtml(cmp.reason || "incompatible") + ")</div>" +
        "</section>"
      );
    }

    const filter = typeof activeFilterId === "string" && activeFilterId.length > 0 ? activeFilterId : "all";
    const items = cmp.items || [];
    const controlsHtml =
      '<div class="sv-compare-controls" role="group" aria-label="Filter comparison small multiples">' +
      '<button type="button" data-sv-compare-filter="all" aria-pressed="' + (filter === "all" ? "true" : "false") + '">All (' + items.length + ")</button>" +
      items.map(function (it) {
        const active = filter === it.id;
        return '<button type="button" data-sv-compare-filter="' + escapeHtml(it.id) + '" aria-pressed="' + (active ? "true" : "false") + '">' +
          escapeHtml(it.label) + "</button>";
      }).join("") +
      "</div>";

    const visibleItems = filter === "all"
      ? items
      : items.filter(function (it) { return it.id === filter; });

    const cardsHtml = visibleItems.map(function (it) {
      const missing = it.status !== "PRESENT";
      const badgeCls = missing ? "sv-badge--unavailable" : "sv-badge--ok";
      let body = "";
      if (missing) {
        body = '<div class="sv-metric-meta">UNAVAILABLE — ' + escapeHtml(it.missingReason || "data_unavailable") + ". Never zero-filled.</div>";
      } else if (cmp.view === "eeg") {
        body = '<ul class="sv-zone-list">' + (it.zones || []).map(function (z) {
          const zMiss = z.status !== "PRESENT" || z.value === null;
          const pct = zMiss ? 0 : Math.max(0, Math.min(100, z.value * 100));
          return '<li class="sv-zone-row' + (zMiss ? " sv-zone-row--missing" : "") + '">' +
            '<span class="sv-zone-name">' + escapeHtml(z.zone.replace(/_/g, " ")) + "</span>" +
            (zMiss
              ? '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>'
              : '<span class="sv-zone-bar"><span class="sv-zone-fill" style="width:' + pct.toFixed(1) + '%"></span></span>' +
                '<span class="sv-zone-val">' + escapeHtml(fmtNum(z.value, 3)) + "</span>") +
            "</li>";
        }).join("") + "</ul>";
      } else if (cmp.view === "connectome") {
        const disp = it.displayedEdgeCount || 0;
        const pos = it.positiveCount || 0;
        const neg = it.negativeCount || 0;
        const posPct = disp > 0 ? (pos / disp) * 100 : 0;
        const negPct = disp > 0 ? (neg / disp) * 100 : 0;
        body =
          '<div class="sv-metric-meta">|r| ≥ ' + escapeHtml(fmtNum(it.threshold, 2)) + " · edges: " + disp + " (+ " + pos + " / − " + neg + ")</div>" +
          '<div class="sv-split-bar" role="img" aria-label="Positive ' + pos + ' versus negative ' + neg + ' edges">' +
          '<span class="sv-split-neg" style="width:' + negPct.toFixed(1) + '%"></span>' +
          '<span class="sv-split-pos" style="width:' + posPct.toFixed(1) + '%"></span></div>';
      } else {
        const maxC = Math.max(1, cmp.scaleMax || 1);
        const pct = typeof it.h1BirthPairs === "number" ? Math.max(0, Math.min(100, (it.h1BirthPairs / maxC) * 100)) : 0;
        body =
          '<div class="sv-metric-meta">H1 birth pairs: ' + escapeHtml(it.h1BirthPairs !== null ? String(it.h1BirthPairs) : "UNAVAILABLE") + "</div>" +
          '<span class="sv-zone-bar"><span class="sv-zone-fill" style="width:' + pct.toFixed(1) + '%"></span></span>';
      }

      return (
        '<article class="sv-compare-card' + (missing ? " sv-compare-card--missing" : "") + '" data-compare-id="' + escapeHtml(it.id) + '">' +
        '<div class="sv-card-head"><span class="sv-id-text">' + escapeHtml(it.label) + '</span>' +
        '<span class="sv-badge ' + badgeCls + '">' + escapeHtml(missing ? "UNAVAILABLE" : "PRESENT") + "</span></div>" +
        body +
        "</article>"
      );
    }).join("");

    return (
      '<section class="sv-inspector-section" id="sv-insp-comparisons" aria-labelledby="sv-insp-cmp-title">' +
      '<div class="sv-card-head"><h3 class="sv-inspector-title" id="sv-insp-cmp-title">Comparison Small Multiples</h3>' +
      '<span class="sv-compare-scale-badge">' + escapeHtml(cmp.scaleLabel || "Shared fixed scale") + "</span></div>" +
      controlsHtml +
      '<div class="sv-compare-grid">' + cardsHtml + "</div>" +
      "</section>"
    );
  }

  function renderAtlasInspectorHtml(model, renderOpts) {
    const m = model || {};
    const filter = renderOpts && typeof renderOpts.compareFilter === "string" ? renderOpts.compareFilter : "all";
    return (
      '<aside class="sv-inspector" id="nts-atlas-inspector" role="region" aria-label="Evidence-aware scientific inspector">' +
      renderInspectorHeader(m) +
      renderSelectedEntityCard(m) +
      renderEegBandLegend(m.eegSummary) +
      renderConnectomeEdgeSummary(m.connectomeSummary) +
      renderTopologyExplanationCard(m.topologySummary) +
      renderComparisonSmallMultiples(m, filter) +
      renderCompactSixSurfaces(m) +
      "</aside>"
    );
  }

  const api = {
    escapeHtml: escapeHtml,
    fmtNum: fmtNum,
    renderInspectorHeader: renderInspectorHeader,
    renderSelectedEntityCard: renderSelectedEntityCard,
    renderEegBandLegend: renderEegBandLegend,
    renderConnectomeEdgeSummary: renderConnectomeEdgeSummary,
    renderTopologyExplanationCard: renderTopologyExplanationCard,
    renderComparisonSmallMultiples: renderComparisonSmallMultiples,
    renderCompactSixSurfaces: renderCompactSixSurfaces,
    renderAtlasInspectorHtml: renderAtlasInspectorHtml,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSAtlasInspector = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
