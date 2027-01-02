import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const model = require("../src/awareness_studio/web/static/workstation_presentation/presentation_model.js");
const view = require("../src/awareness_studio/web/static/workstation_presentation/presentation_view.js");
const mount = require("../src/awareness_studio/web/static/workstation_presentation/presentation_mount.js");

test("all 5 views enforce honest distinct visual semantics and boundaries", () => {
  assert.deepEqual(model.VIEW_ORDER, ["anatomy", "connectome", "eeg", "topology", "mapper"]);
  assert.match(model.VIEWS.anatomy.boundaryNote, /not an individual scan/i);
  assert.match(model.VIEWS.connectome.boundaryNote, /not anatomical white-matter tracts/i);
  assert.match(model.VIEWS.eeg.boundaryNote, /not cortical source localization/i);
  assert.match(model.VIEWS.topology.boundaryNote, /not traced cycles/i);
  assert.match(model.VIEWS.mapper.boundaryNote, /non-spatial/i);
  assert.equal(model.VIEWS.mapper.cameraSupported, false);
});

test("camera presets disable on non-spatial Mapper and overlays filter strictly by view", () => {
  const mapperState = model.normalizePresentationState({
    view: "mapper",
    activeCameraPreset: "anterior",
    activeOverlays: ["cortex_surface", "cluster_edges"],
  });
  assert.equal(mapperState.activeCameraPreset, null);
  assert.deepEqual(mapperState.activeOverlays, ["cluster_edges"]);
  const html = view.renderWorkstationHtml(mapperState);
  assert.match(html, /data-wp-camera="anterior" disabled/);
  assert.match(html, /Non-spatial/);
});

test("data-origin classification never treats live or unknown strings as artifact-backed", () => {
  assert.equal(model.classifyDataOrigin("artifact_backed").code, "ARTIFACT_BACKED");
  assert.equal(model.classifyDataOrigin("synthetic_fixture").code, "SYNTHETIC_FIXTURE");
  assert.equal(model.classifyDataOrigin("unavailable").code, "UNAVAILABLE");
  assert.equal(model.classifyDataOrigin("live").code, "UNKNOWN");
  assert.equal(model.classifyDataOrigin("mystery").code, "UNKNOWN");
});

test("missing values stay UNAVAILABLE and never become zero", () => {
  const state = model.normalizePresentationState({
    view: "eeg",
    dataMode: "synthetic_fixture",
    selectedEntity: { label: "Occipital", value: null, unit: "relative power (0–1)" },
    legendRows: [
      { label: "Frontal", value: 0.2 },
      { label: "Temporal", value: null, missingReason: "rejected" },
    ],
  });
  assert.equal(state.selectedEntity.value, null);
  assert.equal(state.legendRows[1].status, "UNAVAILABLE");
  const html = view.renderWorkstationHtml(state);
  assert.match(html, /UNAVAILABLE/);
  assert.doesNotMatch(html, /0\.000 relative power/);

  const noUnit = model.normalizePresentationState({
    view: "connectome",
    selectedEntity: { label: "P1", value: 0.5 },
  });
  assert.equal(noUnit.selectedEntity.value, null);
  assert.equal(noUnit.selectedEntity.missingReason, "unit_undeclared");
});

test("XSS / untrusted strings are escaped and governance locks are rendered", () => {
  const state = model.normalizePresentationState({
    view: "connectome",
    dataMode: "synthetic_fixture",
    selectedEntity: {
      label: "<img src=x onerror=alert(1)>",
      dataset: "<script>bad()</script>",
      provenanceSha: "<svg onload=alert(2)>",
    },
  });
  const html = view.renderWorkstationHtml(state);
  assert.ok(!html.includes("<img src=x onerror=alert(1)>"));
  assert.ok(!html.includes("<script>bad()</script>"));
  assert.ok(!html.includes("<svg onload=alert(2)>"));
  assert.match(html, /HOLD \/ CONDITIONAL/);
  assert.match(html, /scientific_pass=false/);
  assert.match(html, /asankhata_firewall_intact=true/);
  assert.match(html, /DIAGNOSTIC_FLOAT_ONLY/);
});

test("mount lifecycle reuses host reducedMotion, emits events, switches views, clears selection, and destroys cleanly", () => {
  const events = [];
  const listeners = new Map();
  const fakeTarget = {
    dispatchEvent(evt) { events.push(evt.type); },
  };
  const fakeContainer = {
    innerHTML: "",
    addEventListener(type, fn) { listeners.set(type, fn); },
    removeEventListener(type) { listeners.delete(type); },
    querySelector() { return null; },
  };
  const ctrl = mount.mountWorkstationPresentation(fakeContainer, {
    mode: "fixture",
    fixturesByView: model.SYNTHETIC_FIXTURES,
    eventTarget: fakeTarget,
    a11yPreferences: { getState: () => ({ reducedMotion: true }) },
  });
  assert.equal(ctrl.getState().reducedMotion, true);
  assert.match(fakeContainer.innerHTML, /data-reduced-motion="true"/);
  assert.equal(ctrl.getState().view, "connectome");

  ctrl.setView("eeg");
  assert.equal(ctrl.getState().view, "eeg");
  assert.match(fakeContainer.innerHTML, /Occipital/);

  ctrl.clearSelection();
  assert.equal(ctrl.getState().selectedEntity.present, false);
  assert.equal(ctrl.getState().selectedEntity.value, null);
  assert.match(fakeContainer.innerHTML, /No active selection/);

  assert.ok(events.includes(mount.EVENT_VIEW));
  assert.ok(events.includes(mount.EVENT_CLEAR));

  ctrl.destroy();
  assert.equal(fakeContainer.innerHTML, "");
  assert.equal(listeners.size, 0);
});
