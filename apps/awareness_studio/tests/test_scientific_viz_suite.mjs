import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const contracts = require("../src/awareness_studio/web/static/sci_viz/contracts.js");
const charts = require("../src/awareness_studio/web/static/sci_viz/charts.js");
const adapters = require("../src/awareness_studio/web/static/sci_viz/atlas_adapters.js");
const inspector = require("../src/awareness_studio/web/static/sci_viz/inspector.js");
const mount = require("../src/awareness_studio/web/static/sci_viz/mount.js");

test("superseded and destroyed fetches cannot repaint the suite", async () => {
  const container = { innerHTML: "", addEventListener() {}, removeEventListener() {} };
  const pending = [];
  const fetchImpl = () => new Promise((resolve, reject) => pending.push({ resolve, reject }));
  const ctrl = mount.mountScientificVizSuite(container, { mode: "read_only_fetch", fetchImpl });
  const latest = ctrl.refreshReadOnly();
  pending[1].resolve({ ok: true, json: async () => ({ data_mode: "unavailable" }) });
  await latest;
  const html = container.innerHTML;
  pending[0].reject(new Error("late"));
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(container.innerHTML, html);
  const last = ctrl.refreshReadOnly();
  ctrl.destroy();
  pending[2].reject(new Error("after destroy"));
  await last;
  assert.equal(container.innerHTML, "");
});

test("six-surface N/F/A/C/R/P renders all 6 surfaces with explicit missingness", () => {
  const model = contracts.adaptReadOnlyContracts(contracts.SYNTHETIC_FIXTURES);
  assert.deepEqual(
    model.surfaces.map((s) => s.key),
    ["N", "F", "A", "C", "R", "P"]
  );
  const cSurf = model.surfaces.find((s) => s.key === "C");
  const rSurf = model.surfaces.find((s) => s.key === "R");
  assert.equal(cSurf.status, "UNAVAILABLE");
  assert.equal(cSurf.value, null);
  assert.equal(rSurf.status, "UNAVAILABLE");
  assert.equal(rSurf.value, null);

  const html = charts.renderSixSurfaceSmallMultiples(model);
  assert.match(html, /data-surface="N"/);
  assert.match(html, /data-surface="C"/);
  assert.match(html, /sv-card--missing/);
  assert.match(html, /confidence_probe_not_collected/);
  assert.match(html, /UNAVAILABLE/);
});

test("paired baseline-vs-candidate renders CI whiskers, zero line, provenance, and empty UNAVAILABLE", () => {
  const model = contracts.adaptReadOnlyContracts(contracts.SYNTHETIC_FIXTURES);
  const html = charts.renderPairedComparisonChart(model);
  assert.match(html, /Paired Baseline vs\. Candidate Comparisons/);
  assert.match(html, /0\.0/);
  assert.match(html, /fixture_pair_02/);
  assert.match(html, /provenance:/);
  assert.match(html, /stroke-dasharray="4 4"/);

  const emptyModel = contracts.adaptReadOnlyContracts({});
  const emptyHtml = charts.renderPairedComparisonChart(emptyModel);
  assert.match(emptyHtml, /UNAVAILABLE — no paired comparison payloads loaded/);
});

test("signal preservation keeps reconstruction error, prediction flips, and task loss separate", () => {
  const model = contracts.adaptReadOnlyContracts(contracts.SYNTHETIC_FIXTURES);
  const html = charts.renderSignalPreservationDashboard(model);
  assert.match(html, /id="sv-pres-reconstruction"/);
  assert.match(html, /id="sv-pres-flips"/);
  assert.match(html, /id="sv-pres-task-loss"/);
  assert.match(html, /0\.1425/);
  assert.match(html, /18\.75%/);
  assert.match(html, /0\.341.*0\.712/);
});

test("split lineage and abstention render partition counts, disjoint badge, and reasons", () => {
  const model = contracts.adaptReadOnlyContracts(contracts.SYNTHETIC_FIXTURES);
  const html = charts.renderSplitLineageAndAbstention(model);
  assert.match(html, /participant_disjoint: true/);
  assert.match(html, /Train: 144/);
  assert.match(html, /Purged \/ Abstained: 12/);
  assert.match(html, /clock_skew_exceeds_tolerance/);

  const emptyHtml = charts.renderSplitLineageAndAbstention(contracts.adaptReadOnlyContracts({}));
  assert.match(emptyHtml, /UNAVAILABLE — no split lineage metadata loaded/);
});

test("accessibility, HTML escaping, and governance locks are preserved", () => {
  const xss = contracts.adaptReadOnlyContracts({
    dataMode: "unavailable",
    splitLineage: {
      train_count: 10,
      test_count: 5,
      participant_disjoint: false,
      abstention_reasons: ["<script>alert(1)</script>"],
    },
  });
  const html = charts.renderSuiteHtml(xss);
  assert.ok(!html.includes("<script>alert(1)</script>"));
  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.match(html, /participant_disjoint: FALSE/);
  assert.match(html, /HOLD \/ CONDITIONAL/);
  assert.match(html, /scientific_pass=false/);
  assert.match(html, /asankhata_firewall_intact=true/);
  assert.match(html, /DIAGNOSTIC_FLOAT_ONLY/);
  assert.match(html, /role="region"/);
  assert.match(html, /role="img"/);
  assert.match(html, /aria-label=/);
  assert.match(html, /tabindex="0"/);
  assert.match(html, /data-tooltip=/);
});

test("EEG adapter preserves 0, rejects invalid/missing/out-of-range values, and flags unit mismatch", () => {
  const ok = adapters.adaptEegBandPayload({
    band: "alpha",
    unit: "relative power (0–1)",
    dataset: "ds005620",
    subject: "sub-01",
    condition: "awake",
    values: [
      { zone: "frontal", value: 0 },
      { zone: "occipital", value: 0.72 },
      { zone: "temporal", value: null },
      { zone: "parietal", value: NaN },
      { zone: "central", value: Infinity },
      { zone: "bad_low", value: -0.1 },
      { zone: "bad_high", value: 1.5 },
      { zone: "bad_str", value: "0.5" },
    ],
  });
  assert.equal(ok.status, "PRESENT");
  assert.equal(ok.validCount, 2);
  assert.equal(ok.unavailableCount, 6);
  const frontal = ok.zones.find((z) => z.zone === "frontal");
  assert.equal(frontal.value, 0);
  assert.equal(frontal.status, "PRESENT");
  for (const name of ["temporal", "parietal", "central", "bad_low", "bad_high", "bad_str"]) {
    const z = ok.zones.find((item) => item.zone === name);
    assert.equal(z.status, "UNAVAILABLE");
    assert.equal(z.value, null);
  }
  assert.match(ok.boundaryWarning, /not source localization/i);

  const mismatch = adapters.adaptEegBandPayload({
    band: "alpha",
    unit: "uV^2",
    values: [{ zone: "frontal", value: 0.4 }],
  });
  assert.equal(mismatch.status, "UNIT_MISMATCH");
  assert.equal(mismatch.unitMismatch, true);
  assert.equal(mismatch.zones.length, 0);
  const mismatchHtml = inspector.renderEegBandLegend(mismatch);
  assert.match(mismatchHtml, /UNIT MISMATCH/);
  assert.match(mismatchHtml, /uV\^2/);
});

test("Connectome adapter validates signed edges, enforces 0.30 floor, flags unit mismatch, and handles minimal #704 selection", () => {
  const valid = adapters.adaptConnectomePayload({
    dataset: "ds006644",
    subject: "sub-01",
    threshold: 0.1, // below export floor 0.30
    unit: "Pearson r",
    selectedLabel: "L",
    graph: {
      centroids: [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
      labels: ["L", "R", "M"],
      edges: [
        { source: 0, target: 1, weight: -0.65 },
        { source: 0, target: 2, weight: 0.45 },
        { source: 1, target: 2, weight: 0.2 }, // below 0.30 floor
      ],
    },
  });
  assert.equal(valid.status, "PRESENT");
  assert.equal(valid.threshold, 0.3);
  assert.equal(valid.displayedEdgeCount, 2);
  assert.equal(valid.positiveCount, 1);
  assert.equal(valid.negativeCount, 1);
  assert.equal(valid.selectedParcel.incidentEdges[0].weight, -0.65);
  assert.match(valid.boundaryWarning, /not causal tracts/i);

  const invalid = adapters.adaptConnectomePayload({
    unit: "Pearson r",
    graph: {
      centroids: [[1, 2, 3], [4, 5, 6]],
      labels: ["L", "R"],
      edges: [{ source: 0, target: 5, weight: 0.5 }],
    },
  });
  assert.equal(invalid.status, "UNAVAILABLE");
  assert.equal(invalid.graphValid, false);
  assert.equal(invalid.graphReason, "invalid_edge_entry");

  const undeclared = adapters.adaptConnectomePayload({
    graph: {
      centroids: [[1, 2, 3], [4, 5, 6]],
      labels: ["L", "R"],
      edges: [{ source: 0, target: 1, weight: 0.5 }],
    },
  });
  assert.equal(undeclared.status, "UNAVAILABLE");
  assert.equal(undeclared.graphValid, false);
  assert.equal(undeclared.graphReason, "unit_undeclared");
  assert.equal(undeclared.unit, null);

  const mismatch = adapters.adaptConnectomePayload({ unit: "mm", graph: { centroids: [[0, 0, 0]], labels: ["L"], edges: [] } });
  assert.equal(mismatch.status, "UNIT_MISMATCH");

  // Minimal #704 postMessage envelope { namespace: 'nts-atlas', frame: 'graph', type: 'selection', label }
  const minimal = adapters.adaptAtlasSelectionEvent({
    namespace: "nts-atlas",
    frame: "graph",
    type: "selection",
    label: "LH_Default_PFC_1",
  });
  assert.equal(minimal.view, "connectome");
  assert.equal(minimal.dataOrigin.code, "UNKNOWN");
  assert.equal(minimal.provenance.available, false);
  assert.equal(minimal.selectedEntity.label, "LH_Default_PFC_1");
  assert.equal(minimal.selectedEntity.valueStatus, "UNAVAILABLE");
});

test("Topology and anatomy adapters enforce alignment abstention and scientific boundaries", () => {
  const misaligned = adapters.adaptTopologyPayload({ available: true, aligned: false, cycles: 5 });
  assert.equal(misaligned.status, "UNAVAILABLE");
  assert.equal(misaligned.h1BirthPairs, null);

  const topo = adapters.adaptTopologyPayload({
    available: true,
    aligned: true,
    cycles: 3,
    layers: { betti: true, h1: true, phase: false },
    defects: { signed_winding: [1, -1, 0, 1] },
  });
  assert.equal(topo.status, "PRESENT");
  assert.equal(topo.h1BirthPairs, 3);
  assert.equal(topo.posWindings, 2);
  assert.equal(topo.negWindings, 1);
  assert.equal(topo.netWinding, 1);

  const anat = adapters.adaptAnatomySelection({ id: "hipp_l", label: "Hippocampus", category: "limbic", side: "left" });
  assert.equal(anat.status, "PRESENT");
  assert.equal(anat.valueStatus, "UNAVAILABLE");
  assert.match(anat.boundaryWarning, /not an individual scan/i);
});

test("Paired comparisons suppress CI without valid provenance + unit and refuse unit mismatches", () => {
  const model = contracts.adaptReadOnlyContracts({
    dataMode: "live", // must NOT be promoted to artifact_backed
    pairedComparisons: [
      {
        id: "valid_ci",
        label: "Valid CI comparison",
        baseline: 0.7,
        candidate: 0.5,
        unit: "nats",
        baseline_unit: "nats",
        candidate_unit: "nats",
        ci_low: -0.3,
        ci_high: -0.1,
        provenance_sha256: "abc123def456",
      },
      {
        id: "no_prov",
        label: "Missing provenance",
        baseline: 0.7,
        candidate: 0.5,
        unit: "nats",
        ci_low: -0.3,
        ci_high: -0.1,
      },
      {
        id: "no_unit",
        label: "Missing unit",
        baseline: 0.7,
        candidate: 0.5,
        ci_low: -0.3,
        ci_high: -0.1,
        provenance_sha256: "abc123",
      },
      {
        id: "unit_mismatch",
        label: "Mismatched units",
        baseline: 0.7,
        candidate: 0.5,
        baseline_unit: "nats",
        candidate_unit: "bits",
        ci_low: -0.3,
        ci_high: -0.1,
        provenance_sha256: "abc123",
      },
    ],
  });

  assert.equal(model.dataMode, "unknown");
  const byId = Object.fromEntries(model.pairedComparisons.map((item) => [item.id, item]));
  assert.equal(byId.valid_ci.ciValid, true);
  assert.equal(byId.no_prov.ciValid, false);
  assert.equal(byId.no_prov.ciSuppressedReason, "missing_provenance");
  assert.equal(byId.no_unit.ciValid, false);
  assert.equal(byId.no_unit.ciSuppressedReason, "missing_unit");
  assert.equal(byId.unit_mismatch.unitMismatch, true);
  assert.equal(byId.unit_mismatch.delta, null);
  assert.equal(byId.unit_mismatch.ciValid, false);

  const html = charts.renderPairedComparisonChart(model);
  assert.match(html, /CI suppressed: missing_provenance/);
  assert.match(html, /CI suppressed: missing_unit/);
  assert.match(html, /UNIT MISMATCH \(nats vs bits\)/);
});

test("Data-origin classification never treats live or unknown strings as measured artifacts", () => {
  assert.equal(adapters.classifyDataOrigin("artifact_backed").code, "ARTIFACT_BACKED");
  assert.equal(adapters.classifyDataOrigin("artifact_backed").isMeasuredArtifact, true);
  assert.equal(adapters.classifyDataOrigin("synthetic_fixture").code, "SYNTHETIC_FIXTURE");
  assert.equal(adapters.classifyDataOrigin("synthetic_fixture").isSynthetic, true);
  assert.equal(adapters.classifyDataOrigin("unavailable").code, "UNAVAILABLE");
  assert.equal(adapters.classifyDataOrigin("").code, "UNAVAILABLE");
  assert.equal(adapters.classifyDataOrigin("live").code, "UNKNOWN");
  assert.equal(adapters.classifyDataOrigin("live").isMeasuredArtifact, false);
  assert.equal(adapters.classifyDataOrigin("mystery_mode").code, "UNKNOWN");
});

test("SVG paired chart prevents text clipping for long labels, negative values, and extremes", () => {
  const longLabel = "Extremely_Long_Parcel_Comparison_Label_" + "X".repeat(90);
  const model = contracts.adaptReadOnlyContracts({
    dataMode: "synthetic_fixture",
    pairedComparisons: [
      {
        id: "neg_extreme",
        label: longLabel,
        delta: -0.179,
        unit: "nats",
        ci_low: -0.246,
        ci_high: -0.112,
        provenance_sha256: "sha_neg",
      },
      {
        id: "huge_val",
        label: "Large positive extreme",
        delta: 1.5e9,
        unit: "a.u.",
        provenance_sha256: "sha_huge",
      },
      {
        id: "tiny_val",
        label: "Tiny negative extreme",
        delta: -2.5e-7,
        unit: "a.u.",
        provenance_sha256: "sha_tiny",
      },
    ],
  });
  const html = charts.renderPairedComparisonChart(model);
  const vbMatch = html.match(/viewBox="0 0 (\d+) (\d+)"/);
  assert.ok(vbMatch, "expected SVG viewBox");
  const svgWidth = Number(vbMatch[1]);
  assert.ok(svgWidth >= 760, `expected widened viewBox >= 760, got ${svgWidth}`);

  const rightTexts = [...html.matchAll(/<text x="(\d+)" y="[^"]+" fill="#cbd5e1"[^>]*>([^<]+)<\/text>/g)];
  assert.equal(rightTexts.length, 3);
  for (const [, xStr, txt] of rightTexts) {
    const x = Number(xStr);
    const estEnd = x + txt.length * 7;
    assert.ok(estEnd <= svgWidth, `right numeric text "${txt}" may clip (end ${estEnd} > ${svgWidth})`);
  }
  assert.match(html, /…<\/text>/);
  assert.ok(html.includes(`<title>${longLabel} |`));
  assert.match(html, /1\.50e\+9/);
  assert.match(html, /-2\.50e-7/);
});

test("CSS fixes 5+1 surface card wrapping with explicit 3x2 / 2x3 / 1x6 breakpoints", () => {
  const css = readFileSync(
    new URL("../src/awareness_studio/web/static/sci_viz/sci_viz.css", import.meta.url),
    "utf8"
  );
  assert.doesNotMatch(css, /grid-template-columns:\s*repeat\(auto-fit,\s*minmax\(220px/);
  assert.match(css, /\.sv-grid-surfaces\s*\{[^}]*repeat\(3,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(css, /@media \(max-width:\s*859px\)[\s\S]*?repeat\(2,\s*minmax\(0,\s*1fr\)\)/);
  assert.match(css, /@media \(max-width:\s*559px\)[\s\S]*?grid-template-columns:\s*1fr/);
});

test("Inspector escapes untrusted text across anatomy, parcel, EEG, unit, and provenance fields", () => {
  const xssPayload = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "synthetic_fixture",
    dataset: "<img src=x onerror=alert(1)>",
    subject: "<script>evil()</script>",
    condition: "\" onmouseover=\"alert(2)",
    band: "alpha",
    eeg: {
      band: "alpha",
      unit: "relative power (0–1)",
      values: [{ zone: "<svg onload=alert(3)>", value: 0.5 }],
    },
    provenance: {
      schema_version: "<b>bad</b>",
      provenance_sha256: "<script>sha</script>",
      pipeline: "<a href=javascript:1>p</a>",
    },
  });
  const html = inspector.renderAtlasInspectorHtml(xssPayload);
  assert.ok(!html.includes("<img src=x onerror=alert(1)>"));
  assert.ok(!html.includes("<script>evil()</script>"));
  assert.ok(!html.includes("<svg onload=alert(3)>"));
  assert.ok(!html.includes("<script>sha</script>"));
  assert.match(html, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.match(html, /&lt;script&gt;evil\(\)&lt;\/script&gt;/);
  assert.match(html, /SYNTHETIC FIXTURE/);
  assert.match(html, /Reference anatomy is not an individual scan\./);
  assert.match(html, /Scalp projections are not source localization\./);
  assert.match(html, /Functional correlations are not causal tracts\./);
});

test("mountAtlasInspector handles CustomEvent, same-origin postMessage, reject cross-origin, and destroy cleanup", () => {
  const listeners = new Map();
  const dispatched = [];
  const fakeTarget = {
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      if (listeners.has(type)) listeners.get(type).delete(fn);
    },
    dispatchEvent(evt) {
      dispatched.push(evt);
      const set = listeners.get(evt.type);
      if (set) {
        for (const fn of set) fn(evt);
      }
      return true;
    },
  };
  const fakeContainer = {
    innerHTML: "",
    addEventListener() {},
    removeEventListener() {},
  };

  const updates = [];
  const ctrl = mount.mountAtlasInspector(fakeContainer, {
    mode: "fixture",
    eventTarget: fakeTarget,
    listenPostMessage: true,
    allowedOrigin: "https://nts.local",
    onSelectionChange: (m) => updates.push(m.view),
  });
  assert.equal(ctrl.getModel().view, "eeg");
  assert.equal(ctrl.getModel().dataOrigin.code, "SYNTHETIC_FIXTURE");
  assert.match(fakeContainer.innerHTML, /nts-atlas-inspector/);

  // CustomEvent updates selection
  fakeTarget.dispatchEvent({
    type: mount.EVENT_ATLAS_SELECTION,
    detail: adapters.ATLAS_SYNTHETIC_FIXTURES.connectome,
  });
  assert.equal(ctrl.getModel().view, "connectome");
  assert.match(fakeContainer.innerHTML, /LH_Default_PFC_1/);

  // Cross-origin postMessage must be ignored
  fakeTarget.dispatchEvent({
    type: "message",
    origin: "https://evil.example",
    data: { namespace: "nts-atlas", frame: "anatomy", type: "selected", id: "evil", label: "Evil" },
  });
  assert.equal(ctrl.getModel().view, "connectome");

  // Same-origin valid nts-atlas postMessage updates view
  fakeTarget.dispatchEvent({
    type: "message",
    origin: "https://nts.local",
    data: { namespace: "nts-atlas", frame: "anatomy", type: "selected", id: "hipp_l", label: "Hippocampus" },
  });
  assert.equal(ctrl.getModel().view, "anatomy");
  assert.equal(ctrl.getModel().selectedEntity.label, "Hippocampus");

  // Destroy removes listeners and clears container
  ctrl.destroy();
  assert.equal(fakeContainer.innerHTML, "");
  assert.equal(ctrl.getModel(), null);
  assert.equal(listeners.get(mount.EVENT_ATLAS_SELECTION).size, 0);
  assert.equal(listeners.get("message").size, 0);
  assert.ok(updates.length >= 3);
  assert.ok(dispatched.some((e) => e.type === mount.EVENT_INSPECTOR_STATE));
});

test("Value-kind distinguishes MEASURED, DERIVED, REFERENCE_GEOMETRY, and UNAVAILABLE", () => {
  const measured = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "artifact_backed",
    value_kind: "measured",
    band: "alpha",
    eeg: { band: "alpha", values: [{ zone: "frontal", value: 0.4 }] },
  });
  assert.equal(measured.selectedEntity.valueKind, "MEASURED");
  assert.match(inspector.renderSelectedEntityCard(measured), /MEASURED/);

  const derived = adapters.adaptAtlasSelectionEvent(adapters.ATLAS_SYNTHETIC_FIXTURES.eeg);
  assert.equal(derived.selectedEntity.valueKind, "DERIVED");
  assert.match(inspector.renderSelectedEntityCard(derived), /DERIVED/);

  const refGeom = adapters.adaptAtlasSelectionEvent(adapters.ATLAS_SYNTHETIC_FIXTURES.anatomy);
  assert.equal(refGeom.selectedEntity.valueKind, "REFERENCE_GEOMETRY");
  assert.match(inspector.renderSelectedEntityCard(refGeom), /REFERENCE GEOMETRY/);

  const unavail = adapters.adaptAtlasSelectionEvent({ view: "eeg", band: "alpha", eeg: { band: "alpha", values: [] } });
  assert.equal(unavail.selectedEntity.valueKind, "UNAVAILABLE");
});

test("Per-selection metric identity, recording, preprocessing version, and coordinate frame render or stay UNAVAILABLE", () => {
  const rich = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "synthetic_fixture",
    metric_id: "scalp_zone_rel_band_power",
    metric_label: "Relative scalp-zone alpha power",
    dataset: "ds005620_syn",
    subject: "sub-SYN01",
    recording_id: "rec-01-awake",
    condition: "awake",
    preprocessing_version: "prep-v2.1.0",
    coordinate_frame: { id: "fsaverage5_scalp_projection", label: "Custom fsaverage5 label" },
    band: "alpha",
    eeg: { band: "alpha", values: [{ zone: "occipital", value: 0.61 }] },
    provenance: {
      schema_version: "NTS.AtlasSelectionPayload.v2",
      provenance_sha256: "abc1234567890def",
      pipeline: "syn_pipe",
      preprocessing_version: "prep-v2.1.0",
      exported_at: "2026-12-31T00:00:00Z",
    },
  });
  const richHtml = inspector.renderSelectedEntityCard(rich);
  assert.match(richHtml, /Relative scalp-zone alpha power/);
  assert.match(richHtml, /scalp_zone_rel_band_power/);
  assert.match(richHtml, /rec-01-awake/);
  assert.match(richHtml, /prep-v2\.1\.0/);
  assert.match(richHtml, /Custom fsaverage5 label/);

  const sparse = adapters.adaptAtlasSelectionEvent({ view: "eeg", band: "alpha", eeg: { band: "alpha", values: [] } });
  assert.equal(sparse.context.metricId, null);
  assert.equal(sparse.context.recording, null);
  assert.equal(sparse.context.preprocessingVersion, null);
  const sparseHtml = inspector.renderSelectedEntityCard(sparse);
  assert.match(sparseHtml, /<dt>Metric Identity<\/dt><dd class="sv-id-text">UNAVAILABLE<\/dd>/);
  assert.match(sparseHtml, /<dt>Preprocessing Version<\/dt><dd class="sv-id-text">UNAVAILABLE<\/dd>/);
});

test("Paired uncertainty renders only for valid paired estimates with interval, provenance, and unit", () => {
  const base = {
    view: "eeg",
    dataMode: "synthetic_fixture",
    band: "alpha",
    eeg: { band: "alpha", unit: "relative power (0–1)", values: [{ zone: "frontal", value: 0.4 }] },
    provenance: { provenance_sha256: "deadbeef1234", schema_version: "v2" },
  };
  const ok = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: {
      is_paired: true,
      baseline: 0.45,
      candidate: 0.35,
      delta: -0.1,
      ci_low: -0.15,
      ci_high: -0.05,
      interval_label: "95% CI",
      unit: "relative power (0–1)",
    },
  });
  assert.equal(ok.uncertainty.valid, true);
  assert.match(inspector.renderSelectedEntityCard(ok), /95% CI \[-0\.150, -0\.050\]/);

  const unpaired = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: { is_paired: false, delta: -0.1, ci_low: -0.15, ci_high: -0.05, interval_label: "95% CI" },
  });
  assert.equal(unpaired.uncertainty.valid, false);
  assert.equal(unpaired.uncertainty.suppressedReason, "not_paired_estimate");
  assert.match(inspector.renderSelectedEntityCard(unpaired), /suppressed: not_paired_estimate/);

  const badBounds = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: { is_paired: true, delta: 0.2, ci_low: -0.15, ci_high: -0.05, interval_label: "95% CI" },
  });
  assert.equal(badBounds.uncertainty.valid, false);
  assert.equal(badBounds.uncertainty.suppressedReason, "invalid_interval_order");

  const noProv = adapters.adaptAtlasSelectionEvent({
    ...base,
    provenance: {},
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.15, ci_high: -0.05, interval_label: "95% CI" },
  });
  assert.equal(noProv.uncertainty.valid, false);
  assert.equal(noProv.uncertainty.suppressedReason, "missing_provenance");
});

test("Duplicate EEG zone labels and duplicate connectome parcel labels abstain as UNAVAILABLE", () => {
  const dupEeg = adapters.adaptEegBandPayload({
    band: "alpha",
    values: [
      { zone: "frontal", value: 0.3 },
      { zone: "Frontal", value: 0.7 },
    ],
  });
  assert.equal(dupEeg.status, "UNAVAILABLE");
  assert.equal(dupEeg.missingReason, "duplicate_zone_labels");
  assert.deepEqual(dupEeg.zones, []);

  const dupGraph = adapters.validateConnectomeGraph({
    centroids: [[0, 0, 0], [1, 1, 1]],
    labels: ["LH_PFC", "lh_pfc"],
    edges: [{ source: 0, target: 1, weight: 0.5 }],
  });
  assert.equal(dupGraph.valid, false);
  assert.equal(dupGraph.reason, "duplicate_parcel_labels");

  const model = adapters.adaptAtlasSelectionEvent({
    view: "connectome",
    connectome: {
      unit: "Pearson r",
      selectedLabel: "LH_PFC",
      graph: {
        centroids: [[0, 0, 0], [1, 1, 1]],
        labels: ["LH_PFC", "LH_PFC"],
        edges: [{ source: 0, target: 1, weight: 0.5 }],
      },
    },
  });
  assert.equal(model.selectedEntity.valueKind, "UNAVAILABLE");
  assert.equal(model.selectedEntity.missingReason, "duplicate_parcel_labels");
});

test("Unverified identity and outer-vs-nested subject/condition conflicts suppress value and uncertainty", () => {
  const unverified = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    identity_verified: false,
    band: "alpha",
    eeg: { band: "alpha", values: [{ zone: "frontal", value: 0.5 }] },
    provenance: { provenance_sha256: "abc123" },
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0.0, interval_label: "95% CI" },
  });
  assert.equal(unverified.identityStatus, "UNVERIFIED");
  assert.equal(unverified.selectedEntity.value, null);
  assert.equal(unverified.selectedEntity.valueKind, "UNAVAILABLE");
  assert.equal(unverified.uncertainty.valid, false);
  assert.match(inspector.renderSelectedEntityCard(unverified), /UNVERIFIED IDENTITY/);

  const conflict = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    subject: "sub-01",
    condition: "awake",
    band: "alpha",
    eeg: { subject: "sub-02", condition: "awake", band: "alpha", values: [{ zone: "frontal", value: 0.5 }] },
    provenance: { provenance_sha256: "abc123" },
  });
  assert.equal(conflict.identityStatus, "CONFLICT");
  assert.equal(conflict.selectedEntity.value, null);
  assert.equal(conflict.selectedEntity.valueKind, "UNAVAILABLE");
  assert.match(inspector.renderSelectedEntityCard(conflict), /IDENTITY CONFLICT/);
});

test("Conflicting provenance between outer and nested payloads suppresses value and uncertainty", () => {
  const model = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "artifact_backed",
    band: "alpha",
    provenance: { provenance_sha256: "sha_outer_111", preprocessing_version: "v1" },
    eeg: {
      band: "alpha",
      values: [{ zone: "frontal", value: 0.6 }],
      provenance: { provenance_sha256: "sha_inner_222", preprocessing_version: "v2" },
    },
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0.0, interval_label: "95% CI" },
  });
  assert.equal(model.provenance.conflict, true);
  assert.equal(model.provenance.status, "CONFLICT");
  assert.ok(model.provenance.conflictFields.includes("provenance_sha256"));
  assert.ok(model.provenance.conflictFields.includes("preprocessing_version"));
  assert.equal(model.selectedEntity.value, null);
  assert.equal(model.selectedEntity.valueKind, "UNAVAILABLE");
  assert.equal(model.selectedEntity.valueStatus, "PROVENANCE_CONFLICT");
  assert.equal(model.uncertainty.valid, false);
  const html = inspector.renderSelectedEntityCard(model);
  assert.match(html, /PROVENANCE CONFLICT/);
});

test("Selection clearing via clearSelection(), setSelection(null), and CustomEvent leaves zero stale data", () => {
  const listeners = new Map();
  const fakeTarget = {
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      if (listeners.has(type)) listeners.get(type).delete(fn);
    },
    dispatchEvent(evt) {
      const set = listeners.get(evt.type);
      if (set) for (const fn of set) fn(evt);
      return true;
    },
  };
  const fakeContainer = { innerHTML: "", addEventListener() {}, removeEventListener() {} };
  const ctrl = mount.mountAtlasInspector(fakeContainer, { mode: "fixture", eventTarget: fakeTarget });
  assert.match(fakeContainer.innerHTML, /sub-SYN01/);

  ctrl.clearSelection();
  assert.equal(ctrl.getModel().cleared, true);
  assert.equal(ctrl.getModel().selectedEntity.value, null);
  assert.ok(!fakeContainer.innerHTML.includes("sub-SYN01"));
  assert.match(fakeContainer.innerHTML, /No active selection/);

  ctrl.setSelection(adapters.ATLAS_SYNTHETIC_FIXTURES.connectome);
  assert.match(fakeContainer.innerHTML, /LH_Default_PFC_1/);
  fakeTarget.dispatchEvent({ type: mount.EVENT_ATLAS_SELECTION, detail: { clear: true } });
  assert.equal(ctrl.getModel().cleared, true);
  assert.ok(!fakeContainer.innerHTML.includes("LH_Default_PFC_1"));

  ctrl.setSelection(adapters.ATLAS_SYNTHETIC_FIXTURES.eeg);
  fakeTarget.dispatchEvent({ type: mount.EVENT_ATLAS_SELECTION, detail: null });
  assert.equal(ctrl.getModel().cleared, true);
  assert.ok(!fakeContainer.innerHTML.includes("sub-SYN01"));

  ctrl.destroy();
});

test("Selection switching handles anatomy, EEG, connectome, missing band, and #705 parcel clear", () => {
  const fakeContainer = { innerHTML: "", addEventListener() {}, removeEventListener() {} };
  const ctrl = mount.mountAtlasInspector(fakeContainer, { mode: "empty" });

  ctrl.setSelection(adapters.ATLAS_SYNTHETIC_FIXTURES.anatomy);
  assert.equal(ctrl.getModel().view, "anatomy");
  assert.equal(ctrl.getModel().selectedEntity.valueKind, "REFERENCE_GEOMETRY");

  ctrl.setSelection(adapters.ATLAS_SYNTHETIC_FIXTURES.eeg);
  assert.equal(ctrl.getModel().view, "eeg");
  assert.equal(ctrl.getModel().context.source, "ds005620_synthetic_fixture");
  assert.match(fakeContainer.innerHTML, /Sedated · Beta \(Missing Band\)/);

  ctrl.setSelection({
    namespace: "nts-atlas",
    frame: "data",
    type: "state",
    state: { view: "eeg", subject: "sub-02", condition: "awake", band: "beta", requestId: 2 },
    available: false,
    values: [],
    unit: "relative power (0–1)",
  });
  assert.equal(ctrl.getModel().selectedEntity.valueStatus, "UNAVAILABLE");
  assert.equal(ctrl.getModel().selectedEntity.value, null);

  ctrl.setSelection({
    namespace: "nts-atlas",
    frame: "graph",
    type: "selection",
    unit: "correlation",
    label: "17Networks_LH_DefaultA_PFCm_1",
    index: 0,
    subject: "sub-02",
    threshold: 0.3,
    requestId: 3,
    graph: {
      centroids: [[1, 2, 3], [4, 5, 6]],
      labels: ["17Networks_LH_DefaultA_PFCm_1", "17Networks_RH_ContA_PFCl_1"],
      edges: [{ source: 0, target: 1, weight: -0.55 }],
    },
  });
  assert.equal(ctrl.getModel().selectedEntity.label, "17Networks_LH_DefaultA_PFCm_1");
  assert.equal(ctrl.getModel().selectedEntity.value, -0.55);

  // #705 parcel clear envelope
  ctrl.setSelection({
    namespace: "nts-atlas",
    frame: "graph",
    type: "selection",
    unit: "correlation",
    label: "",
    index: null,
    subject: "sub-02",
    threshold: 0.3,
    requestId: 4,
    graph: {
      centroids: [[1, 2, 3], [4, 5, 6]],
      labels: ["17Networks_LH_DefaultA_PFCm_1", "17Networks_RH_ContA_PFCl_1"],
      edges: [{ source: 0, target: 1, weight: -0.55 }],
    },
  });
  assert.equal(ctrl.getModel().selectedEntity.label, "No parcel selected");
  assert.equal(ctrl.getModel().selectedEntity.value, null);
  assert.equal(ctrl.getModel().selectedEntity.missingReason, "parcel_selection_cleared");

  ctrl.destroy();
});

test("Stale requestId responses are dropped without overwriting newer selection", () => {
  const dropped = [];
  const fakeContainer = { innerHTML: "", addEventListener() {}, removeEventListener() {} };
  const ctrl = mount.mountAtlasInspector(fakeContainer, {
    mode: "empty",
    onStaleDropped: (raw, latest) => dropped.push({ got: raw.requestId ?? raw.state?.requestId, latest }),
  });

  ctrl.setSelection({
    view: "eeg",
    requestId: 5,
    subject: "sub-NEW",
    band: "alpha",
    eeg: { band: "alpha", unit: "relative power (0–1)", values: [{ zone: "frontal", value: 0.65 }] },
  });
  assert.equal(ctrl.getModel().context.subject, "sub-NEW");

  // Late response with lower requestId must be ignored
  ctrl.setSelection({
    namespace: "nts-atlas",
    frame: "data",
    type: "state",
    state: { view: "eeg", subject: "sub-OLD", condition: "awake", band: "alpha", requestId: 3 },
    available: true,
    unit: "relative power (0–1)",
    values: [{ zone: "frontal", value: 0.11 }],
  });
  assert.equal(ctrl.getModel().context.subject, "sub-NEW");
  assert.equal(ctrl.getDroppedStaleCount(), 1);
  assert.equal(dropped[0].got, 3);
  assert.equal(dropped[0].latest, 5);
  assert.ok(!fakeContainer.innerHTML.includes("sub-OLD"));

  ctrl.clearSelection({ requestId: 6 });
  ctrl.setSelection({ view: "eeg", requestId: 5, subject: "sub-LATE" });
  assert.equal(ctrl.getModel().cleared, true);
  assert.equal(ctrl.getDroppedStaleCount(), 2);
  ctrl.setSelection({ view: "eeg", subject: "unversioned" });
  assert.equal(ctrl.getModel().cleared, true);
  assert.equal(ctrl.getDroppedStaleCount(), 3);

  ctrl.destroy();
});

test("Paired uncertainty enforces compatible metric, subject, conditions, and units", () => {
  const base = {
    view: "eeg",
    dataMode: "synthetic_fixture",
    subject: "sub-01",
    metric_id: "scalp_zone_rel_band_power",
    band: "alpha",
    eeg: { band: "alpha", unit: "relative power (0–1)", values: [{ zone: "frontal", value: 0.4 }] },
    provenance: { provenance_sha256: "sha_ok_1234", schema_version: "v2" },
  };
  const valid = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: {
      is_paired: true,
      baseline: 0.45,
      candidate: 0.35,
      baseline_unit: "relative power (0–1)",
      candidate_unit: "relative power (0–1)",
      baseline_subject: "sub-01",
      candidate_subject: "sub-01",
      baseline_condition: "awake",
      candidate_condition: "sedated",
      metric_id: "scalp_zone_rel_band_power",
      ci_low: -0.16,
      ci_high: -0.04,
      interval_label: "95% CI",
      unit: "relative power (0–1)",
    },
  });
  assert.equal(valid.uncertainty.valid, true);
  assert.equal(valid.uncertainty.contrastLabel, "awake → sedated");
  assert.match(inspector.renderSelectedEntityCard(valid), /awake → sedated/);

  const metricMismatch = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0, interval_label: "95% CI", metric_id: "other_metric" },
  });
  assert.equal(metricMismatch.uncertainty.suppressedReason, "incompatible_paired_metric");

  const subjMismatch = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0, interval_label: "95% CI", baseline_subject: "sub-01", candidate_subject: "sub-02" },
  });
  assert.equal(subjMismatch.uncertainty.suppressedReason, "incompatible_paired_subject");

  const sameCond = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0, interval_label: "95% CI", baseline_condition: "awake", candidate_condition: "Awake" },
  });
  assert.equal(sameCond.uncertainty.suppressedReason, "identical_paired_conditions");

  const unitMismatch = adapters.adaptAtlasSelectionEvent({
    ...base,
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0, interval_label: "95% CI", unit: "dB" },
  });
  assert.equal(unitMismatch.uncertainty.suppressedReason, "unit_mismatch");
});

test("Comparison small multiples share fixed scales and refuse cross-frame or unit-mismatched sets", () => {
  const eegCmp = adapters.adaptComparisonSmallMultiples(
    adapters.ATLAS_SYNTHETIC_FIXTURES.eeg.comparisons,
    "eeg",
    "fsaverage5_scalp_projection"
  );
  assert.equal(eegCmp.present, true);
  assert.equal(eegCmp.comparable, true);
  assert.equal(eegCmp.scaleMin, 0);
  assert.equal(eegCmp.scaleMax, 1);
  assert.equal(eegCmp.items.length, 3);
  assert.equal(eegCmp.items[2].status, "UNAVAILABLE");

  const crossFrame = adapters.adaptComparisonSmallMultiples([
    { id: "a", view: "eeg", unit: "relative power (0–1)", values: [] },
    { id: "b", view: "connectome", unit: "Pearson r" },
  ], "eeg", "fsaverage5_scalp_projection");
  assert.equal(crossFrame.comparable, false);
  assert.equal(crossFrame.reason, "cross_frame_comparison_unsupported");
  const refusedHtml = inspector.renderComparisonSmallMultiples({ comparisons: crossFrame });
  assert.match(refusedHtml, /REFUSED/);
  assert.match(refusedHtml, /Cross-frame overlays\/comparisons are unsupported/);

  const badUnit = adapters.adaptComparisonSmallMultiples([
    { id: "a", view: "eeg", unit: "relative power (0–1)", values: [] },
    { id: "b", view: "eeg", unit: "uV^2", values: [] },
  ], "eeg", "fsaverage5_scalp_projection");
  assert.equal(badUnit.comparable, false);
  assert.equal(badUnit.reason, "unit_mismatch");

  const undeclaredUnit = adapters.adaptComparisonSmallMultiples([
    { id: "a", view: "eeg", values: [] },
    { id: "b", view: "eeg", unit: "relative power (0–1)", values: [] },
  ], "eeg", "fsaverage5_scalp_projection");
  assert.equal(undeclaredUnit.comparable, false);
  assert.equal(undeclaredUnit.reason, "unit_undeclared");

  // Filter toggle via delegated click handler
  const fakeListeners = new Map();
  const fakeContainer = {
    innerHTML: "",
    addEventListener(t, fn) { fakeListeners.set(t, fn); },
    removeEventListener(t) { fakeListeners.delete(t); },
  };
  const ctrl = mount.mountAtlasInspector(fakeContainer, { mode: "fixture" });
  assert.match(fakeContainer.innerHTML, /data-compare-id="awake_alpha"/);
  assert.match(fakeContainer.innerHTML, /data-compare-id="sedated_alpha"/);
  fakeListeners.get("click")({
    target: { closest: () => ({ getAttribute: () => "sedated_alpha" }) },
  });
  assert.ok(!fakeContainer.innerHTML.includes('data-compare-id="awake_alpha"'));
  assert.match(fakeContainer.innerHTML, /data-compare-id="sedated_alpha"/);
  ctrl.destroy();
});

test("Long parcel identifiers and narrow-panel CSS container queries prevent cramped slivers", () => {
  const longModel = adapters.adaptAtlasSelectionEvent(adapters.ATLAS_SYNTHETIC_FIXTURES.long_parcel_connectome);
  assert.equal(longModel.selectedEntity.label, "17Networks_LH_DefaultA_PFCm_1");
  const html = inspector.renderAtlasInspectorHtml(longModel);
  assert.match(html, /class="sv-id-text">17Networks_LH_DefaultA_PFCm_1/);
  assert.match(html, /title="00000000000000000000000000000000000000000000000000000000longfc01"/);

  const css = readFileSync(
    new URL("../src/awareness_studio/web/static/sci_viz/sci_viz.css", import.meta.url),
    "utf8"
  );
  assert.match(css, /container-name:\s*sv-inspector/);
  assert.match(css, /@container sv-inspector \(max-width:\s*440px\)/);
  assert.match(css, /@container sv-inspector \(max-width:\s*280px\)/);
  assert.match(css, /\.sv-id-text\s*\{[^}]*overflow-wrap:\s*anywhere/);
});

test("Outer vs nested recording_id, metric_id, and preprocessing_version conflicts fail closed", () => {
  const baseProv = { provenance_sha256: "sha_ok_9999", schema_version: "v2", preprocessing_version: "prep-v1" };
  const baseUnc = {
    is_paired: true,
    baseline: 0.45,
    candidate: 0.35,
    ci_low: -0.15,
    ci_high: -0.05,
    interval_label: "95% CI",
    unit: "relative power (0–1)",
  };

  const recConflict = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "artifact_backed",
    recording_id: "rec-01-awake",
    metric_id: "scalp_zone_rel_band_power",
    preprocessing_version: "prep-v1",
    band: "alpha",
    eeg: {
      band: "alpha",
      recording_id: "rec-02-sedated",
      unit: "relative power (0–1)",
      values: [{ zone: "frontal", value: 0.55 }],
    },
    provenance: baseProv,
    uncertainty: baseUnc,
  });
  assert.equal(recConflict.identityStatus, "CONFLICT");
  assert.equal(recConflict.selectedEntity.value, null);
  assert.equal(recConflict.selectedEntity.valueKind, "UNAVAILABLE");
  assert.match(recConflict.selectedEntity.missingReason, /recording_id/);
  assert.equal(recConflict.uncertainty.valid, false);
  assert.match(inspector.renderSelectedEntityCard(recConflict), /IDENTITY CONFLICT/);

  const metricAndPrepConflict = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "artifact_backed",
    metric_id: "metric_a",
    preprocessing_version: "prep-v1",
    band: "alpha",
    eeg: {
      band: "alpha",
      metric_id: "metric_b",
      preprocessing_version: "prep-v2",
      unit: "relative power (0–1)",
      values: [{ zone: "frontal", value: 0.44 }],
    },
    provenance: baseProv,
    uncertainty: baseUnc,
  });
  assert.equal(metricAndPrepConflict.identityStatus, "CONFLICT");
  assert.equal(metricAndPrepConflict.selectedEntity.value, null);
  assert.match(metricAndPrepConflict.selectedEntity.missingReason, /metric_id/);
  assert.match(metricAndPrepConflict.selectedEntity.missingReason, /preprocessing_version/);
  assert.equal(metricAndPrepConflict.uncertainty.valid, false);
});

test("Explicit incompatible coordinate-frame declarations fail closed and suppress comparisons/uncertainty", () => {
  const baseProv = { provenance_sha256: "sha_cf_1234", schema_version: "v2", preprocessing_version: "prep-v1" };
  const eegWithMniObj = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    dataMode: "synthetic_fixture",
    coordinate_frame: { id: "mni_schaefer100_centroids", label: "MNI centroids" },
    band: "alpha",
    eeg: { band: "alpha", unit: "relative power (0–1)", values: [{ zone: "frontal", value: 0.42 }] },
    comparisons: adapters.ATLAS_SYNTHETIC_FIXTURES.eeg.comparisons,
    provenance: baseProv,
    uncertainty: { is_paired: true, delta: -0.1, ci_low: -0.2, ci_high: 0, interval_label: "95% CI", unit: "relative power (0–1)" },
  });
  assert.equal(eegWithMniObj.coordinateFrame.status, "CONFLICT");
  assert.equal(eegWithMniObj.selectedEntity.valueStatus, "COORDINATE_FRAME_CONFLICT");
  assert.equal(eegWithMniObj.selectedEntity.value, null);
  assert.equal(eegWithMniObj.selectedEntity.valueKind, "UNAVAILABLE");
  assert.equal(eegWithMniObj.uncertainty.valid, false);
  assert.equal(eegWithMniObj.comparisons.comparable, false);
  assert.match(inspector.renderSelectedEntityCard(eegWithMniObj), /COORDINATE FRAME CONFLICT/);

  const connWithFsavgStr = adapters.adaptAtlasSelectionEvent({
    view: "connectome",
    coordinate_frame: "fsaverage5_scalp_projection",
    connectome: adapters.ATLAS_SYNTHETIC_FIXTURES.connectome.connectome,
  });
  assert.equal(connWithFsavgStr.selectedEntity.valueStatus, "COORDINATE_FRAME_CONFLICT");
  assert.equal(connWithFsavgStr.selectedEntity.value, null);

  const outerNestedMismatch = adapters.adaptAtlasSelectionEvent({
    view: "eeg",
    coordinate_frame: { id: "fsaverage5_scalp_projection", label: "fsaverage5" },
    eeg: {
      band: "alpha",
      coordinate_frame: { id: "reference_glb", label: "Reference GLB" },
      unit: "relative power (0–1)",
      values: [{ zone: "frontal", value: 0.4 }],
    },
  });
  assert.equal(outerNestedMismatch.selectedEntity.valueStatus, "COORDINATE_FRAME_CONFLICT");
  assert.equal(outerNestedMismatch.selectedEntity.value, null);
});

test("Cross-selection switching retains zero stale labels, values, comparisons, or uncertainty", () => {
  const fakeContainer = { innerHTML: "", addEventListener() {}, removeEventListener() {} };
  const ctrl = mount.mountAtlasInspector(fakeContainer, { mode: "empty" });

  // 1. Rich EEG with comparisons + valid paired uncertainty
  ctrl.setSelection({
    ...adapters.ATLAS_SYNTHETIC_FIXTURES.eeg,
    provenance: {
      schema_version: "NTS.AtlasSelectionPayload.v2",
      provenance_sha256: "sha_iso_0001",
      pipeline: "syn",
      preprocessing_version: "synthetic-eeg-v1",
    },
    uncertainty: {
      is_paired: true,
      baseline: 0.5,
      candidate: 0.4,
      ci_low: -0.15,
      ci_high: -0.05,
      interval_label: "95% CI",
      baseline_condition: "awake",
      candidate_condition: "sedated",
      unit: "relative power (0–1)",
    },
  });
  assert.match(fakeContainer.innerHTML, /Awake · Alpha/);
  assert.match(fakeContainer.innerHTML, /awake → sedated/);

  // 2. Switch to Connectome Parcel A
  ctrl.setSelection(adapters.ATLAS_SYNTHETIC_FIXTURES.long_parcel_connectome);
  assert.ok(fakeContainer.innerHTML.includes("17Networks_LH_DefaultA_PFCm_1"));
  assert.ok(!fakeContainer.innerHTML.includes("Awake · Alpha"));
  assert.ok(!fakeContainer.innerHTML.includes("awake → sedated"));
  assert.equal(ctrl.getModel().uncertainty.valid, false);
  assert.equal(ctrl.getModel().comparisons.present, false);

  // 3. Switch to missing EEG beta band
  ctrl.setSelection({
    view: "eeg",
    dataMode: "synthetic_fixture",
    subject: "sub-MISSING",
    band: "beta",
    eeg: { band: "beta", available: false, unit: "relative power (0–1)", values: [] },
  });
  assert.ok(!fakeContainer.innerHTML.includes("17Networks_LH_DefaultA_PFCm_1"));
  assert.equal(ctrl.getModel().selectedEntity.value, null);
  assert.equal(ctrl.getModel().selectedEntity.valueStatus, "UNAVAILABLE");

  // 4. Switch to Topology, then clear
  ctrl.setSelection(adapters.ATLAS_SYNTHETIC_FIXTURES.topology);
  assert.ok(!fakeContainer.innerHTML.includes("sub-MISSING"));
  assert.equal(ctrl.getModel().view, "topology");
  ctrl.clearSelection();
  assert.equal(ctrl.getModel().cleared, true);
  assert.ok(!fakeContainer.innerHTML.includes("Sensor winding"));
  assert.match(fakeContainer.innerHTML, /No active selection/);

  ctrl.destroy();
});
