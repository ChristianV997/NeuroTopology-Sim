import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_perf_telemetry.js', import.meta.url), 'utf8');

function loadMod() {
  const window = {};
  vm.runInNewContext(source, { window, Date, performance: { now: () => 0 } });
  return window.NTSSpatialPerfTelemetry;
}

test('probeHardwareCapabilities detects software WebGL, cleans up probe context, and reports unsupported hardware honestly', () => {
  const mod = loadMod();
  let lostCount = 0;
  const fakeGl = {
    RENDERER: 0x1F01,
    VENDOR: 0x1F00,
    getExtension(name) {
      if (name === 'WEBGL_debug_renderer_info') return { UNMASKED_RENDERER_WEBGL: 0x9246, UNMASKED_VENDOR_WEBGL: 0x9245 };
      if (name === 'WEBGL_lose_context') return { loseContext() { lostCount += 1; } };
      return null;
    },
    getParameter(code) {
      if (code === 0x9246 || code === 0x1F01) return 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device), SwiftShader driver)';
      if (code === 0x9245 || code === 0x1F00) return 'Google Inc.';
      return null;
    },
  };

  const caps = mod.probeHardwareCapabilities({
    win: { isSecureContext: true },
    navigatorObj: { hardwareConcurrency: 8, deviceMemory: 16, maxTouchPoints: 0 },
    canvasFactory: () => ({ getContext: (kind) => (kind === 'webgl2' ? fakeGl : null) }),
  });

  assert.equal(caps.governance.standing, 'HOLD / CONDITIONAL');
  assert.equal(caps.governance.scientific_pass, false);
  assert.equal(caps.physicalHeadsetValidated, false);
  assert.equal(caps.screenReaderHardwareValidated, false);
  assert.equal(caps.webgl.available, true);
  assert.equal(caps.webgl.contextType, 'webgl2');
  assert.equal(caps.webgl.softwareRendererLikely, true);
  assert.equal(lostCount, 1);
  assert.ok(caps.unsupportedFeatures.includes('no_webxr_api'));
  assert.ok(caps.unsupportedFeatures.includes('software_webgl_fallback'));
  assert.ok(caps.unsupportedFeatures.includes('physical_headset_unverified'));
  assert.match(caps.warnings[0], /Software WebGL rasterizer detected/i);

  // Unavailable WebGL + insecure context report cleanly without throwing.
  const noGlCaps = mod.probeHardwareCapabilities({
    win: { isSecureContext: false },
    navigatorObj: {},
    canvasFactory: () => ({ getContext: () => null }),
  });
  assert.equal(noGlCaps.webgl.available, false);
  assert.ok(noGlCaps.unsupportedFeatures.includes('insecure_context'));
  assert.ok(noGlCaps.unsupportedFeatures.includes('webgl_unavailable'));
});

test('measures deterministic interaction latency percentiles and synthetic render loop budgets', async () => {
  const mod = loadMod();
  let clock = 0;
  const ticks = [0, 5, 10, 12, 10, 22, 100, 104, 200, 240];
  let idx = 0;
  const interaction = mod.measureInteractionLatency(
    'synthetic_filter',
    () => {},
    {
      iterations: 5,
      now: () => ticks[idx++] ?? (clock += 1),
    }
  );
  assert.equal(interaction.synthetic, true);
  assert.equal(interaction.count, 5);
  assert.equal(interaction.minMs, 2);
  assert.equal(interaction.p50Ms, 5);
  assert.equal(interaction.maxMs, 40);
  assert.equal(interaction.over16_7ms, 1);
  assert.equal(interaction.over33_3ms, 1);

  // Render loop handles unavailable rAF gracefully.
  const unavail = await mod.measureRenderLoop(() => {}, { win: {} });
  assert.equal(unavail.status, 'unavailable');
  assert.equal(unavail.reason, 'no_requestAnimationFrame');

  // Synthetic rAF loop computes frame cadence cleanly.
  let rafTs = 0;
  let stepClock = 0;
  const loopStats = await mod.measureRenderLoop(
    () => { stepClock += 1.5; },
    {
      frameCount: 5,
      raf: (cb) => {
        rafTs += 16;
        queueMicrotask(() => cb(rafTs));
        return rafTs;
      },
      cancelRaf: () => {},
      now: () => stepClock,
    }
  );
  assert.equal(loopStats.status, 'ok');
  assert.equal(loopStats.synthetic, true);
  assert.equal(loopStats.count, 4); // 5 callbacks -> 4 frame intervals
  assert.equal(loopStats.p50Ms, 16);
  assert.equal(loopStats.workMeanMs, 1.5);
});
