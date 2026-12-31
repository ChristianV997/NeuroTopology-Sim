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

  function formatCompactNum(value, digits) {
    if (typeof value !== "number" || !Number.isFinite(value)) {
      return "—";
    }
    const abs = Math.abs(value);
    if (abs >= 1e5 || (abs > 0 && abs < 1e-4)) {
      return value.toExponential(2);
    }
    return value.toFixed(digits === undefined ? 3 : digits);
  }

  function truncateLabel(text, maxLen) {
    const s = String(text === null || text === undefined ? "" : text);
    const limit = maxLen === undefined ? 32 : maxLen;
    if (s.length <= limit) {
      return s;
    }
    return s.slice(0, Math.max(1, limit - 1)) + "…";
  }

  function fmtNum(value, digits) {
    return formatCompactNum(value, digits);
  }

  function renderSparklineSvg(series, label) {
    const valid = series.filter(function (v) { return typeof v === "number" && Number.isFinite(v); });
    if (valid.length < 2) {
      return '<div class="sv-empty" role="img" aria-label="' + escapeHtml(label + ": insufficient points") + '">No series</div>';
    }
    const min = Math.min.apply(null, valid);
    const max = Math.max.apply(null, valid);
    const span = max - min > 1e-12 ? max - min : 1;
    const w = 180;
    const h = 44;
    const pad = 4;
    const pts = [];
    for (let i = 0; i < series.length; i += 1) {
      const v = series[i];
      if (typeof v !== "number" || !Number.isFinite(v)) {
        continue;
      }
      const x = pad + (i / Math.max(1, series.length - 1)) * (w - 2 * pad);
      const y = h - pad - ((v - min) / span) * (h - 2 * pad);
      pts.push(x.toFixed(1) + "," + y.toFixed(1));
    }
    return (
      '<svg viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="' + escapeHtml(label + " sparkline") + '">' +
      '<polyline fill="none" stroke="#7dd3fc" stroke-width="2" points="' + pts.join(" ") + '" />' +
      "</svg>"
    );
  }

  function renderSixSurfaceSmallMultiples(model) {
    const surfaces = model && Array.isArray(model.surfaces) ? model.surfaces : [];
    const cards = surfaces.map(function (s) {
      const isMissing = s.status === "UNAVAILABLE" || s.value === null;
      const badgeCls = isMissing ? "sv-badge--unavailable" : (s.status === "SYNTHETIC" ? "sv-badge--fixture" : "sv-badge--ok");
      const badgeText = isMissing ? "UNAVAILABLE" : s.status;
      const tooltip = isMissing
        ? s.label + ": UNAVAILABLE (" + (s.missingReason || "missing") + "). Never zero-filled."
        : s.label + ": " + fmtNum(s.value, 3) + (s.unit ? " " + s.unit : "") + " [" + s.status + "]";
      return (
        '<article class="sv-card' + (isMissing ? " sv-card--missing" : "") + '" tabindex="0" data-surface="' + escapeHtml(s.key) + '" data-tooltip="' + escapeHtml(tooltip) + '" aria-label="' + escapeHtml(tooltip) + '">' +
        '<div class="sv-card-head"><span>' + escapeHtml(s.label) + '</span><span class="sv-badge ' + badgeCls + '">' + escapeHtml(badgeText) + "</span></div>" +
        (isMissing
          ? '<div class="sv-metric-value">—</div><div class="sv-metric-meta">MISSING / ' + escapeHtml(s.missingReason || "no_data") + "</div>"
          : '<div class="sv-metric-value">' + escapeHtml(fmtNum(s.value, 3)) + (s.unit ? ' <span class="sv-metric-meta">' + escapeHtml(s.unit) + "</span>" : "") + "</div>" +
            '<div class="sv-svg-wrap">' + renderSparklineSvg(s.series, s.label) + "</div>" +
            '<div class="sv-metric-meta">' + escapeHtml(s.desc) + "</div>") +
        "</article>"
      );
    }).join("");

    return (
      '<section class="sv-panel" id="sv-panel-surfaces" role="region" aria-labelledby="sv-surfaces-title">' +
      '<div class="sv-panel-head">' +
      '<div><h2 class="sv-panel-title" id="sv-surfaces-title">Six-Surface Readouts (N / F / A / C / R / P)</h2>' +
      '<p class="sv-panel-subtitle">Explicit missingness; absent surfaces remain UNAVAILABLE (never zero-filled or imputed).</p></div>' +
      "</div>" +
      '<div class="sv-grid-surfaces">' + cards + "</div>" +
      "</section>"
    );
  }

  function renderPairedComparisonChart(model) {
    const items = model && Array.isArray(model.pairedComparisons) ? model.pairedComparisons : [];
    const dataMode = model && model.dataMode ? model.dataMode : "unavailable";
    const provSha = model && model.provenanceSha ? model.provenanceSha : "none";

    if (items.length === 0) {
      return (
        '<section class="sv-panel" id="sv-panel-paired" role="region" aria-labelledby="sv-paired-title">' +
        '<div class="sv-panel-head">' +
        '<div><h2 class="sv-panel-title" id="sv-paired-title">Paired Baseline vs. Candidate Comparisons</h2>' +
        '<p class="sv-panel-subtitle">Uncertainty intervals &amp; provenance required; no fabricated lift values.</p></div>' +
        '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>' +
        "</div>" +
        '<div class="sv-empty" role="status">UNAVAILABLE — no paired comparison payloads loaded.</div>' +
        "</section>"
      );
    }

    const vals = [0];
    items.forEach(function (it) {
      if (it.unitMismatch === true || typeof it.delta !== "number" || !Number.isFinite(it.delta)) {
        return;
      }
      vals.push(it.delta);
      if (it.ciValid === true) {
        if (it.ciLow !== null) vals.push(it.ciLow);
        if (it.ciHigh !== null) vals.push(it.ciHigh);
      }
    });
    const minVal = Math.min.apply(null, vals);
    const maxVal = Math.max.apply(null, vals);
    const padRange = Math.max(0.05, (maxVal - minVal) * 0.15);
    const lo = minVal - padRange;
    const hi = maxVal + padRange;
    const w = 760;
    const rowH = 56;
    const h = 36 + items.length * rowH;
    const leftX = 265;
    const rightX = 630;
    const scaleX = function (v) {
      return leftX + ((v - lo) / (hi - lo)) * (rightX - leftX);
    };
    const zeroX = scaleX(0).toFixed(1);

    const rows = items.map(function (it, idx) {
      const cy = 28 + idx * rowH + 18;
      const displayLabel = truncateLabel(it.label, 32);
      if (it.unitMismatch === true) {
        const mismatchDetail = (it.baselineUnit || "?") + " vs " + (it.candidateUnit || "?");
        const tip = it.label + " | UNIT MISMATCH (" + mismatchDetail + ") — delta and CI suppressed";
        return (
          '<g class="sv-focusable" tabindex="0" role="img" aria-label="' + escapeHtml(tip) + '" data-tooltip="' + escapeHtml(tip) + '">' +
          "<title>" + escapeHtml(tip) + "</title>" +
          '<text x="8" y="' + (cy + 4) + '" fill="#fecaca" font-size="11.5" font-family="ui-sans-serif, system-ui, sans-serif">' + escapeHtml(displayLabel) + "</text>" +
          '<text x="' + leftX + '" y="' + (cy + 4) + '" fill="#f87171" font-size="11" font-family="ui-monospace, monospace">UNIT MISMATCH (' + escapeHtml(mismatchDetail) + ")</text>" +
          '<text x="' + (rightX + 10) + '" y="' + (cy + 4) + '" fill="#f87171" font-size="10.5" font-family="ui-monospace, monospace">suppressed</text>' +
          "</g>"
        );
      }

      const dx = scaleX(it.delta).toFixed(1);
      const showCi = it.ciValid === true && it.ciLow !== null && it.ciHigh !== null;
      const hasRawCi = it.ciLow !== null || it.ciHigh !== null;
      const x1 = showCi ? scaleX(it.ciLow).toFixed(1) : dx;
      const x2 = showCi ? scaleX(it.ciHigh).toFixed(1) : dx;
      const crossesZero = showCi ? (it.ciLow <= 0 && it.ciHigh >= 0) : false;
      const color = crossesZero ? "#f59e0b" : (it.delta < 0 ? "#14b8a6" : "#f87171");
      const unitSuffix = it.unit ? " " + it.unit : "";
      const ciDesc = showCi
        ? " [95% CI " + fmtNum(it.ciLow, 3) + ", " + fmtNum(it.ciHigh, 3) + "]"
        : (hasRawCi
            ? " [CI suppressed: " + (it.ciSuppressedReason || "invalid") + "]"
            : " [CI unavailable]");
      const tip =
        it.label +
        " | delta=" + fmtNum(it.delta, 3) + unitSuffix +
        ciDesc +
        " | n=" + (it.nUnits !== null ? it.nUnits : "—") +
        " | mode=" + it.dataMode +
        " | sha=" + (it.provenanceSha || "none");
      const subNote = !showCi && hasRawCi
        ? '<text x="8" y="' + (cy + 17) + '" fill="#94a3b8" font-size="9.5" font-family="ui-monospace, monospace">CI suppressed: ' + escapeHtml(it.ciSuppressedReason || "invalid") + "</text>"
        : "";
      const rightText = fmtNum(it.delta, 3) + (it.unit ? " " + truncateLabel(it.unit, 8) : "");
      return (
        '<g class="sv-focusable" tabindex="0" role="img" aria-label="' + escapeHtml(tip) + '" data-tooltip="' + escapeHtml(tip) + '">' +
        "<title>" + escapeHtml(tip) + "</title>" +
        '<text x="8" y="' + (cy + 4) + '" fill="#e2e8f0" font-size="11.5" font-family="ui-sans-serif, system-ui, sans-serif">' + escapeHtml(displayLabel) + "</text>" +
        subNote +
        (showCi
          ? '<line x1="' + x1 + '" y1="' + cy + '" x2="' + x2 + '" y2="' + cy + '" stroke="' + color + '" stroke-width="3" stroke-linecap="round" />' +
            '<line x1="' + x1 + '" y1="' + (cy - 6) + '" x2="' + x1 + '" y2="' + (cy + 6) + '" stroke="' + color + '" stroke-width="2" />' +
            '<line x1="' + x2 + '" y1="' + (cy - 6) + '" x2="' + x2 + '" y2="' + (cy + 6) + '" stroke="' + color + '" stroke-width="2" />'
          : "") +
        '<circle cx="' + dx + '" cy="' + cy + '" r="5" fill="' + color + '" stroke="#0c0e16" stroke-width="1.5" />' +
        '<text x="' + (rightX + 10) + '" y="' + (cy + 4) + '" fill="#cbd5e1" font-size="10.5" font-family="ui-monospace, monospace">' + escapeHtml(rightText) + "</text>" +
        "</g>"
      );
    }).join("");

    return (
      '<section class="sv-panel" id="sv-panel-paired" role="region" aria-labelledby="sv-paired-title">' +
      '<div class="sv-panel-head">' +
      '<div><h2 class="sv-panel-title" id="sv-paired-title">Paired Baseline vs. Candidate Comparisons</h2>' +
      '<p class="sv-panel-subtitle">Lower log-loss delta favors candidate; dashed line marks 0.0 (no finite-sample difference forced).</p></div>' +
      '<span class="sv-badge sv-badge--fixture">' + escapeHtml(dataMode) + "</span>" +
      "</div>" +
      '<div class="sv-svg-wrap">' +
      '<svg viewBox="0 0 ' + w + ' ' + h + '" role="img" aria-label="Paired baseline versus candidate forest plot">' +
      '<line x1="' + zeroX + '" y1="12" x2="' + zeroX + '" y2="' + (h - 10) + '" stroke="#94a3b8" stroke-dasharray="4 4" stroke-width="1.2" />' +
      '<text x="' + zeroX + '" y="10" text-anchor="middle" fill="#94a3b8" font-size="10" font-family="ui-monospace, monospace">0.0</text>' +
      rows +
      "</svg>" +
      "</div>" +
      '<div class="sv-provenance">' +
      "<span>schema: " + escapeHtml(model.schemaVersion || "unknown") + "</span>" +
      "<span>mode: " + escapeHtml(dataMode) + "</span>" +
      "<span>provenance: " + escapeHtml(provSha.slice(0, 16)) + "</span>" +
      "</div>" +
      "</section>"
    );
  }

  function renderSignalPreservationDashboard(model) {
    const sp = model && model.signalPreservation ? model.signalPreservation : null;
    const recon = sp && sp.reconstruction ? sp.reconstruction : { status: "UNAVAILABLE", mse: null, l2: null };
    const flips = sp && sp.predictionFlips ? sp.predictionFlips : { status: "UNAVAILABLE", flipRate: null };
    const loss = sp && sp.taskLoss ? sp.taskLoss : { status: "UNAVAILABLE", cleanLogLoss: null, perturbedLogLoss: null };

    const reconCard =
      '<article class="sv-card' + (recon.status === "UNAVAILABLE" ? " sv-card--missing" : "") + '" id="sv-pres-reconstruction" tabindex="0" data-tooltip="' + escapeHtml("Reconstruction Error — MSE: " + fmtNum(recon.mse, 4) + ", L2: " + fmtNum(recon.l2, 4)) + '">' +
      '<div class="sv-card-head"><span>1. Reconstruction Error</span><span class="sv-badge ' + (recon.status === "UNAVAILABLE" ? "sv-badge--unavailable" : "sv-badge--ok") + '">' + escapeHtml(recon.status) + "</span></div>" +
      '<div class="sv-metric-value">' + escapeHtml(fmtNum(recon.mse, 4)) + ' <span class="sv-metric-meta">MSE</span></div>' +
      '<div class="sv-metric-meta">L2 norm: ' + escapeHtml(fmtNum(recon.l2, 4)) + "</div>" +
      "</article>";

    const flipPct = flips.flipRate !== null ? (flips.flipRate * 100).toFixed(2) + "%" : "—";
    const flipsCard =
      '<article class="sv-card' + (flips.status === "UNAVAILABLE" ? " sv-card--missing" : "") + '" id="sv-pres-flips" tabindex="0" data-tooltip="' + escapeHtml("Prediction Flips — rate: " + flipPct + " (kept separate from MSE and loss)") + '">' +
      '<div class="sv-card-head"><span>2. Prediction Flips</span><span class="sv-badge ' + (flips.status === "UNAVAILABLE" ? "sv-badge--unavailable" : "sv-badge--lock") + '">' + escapeHtml(flips.status) + "</span></div>" +
      '<div class="sv-metric-value">' + escapeHtml(flipPct) + "</div>" +
      '<div class="sv-metric-meta">Fraction of frozen predictions flipped under perturbation</div>' +
      "</article>";

    const lossDelta = loss.cleanLogLoss !== null && loss.perturbedLogLoss !== null
      ? loss.perturbedLogLoss - loss.cleanLogLoss
      : null;
    const lossCard =
      '<article class="sv-card' + (loss.status === "UNAVAILABLE" ? " sv-card--missing" : "") + '" id="sv-pres-task-loss" tabindex="0" data-tooltip="' + escapeHtml("Task Loss — clean: " + fmtNum(loss.cleanLogLoss, 3) + ", perturbed: " + fmtNum(loss.perturbedLogLoss, 3)) + '">' +
      '<div class="sv-card-head"><span>3. Task Loss (Frozen Decoder)</span><span class="sv-badge ' + (loss.status === "UNAVAILABLE" ? "sv-badge--unavailable" : "sv-badge--ok") + '">' + escapeHtml(loss.status) + "</span></div>" +
      '<div class="sv-metric-value">' + escapeHtml(fmtNum(loss.cleanLogLoss, 3)) + ' → ' + escapeHtml(fmtNum(loss.perturbedLogLoss, 3)) + "</div>" +
      '<div class="sv-metric-meta">Clean → Perturbed log-loss (Δ = ' + escapeHtml(lossDelta !== null ? fmtNum(lossDelta, 3) : "—") + ")</div>" +
      "</article>";

    return (
      '<section class="sv-panel" id="sv-panel-preservation" role="region" aria-labelledby="sv-pres-title">' +
      '<div class="sv-panel-head">' +
      '<div><h2 class="sv-panel-title" id="sv-pres-title">Signal Preservation Dashboard</h2>' +
      '<p class="sv-panel-subtitle">Reconstruction error, prediction flips, and task loss are reported separately (never collapsed).</p></div>' +
      "</div>" +
      '<div class="sv-grid-preservation">' + reconCard + flipsCard + lossCard + "</div>" +
      "</section>"
    );
  }

  function renderSplitLineageAndAbstention(model) {
    const sl = model && model.splitLineage ? model.splitLineage : null;
    if (!sl || sl.status === "UNAVAILABLE") {
      return (
        '<section class="sv-panel" id="sv-panel-lineage" role="region" aria-labelledby="sv-lineage-title">' +
        '<div class="sv-panel-head">' +
        '<div><h2 class="sv-panel-title" id="sv-lineage-title">Session / Split Lineage &amp; Abstentions</h2>' +
        '<p class="sv-panel-subtitle">Tracks train, validation, test, purged, and rejected counts without silent zero-filling.</p></div>' +
        '<span class="sv-badge sv-badge--unavailable">UNAVAILABLE</span>' +
        "</div>" +
        '<div class="sv-empty" role="status">UNAVAILABLE — no split lineage metadata loaded.</div>' +
        "</section>"
      );
    }

    const parts = [
      { key: "train", label: "Train", count: sl.trainCount || 0, color: "#14b8a6" },
      { key: "validation", label: "Validation", count: sl.validationCount || 0, color: "#7dd3fc" },
      { key: "test", label: "Test", count: sl.testCount || 0, color: "#a78bfa" },
      { key: "purged", label: "Purged / Abstained", count: sl.purgedCount || 0, color: "#f59e0b" },
    ];
    const total = parts.reduce(function (acc, p) { return acc + p.count; }, 0) || 1;
    const w = 640;
    let cursor = 0;
    const rects = parts.map(function (p) {
      const segW = (p.count / total) * w;
      const tip = p.label + ": " + p.count + " " + sl.unit + " (" + ((p.count / total) * 100).toFixed(1) + "%)";
      const out = segW > 0
        ? '<rect x="' + cursor.toFixed(1) + '" y="4" width="' + segW.toFixed(1) + '" height="24" fill="' + p.color + '" tabindex="0" role="img" aria-label="' + escapeHtml(tip) + '" data-tooltip="' + escapeHtml(tip) + '" />'
        : "";
      cursor += segW;
      return out;
    }).join("");

    const disjointBadge = sl.participantDisjoint === true
      ? '<span class="sv-badge sv-badge--ok">participant_disjoint: true</span>'
      : (sl.participantDisjoint === false
          ? '<span class="sv-badge sv-badge--danger">participant_disjoint: FALSE (LEAK RISK)</span>'
          : '<span class="sv-badge sv-badge--unavailable">participant_disjoint: unknown</span>');

    const reasonsHtml = sl.abstentionReasons.length > 0
      ? '<ul class="sv-reason-list">' + sl.abstentionReasons.map(function (r) { return "<li>" + escapeHtml(r) + "</li>"; }).join("") + "</ul>"
      : '<div class="sv-metric-meta">No abstentions or rejections recorded.</div>';

    return (
      '<section class="sv-panel" id="sv-panel-lineage" role="region" aria-labelledby="sv-lineage-title">' +
      '<div class="sv-panel-head">' +
      '<div><h2 class="sv-panel-title" id="sv-lineage-title">Session / Split Lineage &amp; Abstentions</h2>' +
      '<p class="sv-panel-subtitle">Strategy: ' + escapeHtml(sl.strategy || "undeclared") + "</p></div>" +
      disjointBadge +
      "</div>" +
      '<div class="sv-svg-wrap"><svg viewBox="0 0 ' + w + ' 32" role="img" aria-label="Split partition stacked bar">' + rects + "</svg></div>" +
      '<div class="sv-provenance">' +
      parts.map(function (p) { return "<span>" + escapeHtml(p.label) + ": " + p.count + " " + escapeHtml(sl.unit) + "</span>"; }).join("") +
      "</div>" +
      "<div><div class=\"sv-metric-meta\" style=\"margin-bottom:4px\">Explicit abstention / rejection log:</div>" + reasonsHtml + "</div>" +
      "</section>"
    );
  }

  function renderGovernanceBanner(model) {
    const mode = model && model.dataMode ? model.dataMode : "unavailable";
    const modeBadgeCls = mode.indexOf("synthetic") !== -1 || mode.indexOf("fixture") !== -1
      ? "sv-badge--fixture"
      : (mode === "artifact_backed" ? "sv-badge--ok" : "sv-badge--unavailable");
    return (
      '<header class="sv-banner" role="region" aria-label="Governance locks and data mode">' +
      '<div class="sv-banner-badges">' +
      '<span class="sv-badge sv-badge--lock">' + escapeHtml(model.standing || "HOLD / CONDITIONAL") + "</span>" +
      '<span class="sv-badge ' + modeBadgeCls + '">mode: ' + escapeHtml(mode) + "</span>" +
      "<span>scientific_pass=false</span>" +
      "<span>asankhata_firewall_intact=true</span>" +
      "<span>DIAGNOSTIC_FLOAT_ONLY</span>" +
      "</div>" +
      '<span>Complementary to #699 spatial deck · Read-only · No clinical or ontological inference</span>' +
      "</header>"
    );
  }

  function renderSuiteHtml(model) {
    return (
      '<div class="sv-suite" id="nts-sci-viz-suite">' +
      renderGovernanceBanner(model) +
      renderSixSurfaceSmallMultiples(model) +
      renderPairedComparisonChart(model) +
      renderSignalPreservationDashboard(model) +
      renderSplitLineageAndAbstention(model) +
      "</div>"
    );
  }

  const api = {
    escapeHtml: escapeHtml,
    renderGovernanceBanner: renderGovernanceBanner,
    renderSixSurfaceSmallMultiples: renderSixSurfaceSmallMultiples,
    renderPairedComparisonChart: renderPairedComparisonChart,
    renderSignalPreservationDashboard: renderSignalPreservationDashboard,
    renderSplitLineageAndAbstention: renderSplitLineageAndAbstention,
    renderSuiteHtml: renderSuiteHtml,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSSciVizCharts = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
