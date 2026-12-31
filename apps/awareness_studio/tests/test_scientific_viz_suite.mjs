import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const contracts = require("../src/awareness_studio/web/static/sci_viz/contracts.js");
const charts = require("../src/awareness_studio/web/static/sci_viz/charts.js");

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
