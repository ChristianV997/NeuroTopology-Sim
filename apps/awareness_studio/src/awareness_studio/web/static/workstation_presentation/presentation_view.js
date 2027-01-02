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
    if (typeof value !== "number" || !Number.isFinite(value)) return "—";
    return value.toFixed(digits === undefined ? 3 : digits);
  }

  function originBadgeClass(code) {
    if (code === "ARTIFACT_BACKED") return "wp-badge--ok";
    if (code === "SYNTHETIC_FIXTURE") return "wp-badge--synthetic";
    return "wp-badge--unavail";
  }

  function kindBadgeClass(kind) {
    if (kind === "MEASURED") return "wp-badge--ok";
    if (kind === "DERIVED") return "wp-badge--accent";
    if (kind === "REFERENCE_GEOMETRY") return "wp-badge--warn";
    return "wp-badge--unavail";
  }

  function resolveModel() {
    if (globalScope && globalScope.NTSWorkstationPresentationModel) {
      return globalScope.NTSWorkstationPresentationModel;
    }
    if (typeof require === "function") {
      return require("./presentation_model.js");
    }
    throw new Error("NTSWorkstationPresentationModel is not loaded");
  }

  function renderTelemetryHeader(state) {
    const origin = state.dataOrigin;
    return (
      '<header class="wp-header" role="banner">' +
      '<div class="wp-brand">' +
      '<span class="wp-eyebrow">NTS / Spatial Workstation</span>' +
      '<h1 class="wp-title">Unified Scientific Atlas</h1>' +
      "</div>" +
      '<div class="wp-telemetry" role="region" aria-label="Governance and provenance status">' +
      '<span class="wp-badge wp-badge--warn">' + escapeHtml(state.standing) + "</span>" +
      '<span class="wp-badge ' + originBadgeClass(origin.code) + '">' + escapeHtml(origin.label) + "</span>" +
      '<span class="wp-mono-meta">scientific_pass=false</span>' +
      '<span class="wp-mono-meta">asankhata_firewall_intact=true</span>' +
      '<span class="wp-mono-meta">DIAGNOSTIC_FLOAT_ONLY</span>' +
      "</div>" +
      "</header>"
    );
  }

  function renderViewRail(state, model) {
    const viewButtons = model.VIEW_ORDER.map(function (id) {
      const def = model.VIEWS[id];
      const active = state.view === id;
      return (
        '<button type="button" class="wp-view-btn" data-wp-view="' + escapeHtml(def.id) + '" aria-pressed="' + (active ? "true" : "false") + '">' +
        '<span class="wp-view-index">' + escapeHtml(def.index) + "</span>" +
        '<span class="wp-view-copy"><strong>' + escapeHtml(def.title) + "</strong><small>" + escapeHtml(def.shortDesc) + "</small></span>" +
        "</button>"
      );
    }).join("");

    const overlays = state.viewDef.allowedOverlays.map(function (ov) {
      const checked = state.activeOverlays.indexOf(ov.id) !== -1;
      return (
        '<label class="wp-overlay-item">' +
        '<input type="checkbox" data-wp-overlay="' + escapeHtml(ov.id) + '"' + (checked ? " checked" : "") + ">" +
        "<span>" + escapeHtml(ov.label) + "</span>" +
        "</label>"
      );
    }).join("");

    return (
      '<nav class="wp-rail" aria-label="Workstation views and overlays">' +
      '<div class="wp-section-label">Views</div>' +
      '<div class="wp-view-list">' + viewButtons + "</div>" +
      '<fieldset class="wp-overlays"><legend>Allowed Overlays</legend>' + overlays + "</fieldset>" +
      '<p class="wp-rail-note">Separate coordinate frames. No cross-subject fusion or unsupported overlays.</p>' +
      "</nav>"
    );
  }

  function renderCameraBar(state, model) {
    const disabled = !state.viewDef.cameraSupported;
    const buttons = model.CAMERA_PRESETS.map(function (preset) {
      const active = !disabled && state.activeCameraPreset === preset.id;
      return (
        '<button type="button" class="wp-cam-btn" data-wp-camera="' + escapeHtml(preset.id) + '"' +
        (disabled ? " disabled" : "") +
        ' aria-pressed="' + (active ? "true" : "false") + '"' +
        ' title="' + escapeHtml(disabled ? "Camera presets unavailable for non-spatial Mapper layout" : preset.label) + '">' +
        escapeHtml(preset.shortLabel) + "</button>"
      );
    }).join("");

    return (
      '<div class="wp-cam-bar" role="group" aria-label="Camera presets">' +
      '<span class="wp-section-label">' + escapeHtml(disabled ? "Non-spatial" : "Camera") + "</span>" +
      buttons +
      "</div>"
    );
  }

  function renderViewportStagePreview(state) {
    const v = state.view;
    const svgByView = {
      anatomy:
        '<ellipse cx="180" cy="110" rx="108" ry="74" fill="none" stroke="rgba(100,221,241,0.35)" stroke-width="1.5" stroke-dasharray="4 4"/>' +
        '<ellipse cx="180" cy="110" rx="68" ry="44" fill="rgba(245,158,11,0.12)" stroke="#f59e0b" stroke-width="1.5"/>' +
        '<circle cx="152" cy="112" r="14" fill="rgba(245,158,11,0.35)" stroke="#fcd34d" stroke-width="1.5"/>' +
        '<text x="180" y="198" text-anchor="middle" fill="#9eafc2" font-size="11" font-family="ui-monospace, monospace">REFERENCE GLB SLOT · NOT AN INDIVIDUAL SCAN</text>',
      connectome:
        '<line x1="115" y1="92" x2="235" y2="76" stroke="#4adbd0" stroke-width="2.5" stroke-opacity="0.8"/>' +
        '<line x1="115" y1="92" x2="215" y2="148" stroke="#ff866f" stroke-width="2" stroke-opacity="0.85"/>' +
        '<line x1="235" y1="76" x2="215" y2="148" stroke="#4adbd0" stroke-width="1.5" stroke-opacity="0.7"/>' +
        '<circle cx="115" cy="92" r="9" fill="#64ddf1" stroke="#070c14" stroke-width="2"/>' +
        '<circle cx="235" cy="76" r="6" fill="#4adbd0" stroke="#070c14" stroke-width="1.5"/>' +
        '<circle cx="215" cy="148" r="6" fill="#ff866f" stroke="#070c14" stroke-width="1.5"/>' +
        '<text x="180" y="198" text-anchor="middle" fill="#9eafc2" font-size="11" font-family="ui-monospace, monospace">SYNTHETIC MNI PREVIEW · CORRELATIONS, NOT TRACTS</text>',
      eeg:
        '<ellipse cx="180" cy="108" rx="92" ry="70" fill="rgba(20,123,178,0.18)" stroke="#64ddf1" stroke-width="1.5"/>' +
        '<circle cx="180" cy="64" r="14" fill="rgba(41,199,161,0.45)"/>' +
        '<circle cx="180" cy="108" r="18" fill="rgba(240,198,77,0.45)"/>' +
        '<circle cx="180" cy="152" r="22" fill="rgba(227,67,55,0.48)"/>' +
        '<text x="180" y="198" text-anchor="middle" fill="#9eafc2" font-size="11" font-family="ui-monospace, monospace">SYNTHETIC SCALP PROJECTION · NOT SOURCE LOCALIZATION</text>',
      topology:
        '<polygon points="120,132 180,62 240,132" fill="rgba(100,221,241,0.08)" stroke="rgba(148,163,184,0.45)" stroke-width="1.2"/>' +
        '<circle cx="162" cy="108" r="18" fill="none" stroke="#64ddf1" stroke-width="2" stroke-dasharray="5 3"/>' +
        '<line x1="120" y1="132" x2="240" y2="132" stroke="#f0c64d" stroke-width="2.2"/>' +
        '<text x="180" y="198" text-anchor="middle" fill="#9eafc2" font-size="11" font-family="ui-monospace, monospace">SYNTHETIC GLYPHS · H1 BIRTH PAIRS ≠ TRACED CYCLES</text>',
      mapper:
        '<line x1="108" y1="118" x2="156" y2="86" stroke="rgba(148,163,184,0.5)" stroke-width="1.5"/>' +
        '<line x1="156" y1="86" x2="212" y2="104" stroke="rgba(148,163,184,0.5)" stroke-width="1.5"/>' +
        '<line x1="212" y1="104" x2="254" y2="142" stroke="rgba(148,163,184,0.5)" stroke-width="1.5"/>' +
        '<circle cx="108" cy="118" r="10" fill="#a78bfa"/><circle cx="156" cy="86" r="14" fill="#64ddf1"/>' +
        '<circle cx="212" cy="104" r="11" fill="#4adbd0"/><circle cx="254" cy="142" r="9" fill="#f0c64d"/>' +
        '<text x="180" y="198" text-anchor="middle" fill="#9eafc2" font-size="11" font-family="ui-monospace, monospace">NON-SPATIAL FEATURE-SPACE GRAPH</text>',
    };
    return (
      '<svg class="wp-stage-svg" viewBox="0 0 360 216" role="img" aria-label="' + escapeHtml(state.viewDef.title + " synthetic preview stage") + '">' +
      svgByView[v] +
      "</svg>"
    );
  }

  function renderContextualLegend(state) {
    const kind = state.viewDef.legendKind;
    let body = "";
    if (kind === "eeg") {
      const rows = state.legendRows.map(function (r) {
        if (r.status !== "PRESENT") {
          return '<li class="wp-legend-row wp-legend-row--missing"><span>' + escapeHtml(r.label) + '</span><span class="wp-badge wp-badge--unavail">UNAVAILABLE</span></li>';
        }
        const pct = Math.max(0, Math.min(100, r.value * 100));
        return (
          '<li class="wp-legend-row"><span>' + escapeHtml(r.label) + '</span>' +
          '<span class="wp-bar"><span class="wp-bar-fill" style="width:' + pct.toFixed(1) + '%"></span></span>' +
          '<span class="wp-mono-num">' + escapeHtml(fmtNum(r.value, 2)) + "</span></li>"
        );
      }).join("");
      body =
        '<div class="wp-ramp-eeg" role="img" aria-label="Fixed relative power scale 0.00 to 1.00"></div>' +
        '<div class="wp-ticks"><span>0.00</span><span>0.25</span><span>0.50</span><span>0.75</span><span>1.00 relative power</span></div>' +
        (rows ? '<ul class="wp-legend-list">' + rows + "</ul>" : "");
    } else if (kind === "connectome") {
      const es = state.edgeSummary;
      body =
        '<div class="wp-ramp-corr" role="img" aria-label="Signed Pearson r scale -1.00 coral to +1.00 teal"></div>' +
        '<div class="wp-ticks"><span>−1.00 (coral)</span><span>0.00</span><span>+1.00 (teal)</span></div>' +
        (es
          ? '<div class="wp-mono-meta">Displayed |r| ≥ ' + escapeHtml(fmtNum(es.threshold, 2)) +
            " (export floor ≥ 0.30) · pos: " + escapeHtml(es.positiveCount !== null ? es.positiveCount : "—") +
            " · neg: " + escapeHtml(es.negativeCount !== null ? es.negativeCount : "—") + "</div>"
          : '<div class="wp-mono-meta">Export floor |r| ≥ 0.30; omitted edges cannot be recovered client-side.</div>');
    } else if (kind === "topology") {
      const ts = state.topologySummary;
      body =
        '<div class="wp-glyph-row">' +
        '<span><i class="wp-dot wp-dot--cyan"></i> Winding ring (derived glyph)</span>' +
        '<span><i class="wp-dot wp-dot--gold"></i> H1 birth-cell pair (not traced cycle)</span>' +
        "</div>" +
        (ts
          ? '<div class="wp-mono-meta">H1 pairs: ' + escapeHtml(ts.h1BirthPairs !== null ? ts.h1BirthPairs : "—") +
            " · +winding: " + escapeHtml(ts.posWindings !== null ? ts.posWindings : "—") +
            " · −winding: " + escapeHtml(ts.negWindings !== null ? ts.negWindings : "—") + "</div>"
          : "");
    } else if (kind === "anatomy") {
      body = '<div class="wp-mono-meta">Reference GLB geometry · Deep atlas structures are approximate · No scalar scale attached.</div>';
    } else {
      body = '<div class="wp-mono-meta">Non-spatial feature-space layout · Node proximity carries no anatomical coordinate distance.</div>';
    }

    return (
      '<section class="wp-legend" aria-label="Contextual legend">' +
      '<div class="wp-legend-head"><span class="wp-section-label">Contextual Legend</span>' +
      '<span class="wp-badge ' + kindBadgeClass(state.viewDef.semanticKind) + '">' + escapeHtml(state.viewDef.semanticKind.replace(/_/g, " ")) + "</span></div>" +
      body +
      "</section>"
    );
  }

  function renderViewportPanel(state, model) {
    return (
      '<section class="wp-viewport" aria-label="Interactive 3D workstation viewport">' +
      '<div class="wp-viewport-bar">' +
      '<div class="wp-frame-copy">' +
      '<strong>' + escapeHtml(state.viewDef.title) + "</strong>" +
      '<span class="wp-id wp-mono-meta">' + escapeHtml(state.viewDef.coordinateFrame) + "</span>" +
      "</div>" +
      renderCameraBar(state, model) +
      "</div>" +
      '<div class="wp-viewport-slot" data-wp-viewport-slot="true">' +
      renderViewportStagePreview(state) +
      "</div>" +
      renderContextualLegend(state) +
      "</section>"
    );
  }

  function renderEntityPanel(state) {
    const sel = state.selectedEntity;
    const valueHtml = sel.value !== null && sel.unit
      ? '<span class="wp-entity-val">' + escapeHtml(fmtNum(sel.value, 3)) + '</span> <span class="wp-mono-meta">' + escapeHtml(sel.unit) + "</span>"
      : '<span class="wp-badge wp-badge--unavail">UNAVAILABLE</span>' +
        (sel.missingReason ? ' <span class="wp-mono-meta">' + escapeHtml(sel.missingReason) + "</span>" : "");
    const shaTitle = sel.provenanceSha ? ' title="' + escapeHtml(sel.provenanceSha) + '"' : "";

    return (
      '<aside class="wp-entity-panel" aria-label="Selected entity details and provenance">' +
      '<div class="wp-entity-head">' +
      '<div><span class="wp-section-label">Selected Entity</span><h2 class="wp-entity-title">Details &amp; Provenance</h2></div>' +
      '<span class="wp-badge ' + kindBadgeClass(sel.kind) + '">' + escapeHtml(sel.kind.replace(/_/g, " ")) + "</span>" +
      "</div>" +
      '<dl class="wp-kv">' +
      '<dt>Label</dt><dd class="wp-id">' + escapeHtml(sel.label) + "</dd>" +
      "<dt>Value &amp; Unit</dt><dd>" + valueHtml + "</dd>" +
      '<dt>Dataset / Subject</dt><dd class="wp-id">' + escapeHtml(sel.dataset || "UNAVAILABLE") + " / " + escapeHtml(sel.subject || "UNAVAILABLE") + "</dd>" +
      '<dt>Recording / Condition</dt><dd class="wp-id">' + escapeHtml(sel.recording || "UNAVAILABLE") + " / " + escapeHtml(sel.condition || "UNAVAILABLE") + "</dd>" +
      '<dt>Preprocessing</dt><dd class="wp-id">' + escapeHtml(sel.preprocessingVersion || "UNAVAILABLE") + "</dd>" +
      '<dt>Provenance SHA</dt><dd class="wp-id"' + shaTitle + ">" + escapeHtml(sel.provenanceSha ? sel.provenanceSha.slice(0, 16) : "UNAVAILABLE") + "</dd>" +
      '<dt>Coordinate Uncertainty</dt><dd class="wp-id">' + escapeHtml(sel.coordinateUncertainty) + "</dd>" +
      "</dl>" +
      '<div class="wp-boundary" role="note">' + escapeHtml(state.viewDef.boundaryNote) + "</div>" +
      '<div class="wp-entity-actions">' +
      '<button type="button" class="wp-clear-btn" data-wp-clear="true"' + (sel.present ? "" : " disabled") + ">Clear selection</button>" +
      "</div>" +
      "</aside>"
    );
  }

  function renderWorkstationHtml(state) {
    const model = resolveModel();
    return (
      '<div class="wp-root" data-wp-view-active="' + escapeHtml(state.view) + '" data-reduced-motion="' + (state.reducedMotion ? "true" : "false") + '">' +
      renderTelemetryHeader(state) +
      '<main class="wp-grid">' +
      renderViewRail(state, model) +
      renderViewportPanel(state, model) +
      renderEntityPanel(state) +
      "</main>" +
      '<footer class="wp-footer">HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY · Optional presentation layer (synthetic preview only)</footer>' +
      "</div>"
    );
  }

  const api = {
    escapeHtml: escapeHtml,
    renderTelemetryHeader: renderTelemetryHeader,
    renderViewRail: renderViewRail,
    renderViewportPanel: renderViewportPanel,
    renderEntityPanel: renderEntityPanel,
    renderWorkstationHtml: renderWorkstationHtml,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSWorkstationPresentationView = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
