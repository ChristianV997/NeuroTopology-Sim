/* Synthetic scene interaction/render performance benchmark and honest hardware capability probe.
 * Standalone module for #702 / #705 workstation integration. Zero external dependencies.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 * Reports unsupported hardware explicitly; NEVER claims physical headset or clinical validation.
 */
(function (root) {
  'use strict';

  const GOVERNANCE_POSTURE = Object.freeze({
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
    telemetry_scope: 'synthetic_scene_only',
    physical_headset_validated: false,
    screen_reader_hardware_validated: false,
  });

  const SOFTWARE_RASTERIZER_RE = /swiftshader|llvmpipe|softpipe|microsoft basic render|warp|lavapipe/i;

  function roundMs(value) {
    if (!Number.isFinite(value) || value < 0) return 0;
    return Number(value.toFixed(3));
  }

  function defaultNow(perfObj) {
    if (perfObj && typeof perfObj.now === 'function') {
      return () => perfObj.now();
    }
    return () => Date.now();
  }

  function probeWebGL(options = {}) {
    const doc = options.doc || (typeof document !== 'undefined' ? document : null);
    let canvas = null;
    if (typeof options.canvasFactory === 'function') {
      canvas = options.canvasFactory();
    } else if (doc && typeof doc.createElement === 'function') {
      canvas = doc.createElement('canvas');
    }

    if (!canvas || typeof canvas.getContext !== 'function') {
      return {
        webgl2: false,
        webgl1: false,
        available: false,
        contextType: null,
        renderer: null,
        vendor: null,
        softwareRendererLikely: 'unknown',
        reason: 'canvas_unavailable',
      };
    }

    let gl = null;
    let contextType = null;
    let webgl2 = false;
    let webgl1 = false;

    try {
      gl = canvas.getContext('webgl2');
      if (gl) {
        webgl2 = true;
        contextType = 'webgl2';
      }
    } catch (_) { /* try webgl1 */ }

    if (!gl) {
      try {
        gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
        if (gl) {
          webgl1 = true;
          contextType = 'webgl';
        }
      } catch (_) { /* unavailable */ }
    }

    if (!gl) {
      return {
        webgl2: false,
        webgl1: false,
        available: false,
        contextType: null,
        renderer: null,
        vendor: null,
        softwareRendererLikely: 'unknown',
        reason: 'webgl_unavailable',
      };
    }

    let renderer = null;
    let vendor = null;
    try {
      const dbg = typeof gl.getExtension === 'function' ? gl.getExtension('WEBGL_debug_renderer_info') : null;
      if (dbg && typeof gl.getParameter === 'function') {
        renderer = gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) || null;
        vendor = gl.getParameter(dbg.UNMASKED_VENDOR_WEBGL) || null;
      }
      if (!renderer && typeof gl.getParameter === 'function' && gl.RENDERER !== undefined) {
        renderer = gl.getParameter(gl.RENDERER) || null;
      }
      if (!vendor && typeof gl.getParameter === 'function' && gl.VENDOR !== undefined) {
        vendor = gl.getParameter(gl.VENDOR) || null;
      }
    } catch (_) { /* renderer info masked or unavailable */ }

    // Explicitly release temporary probe context to avoid hitting Chromium WebGL context limits.
    try {
      const loseExt = typeof gl.getExtension === 'function' ? gl.getExtension('WEBGL_lose_context') : null;
      if (loseExt && typeof loseExt.loseContext === 'function') {
        loseExt.loseContext();
      }
    } catch (_) { /* ignore cleanup errors */ }

    const rendererStr = renderer ? String(renderer) : null;
    let softwareRendererLikely = 'unknown';
    if (rendererStr && rendererStr.trim()) {
      softwareRendererLikely = SOFTWARE_RASTERIZER_RE.test(rendererStr);
    }

    return {
      webgl2,
      webgl1,
      available: true,
      contextType,
      renderer: rendererStr,
      vendor: vendor ? String(vendor) : null,
      softwareRendererLikely,
      reason: softwareRendererLikely === true ? 'software_webgl_fallback' : 'ok',
    };
  }

  function probeHardwareCapabilities(options = {}) {
    const win = options.win || (typeof window !== 'undefined' ? window : null);
    const nav = options.navigatorObj || (typeof navigator !== 'undefined' ? navigator : null);
    const secureContext = Boolean(win && win.isSecureContext);
    const hasWebXRApi = Boolean(nav && nav.xr);
    const webgl = options.webglOverride || probeWebGL(options);

    const hardwareConcurrency = nav && Number.isFinite(nav.hardwareConcurrency)
      ? nav.hardwareConcurrency
      : null;
    const deviceMemoryGiB = nav && Number.isFinite(nav.deviceMemory)
      ? nav.deviceMemory
      : null;
    const maxTouchPoints = nav && Number.isFinite(nav.maxTouchPoints)
      ? nav.maxTouchPoints
      : 0;

    const unsupportedFeatures = [];
    if (!secureContext) unsupportedFeatures.push('insecure_context');
    if (!hasWebXRApi) unsupportedFeatures.push('no_webxr_api');
    if (!webgl.available) unsupportedFeatures.push('webgl_unavailable');
    else if (webgl.softwareRendererLikely === true) unsupportedFeatures.push('software_webgl_fallback');
    if (maxTouchPoints === 0) unsupportedFeatures.push('no_touch_digitizer_reported');
    unsupportedFeatures.push('physical_headset_unverified');
    unsupportedFeatures.push('hardware_screen_reader_unverified');

    const warnings = [];
    if (!webgl.available) {
      warnings.push('WebGL unavailable: accessible structure, parcel, and inspector controls remain usable.');
    } else if (webgl.softwareRendererLikely === true) {
      warnings.push('Software WebGL rasterizer detected (' + webgl.renderer + '); frame timings do not reflect dedicated hardware GPUs.');
    }
    if (!hasWebXRApi || !secureContext) {
      warnings.push('WebXR unsupported or non-secure context; desktop/touch fallback active.');
    }

    return {
      governance: Object.assign({}, GOVERNANCE_POSTURE),
      secureContext,
      hasWebXRApi,
      webgl,
      hardwareConcurrency,
      deviceMemoryGiB,
      maxTouchPoints,
      physicalHeadsetValidated: false,
      screenReaderHardwareValidated: false,
      unsupportedFeatures,
      warnings,
      summaryText:
        'Capabilities: WebGL=' + (webgl.available ? webgl.contextType : 'unavailable') +
        (webgl.softwareRendererLikely === true ? ' (software)' : '') +
        ' · WebXR_API=' + (hasWebXRApi ? 'present (headset unverified)' : 'unavailable') +
        ' · Cores=' + (hardwareConcurrency ?? 'masked') +
        ' · Synthetic benchmark only.',
    };
  }

  function summarizeSamples(rawSamples) {
    const samples = Array.isArray(rawSamples)
      ? rawSamples.filter((n) => typeof n === 'number' && Number.isFinite(n) && n >= 0)
      : [];
    if (!samples.length) {
      return {
        count: 0,
        minMs: 0,
        p50Ms: 0,
        p95Ms: 0,
        maxMs: 0,
        meanMs: 0,
        over16_7ms: 0,
        over33_3ms: 0,
      };
    }
    const sorted = samples.slice().sort((a, b) => a - b);
    const sum = sorted.reduce((acc, v) => acc + v, 0);
    const pct = (p) => {
      const idx = Math.min(sorted.length - 1, Math.max(0, Math.ceil(p * sorted.length) - 1));
      return sorted[idx];
    };
    return {
      count: sorted.length,
      minMs: roundMs(sorted[0]),
      p50Ms: roundMs(pct(0.5)),
      p95Ms: roundMs(pct(0.95)),
      maxMs: roundMs(sorted[sorted.length - 1]),
      meanMs: roundMs(sum / sorted.length),
      over16_7ms: sorted.filter((v) => v > 16.7).length,
      over33_3ms: sorted.filter((v) => v > 33.3).length,
    };
  }

  function measureInteractionLatency(label, fn, options = {}) {
    if (typeof fn !== 'function') throw new TypeError('fn must be a function');
    const iterations = Number.isInteger(options.iterations) && options.iterations > 0 ? options.iterations : 1;
    const now = typeof options.now === 'function'
      ? options.now
      : defaultNow(options.performanceObj || (typeof performance !== 'undefined' ? performance : null));

    const samples = [];
    for (let i = 0; i < iterations; i += 1) {
      const t0 = now();
      fn(i);
      const t1 = now();
      samples.push(Math.max(0, t1 - t0));
    }

    return Object.assign(
      {
        label: String(label || 'interaction'),
        synthetic: true,
        governance: Object.assign({}, GOVERNANCE_POSTURE),
      },
      summarizeSamples(samples)
    );
  }

  function measureRenderLoop(frameStepFn, options = {}) {
    if (typeof frameStepFn !== 'function') throw new TypeError('frameStepFn must be a function');
    const win = options.win || (typeof window !== 'undefined' ? window : null);
    const raf = typeof options.raf === 'function'
      ? options.raf
      : (win && typeof win.requestAnimationFrame === 'function' ? (cb) => win.requestAnimationFrame(cb) : null);
    const cancelRaf = typeof options.cancelRaf === 'function'
      ? options.cancelRaf
      : (win && typeof win.cancelAnimationFrame === 'function' ? (id) => win.cancelAnimationFrame(id) : () => {});
    const now = typeof options.now === 'function'
      ? options.now
      : defaultNow(options.performanceObj || (typeof performance !== 'undefined' ? performance : null));

    const frameCount = Number.isInteger(options.frameCount) && options.frameCount > 0 ? options.frameCount : 15;
    if (!raf) {
      return Promise.resolve(
        Object.assign(
          {
            label: String(options.label || 'synthetic_render'),
            synthetic: true,
            status: 'unavailable',
            reason: 'no_requestAnimationFrame',
            governance: Object.assign({}, GOVERNANCE_POSTURE),
          },
          summarizeSamples([])
        )
      );
    }

    return new Promise((resolve) => {
      const deltas = [];
      const workDurations = [];
      let prevTs = null;
      let handle = null;
      let settled = false;
      let timer = null;

      const finish = (status, reason = null) => {
        if (settled) return;
        settled = true;
        if (timer) clearTimeout(timer);
        if (handle !== null) {
          try { cancelRaf(handle); } catch (_) { /* ignore */ }
        }
        const summary = summarizeSamples(deltas);
        const workSummary = summarizeSamples(workDurations);
        resolve(
          Object.assign(
            {
              label: String(options.label || 'synthetic_render'),
              synthetic: true,
              status,
              reason,
              workMeanMs: workSummary.meanMs,
              workMaxMs: workSummary.maxMs,
              governance: Object.assign({}, GOVERNANCE_POSTURE),
            },
            summary
          )
        );
      };

      const timeoutMs = Number.isFinite(options.timeoutMs) && options.timeoutMs > 0 ? options.timeoutMs : 2000;
      if (typeof setTimeout === 'function') {
        timer = setTimeout(() => finish('timed_out', 'raf_timeout'), timeoutMs);
      }

      const tick = (ts) => {
        if (settled) return;
        const stamp = Number.isFinite(ts) ? ts : now();
        if (prevTs !== null) {
          deltas.push(Math.max(0, stamp - prevTs));
        }
        prevTs = stamp;

        const w0 = now();
        try {
          frameStepFn(workDurations.length);
        } catch (_) {
          finish('error', 'frame_callback_threw');
          return;
        }
        const w1 = now();
        workDurations.push(Math.max(0, w1 - w0));

        if (workDurations.length >= frameCount) {
          finish('ok', null);
          return;
        }
        handle = raf(tick);
      };

      handle = raf(tick);
    });
  }

  async function benchmarkSyntheticScene(options = {}) {
    const label = String(options.label || 'synthetic_atlas_scene');
    const capabilities = probeHardwareCapabilities(options);
    const interactionFn = typeof options.interactionFn === 'function' ? options.interactionFn : () => {};
    const frameStepFn = typeof options.frameStepFn === 'function' ? options.frameStepFn : () => {};
    const interaction = measureInteractionLatency(
      label + '_cpu_interaction',
      interactionFn,
      {
        iterations: Number.isInteger(options.iterations) && options.iterations > 0 ? options.iterations : 25,
        now: options.now,
        performanceObj: options.performanceObj,
      }
    );
    const render = await measureRenderLoop(frameStepFn, {
      label: label + '_raf_render',
      win: options.win,
      raf: options.raf,
      cancelRaf: options.cancelRaf,
      now: options.now,
      performanceObj: options.performanceObj,
      frameCount: Number.isInteger(options.frameCount) && options.frameCount > 0 ? options.frameCount : 15,
      timeoutMs: options.timeoutMs,
    });
    const xrState = options.xrState || null;
    const xrMode = xrState && xrState.status
      ? (xrState.physicalHeadsetValidated === true ? 'verified_hardware' : 'mocked_or_unverified_' + xrState.status)
      : 'unavailable_or_unprobed';

    return {
      label,
      synthetic: true,
      governance: Object.assign({}, GOVERNANCE_POSTURE),
      distinctions: {
        webglBackend: !capabilities.webgl.available
          ? 'unavailable'
          : (capabilities.webgl.softwareRendererLikely === true
            ? 'software_rasterizer'
            : (capabilities.webgl.softwareRendererLikely === false ? 'hardware_or_angle_reported' : 'masked_or_unknown')),
        softwareWebGLDetected: capabilities.webgl.softwareRendererLikely === true,
        webglRenderer: capabilities.webgl.renderer,
        cpuTimingScope: 'main_thread_js_and_dom_only',
        renderTimingScope: render.status === 'ok' ? 'raf_callback_scheduling_and_step_work' : 'render_loop_unavailable',
        xrMode,
        untestedHardware: [
          'physical_webxr_headset',
          'hardware_screen_reader_at',
          ...(capabilities.maxTouchPoints === 0 ? ['physical_touchscreen_digitizer'] : []),
          ...(capabilities.webgl.softwareRendererLikely !== false ? ['dedicated_hardware_gpu'] : []),
        ],
      },
      capabilities,
      interaction,
      render,
    };
  }

  root.NTSSpatialPerfTelemetry = Object.freeze({
    GOVERNANCE_POSTURE,
    SOFTWARE_RASTERIZER_RE,
    probeWebGL,
    probeHardwareCapabilities,
    summarizeSamples,
    measureInteractionLatency,
    measureRenderLoop,
    benchmarkSyntheticScene,
  });
})(typeof window !== 'undefined' ? window : globalThis);
