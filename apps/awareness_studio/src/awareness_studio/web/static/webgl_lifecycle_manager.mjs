/**
 * Isolated WebGL context lifecycle & reliability manager for the Unified 3D Atlas.
 *
 * Addresses:
 *  - Explicit state machine: initializing -> context-ready <-> lost -> restoring -> context-ready | failed -> disposed
 *  - Zero duplicate requestAnimationFrame loops across visibility toggles, loss, and restoration
 *  - Controls suspension/restoration (`controls.enabled`, `controls.autoRotate`) during loss/restoration
 *  - Three.js r166 `gl.getShaderInfoLog(...).trim()` / `gl.getProgramInfoLog(...).trim()` null-return crash guard
 *  - Repeated context loss during asynchronous resource restoration & AbortSignal/navigation cleanup
 *  - Synchronous host status notifications (`onStateChange`) so UI never displays stale READY
 *  - Honest WebGL capability probing (`probeWebGLCapabilities`)
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY | clinical_claim_allowed=false
 */

export const SCHEMA_VERSION = 'nts.webgl_lifecycle_manager.v1';

export const WEBGL_STATES = Object.freeze({
  INITIALIZING: 'initializing',
  CONTEXT_READY: 'context-ready',
  LOST: 'lost',
  RESTORING: 'restoring',
  FAILED: 'failed',
  DISPOSED: 'disposed',
});

export const GOVERNANCE = Object.freeze({
  governance_status: 'HOLD / CONDITIONAL',
  scientific_pass: false,
  asankhata_firewall_intact: true,
  diagnostic_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  clinical_claim_allowed: false,
  empirical_validation: 'NOT_RUN',
});

const GUARDED_GL_TAG = Symbol('ntsWebGLInfoLogGuard');

/**
 * Detect Three.js shader/program null.trim() or context-loss runtime exceptions.
 * Notice Three.js 0.166.1 calls gl.getShaderInfoLog(shader).trim() and
 * gl.getProgramInfoLog(program).trim() unconditionally even when WebGL returns null
 * during a lost context.
 */
export function isNullTrimContextError(error) {
  const msg = String(error?.message ?? error ?? '');
  return (
    /reading 'trim'/i.test(msg) ||
    /null is not an object.*trim/i.test(msg) ||
    /getShaderInfoLog|getProgramInfoLog|context\s*lost/i.test(msg)
  );
}

/**
 * Guard WebGLRenderingContext / WebGL2RenderingContext methods whose spec returns null
 * when context is lost (`getShaderInfoLog`, `getProgramInfoLog`) so Three.js `.trim()`
 * does not throw an uncaught TypeError during async shader compilation or context loss.
 * Idempotent; returns an uninstall function that restores original methods.
 */
export function installWebGLInfoLogGuard(gl, { onNullDuringLoss } = {}) {
  if (!gl || typeof gl !== 'object') {
    return () => {};
  }
  if (gl[GUARDED_GL_TAG]) {
    if (typeof onNullDuringLoss === 'function') {
      gl[GUARDED_GL_TAG].listeners.add(onNullDuringLoss);
    }
    return () => {
      gl[GUARDED_GL_TAG]?.listeners.delete(onNullDuringLoss);
    };
  }

  const listeners = new Set();
  if (typeof onNullDuringLoss === 'function') {
    listeners.add(onNullDuringLoss);
  }

  const hadOwnShader = Object.prototype.hasOwnProperty.call(gl, 'getShaderInfoLog');
  const hadOwnProgram = Object.prototype.hasOwnProperty.call(gl, 'getProgramInfoLog');
  const origShaderInfoLog = gl.getShaderInfoLog;
  const origProgramInfoLog = gl.getProgramInfoLog;

  if (typeof origShaderInfoLog === 'function') {
    gl.getShaderInfoLog = function guardedGetShaderInfoLog(shader) {
      let result = null;
      try {
        result = origShaderInfoLog.call(this, shader);
      } catch (_err) {
        result = null;
      }
      if (result === null || result === undefined) {
        const lost = typeof this.isContextLost === 'function' ? Boolean(this.isContextLost()) : true;
        if (lost) {
          for (const cb of listeners) {
            try { cb('getShaderInfoLog'); } catch (_e) { /* keep guard non-throwing */ }
          }
        }
        return '';
      }
      return result;
    };
  }

  if (typeof origProgramInfoLog === 'function') {
    gl.getProgramInfoLog = function guardedGetProgramInfoLog(program) {
      let result = null;
      try {
        result = origProgramInfoLog.call(this, program);
      } catch (_err) {
        result = null;
      }
      if (result === null || result === undefined) {
        const lost = typeof this.isContextLost === 'function' ? Boolean(this.isContextLost()) : true;
        if (lost) {
          for (const cb of listeners) {
            try { cb('getProgramInfoLog'); } catch (_e) { /* keep guard non-throwing */ }
          }
        }
        return '';
      }
      return result;
    };
  }

  gl[GUARDED_GL_TAG] = { listeners };

  return () => {
    listeners.delete(onNullDuringLoss);
    if (listeners.size > 0) return;
    delete gl[GUARDED_GL_TAG];
    if (typeof origShaderInfoLog === 'function') {
      if (hadOwnShader) gl.getShaderInfoLog = origShaderInfoLog;
      else delete gl.getShaderInfoLog;
    }
    if (typeof origProgramInfoLog === 'function') {
      if (hadOwnProgram) gl.getProgramInfoLog = origProgramInfoLog;
      else delete gl.getProgramInfoLog;
    }
  };
}

/**
 * Probe WebGL capabilities on an existing context or canvas without inventing unsupported features.
 */
export function probeWebGLCapabilities(canvas, existingGl = null) {
  const unsupported = [];
  if (!canvas || typeof canvas.getContext !== 'function') {
    unsupported.push('canvas.getContext unavailable');
    return Object.freeze({
      webgl_supported: false,
      webgl2_supported: false,
      context_lost: false,
      lose_context_extension: false,
      max_texture_size: null,
      unsupported_reasons: Object.freeze(unsupported),
      governance: GOVERNANCE,
    });
  }

  let gl = existingGl;
  let webgl2 = Boolean(gl && typeof globalThis.WebGL2RenderingContext === 'function' && gl instanceof globalThis.WebGL2RenderingContext);
  let creationError = null;
  if (!gl) {
    try {
      gl = canvas.getContext('webgl2');
      webgl2 = Boolean(gl);
      if (!gl) {
        gl = canvas.getContext('webgl') || canvas.getContext('experimental-webgl');
      }
    } catch (err) {
      creationError = err?.message || String(err);
    }
  }

  if (!gl) {
    unsupported.push(creationError || 'WebGL context creation returned null');
    return Object.freeze({
      webgl_supported: false,
      webgl2_supported: false,
      context_lost: false,
      lose_context_extension: false,
      max_texture_size: null,
      unsupported_reasons: Object.freeze(unsupported),
      governance: GOVERNANCE,
    });
  }

  const contextLost = typeof gl.isContextLost === 'function' ? Boolean(gl.isContextLost()) : false;
  let loseExt = null;
  let maxTex = null;
  if (!contextLost) {
    try {
      loseExt = typeof gl.getExtension === 'function' ? gl.getExtension('WEBGL_lose_context') : null;
    } catch (_err) {
      loseExt = null;
    }
    try {
      const val = typeof gl.getParameter === 'function' && gl.MAX_TEXTURE_SIZE !== undefined
        ? gl.getParameter(gl.MAX_TEXTURE_SIZE)
        : null;
      maxTex = typeof val === 'number' && Number.isFinite(val) ? val : null;
    } catch (_err) {
      maxTex = null;
    }
  } else {
    unsupported.push('WebGL context currently lost during capability probe');
  }
  if (!loseExt) {
    unsupported.push('WEBGL_lose_context extension unavailable');
  }

  return Object.freeze({
    webgl_supported: true,
    webgl2_supported: webgl2,
    context_lost: contextLost,
    lose_context_extension: Boolean(loseExt),
    max_texture_size: maxTex,
    unsupported_reasons: Object.freeze(unsupported),
    governance: GOVERNANCE,
  });
}

function defaultRaf(cb) {
  if (typeof globalThis.requestAnimationFrame === 'function') {
    return globalThis.requestAnimationFrame(cb);
  }
  return setTimeout(() => cb(Date.now()), 16);
}

function defaultCancelRaf(id) {
  if (id === null || id === undefined) return;
  if (typeof globalThis.cancelAnimationFrame === 'function') {
    globalThis.cancelAnimationFrame(id);
  } else {
    clearTimeout(id);
  }
}

/**
 * Create an isolated lifecycle controller managing WebGL context readiness,
 * loss suspension, asynchronous restoration, null.trim guarding, single-rAF
 * scheduling, OrbitControls suspension, and disposal/navigation aborts.
 */
export function createWebGLLifecycleManager({
  onStateChange = () => {},
  signal = null,
  maxRestoreAttempts = 5,
  visible = true,
  autoDisposeRenderer = true,
  autoRemoveCanvas = false,
  requestAnimationFrameFn = defaultRaf,
  cancelAnimationFrameFn = defaultCancelRaf,
} = {}) {
  let state = WEBGL_STATES.INITIALIZING;
  let reason = 'INITIALIZING';
  let renderer = null;
  let canvas = null;
  let gl = null;
  let controls = null;
  let onRenderCb = null;
  let onRestoreResourcesCb = null;
  let onResizeCb = null;

  let isVisible = Boolean(visible);
  let loopRequested = false;
  let pendingFrameId = null;
  let loopEpoch = 0;
  let epoch = 0;
  let lossCount = 0;
  let restoreAttempts = 0;
  let restoreSuccesses = 0;
  let nullTrimPreventedCount = 0;

  let savedControlsEnabled = null;
  let savedAutoRotate = null;
  let controlsSuspended = false;

  let uninstallGuard = null;
  let attachedListeners = false;
  let capabilities = null;

  function snapshot() {
    return Object.freeze({
      schema_version: SCHEMA_VERSION,
      state,
      ready: state === WEBGL_STATES.CONTEXT_READY,
      usable: state !== WEBGL_STATES.DISPOSED && state !== WEBGL_STATES.FAILED,
      render_suspended: state !== WEBGL_STATES.CONTEXT_READY || !isVisible,
      reason,
      visible: isVisible,
      loop_active: pendingFrameId !== null,
      controls_suspended: controlsSuspended,
      epoch,
      loss_count: lossCount,
      restore_attempts: restoreAttempts,
      restore_successes: restoreSuccesses,
      null_trim_prevented_count: nullTrimPreventedCount,
      capabilities,
      governance: GOVERNANCE,
    });
  }

  function transition(nextState, nextReason) {
    if (state === WEBGL_STATES.DISPOSED) return snapshot();
    state = nextState;
    reason = nextReason || nextState;
    const snap = snapshot();
    try {
      onStateChange(snap);
    } catch (_err) {
      // Status listeners must never break cleanup or state transitions.
    }
    return snap;
  }

  function stopLoop() {
    loopEpoch += 1;
    if (pendingFrameId !== null) {
      cancelAnimationFrameFn(pendingFrameId);
      pendingFrameId = null;
    }
  }

  function suspendControls() {
    if (!controls || controlsSuspended) return;
    controlsSuspended = true;
    if ('enabled' in controls) {
      savedControlsEnabled = Boolean(controls.enabled);
      controls.enabled = false;
    }
    if ('autoRotate' in controls) {
      savedAutoRotate = Boolean(controls.autoRotate);
      controls.autoRotate = false;
    }
  }

  function resumeControls() {
    if (!controls || !controlsSuspended) return;
    controlsSuspended = false;
    if ('enabled' in controls && savedControlsEnabled !== null) {
      controls.enabled = savedControlsEnabled;
    }
    if ('autoRotate' in controls && savedAutoRotate !== null) {
      controls.autoRotate = savedAutoRotate;
    }
    savedControlsEnabled = null;
    savedAutoRotate = null;
  }

  function scheduleNextFrame() {
    if (
      state !== WEBGL_STATES.CONTEXT_READY ||
      !isVisible ||
      !loopRequested ||
      pendingFrameId !== null
    ) {
      return;
    }
    const scheduledLoopEpoch = loopEpoch;
    pendingFrameId = requestAnimationFrameFn((ts) => {
      pendingFrameId = null;
      if (scheduledLoopEpoch !== loopEpoch || state !== WEBGL_STATES.CONTEXT_READY || !isVisible) {
        return;
      }
      const rendered = renderOnce(ts);
      if (rendered && loopRequested && state === WEBGL_STATES.CONTEXT_READY && isVisible) {
        scheduleNextFrame();
      }
    });
  }

  function markLost(lossReason = 'WEBGL_CONTEXT_LOST', { unrecoverable = false } = {}) {
    if (state === WEBGL_STATES.DISPOSED) return snapshot();
    epoch += 1;
    lossCount += 1;
    stopLoop();
    suspendControls();
    if (unrecoverable) {
      return transition(WEBGL_STATES.FAILED, lossReason || 'WEBGL_CONTEXT_UNRECOVERABLE');
    }
    if (state !== WEBGL_STATES.LOST) {
      return transition(WEBGL_STATES.LOST, lossReason);
    }
    reason = lossReason;
    const snap = snapshot();
    try { onStateChange(snap); } catch (_e) { /* ignore */ }
    return snap;
  }

  function markFailed(failReason = 'WEBGL_FAILED') {
    if (state === WEBGL_STATES.DISPOSED) return snapshot();
    epoch += 1;
    stopLoop();
    suspendControls();
    return transition(WEBGL_STATES.FAILED, failReason);
  }

  function renderOnce(timestamp = 0) {
    if (state !== WEBGL_STATES.CONTEXT_READY || !isVisible) {
      return false;
    }
    if (gl && typeof gl.isContextLost === 'function' && gl.isContextLost()) {
      markLost('WEBGL_CONTEXT_LOST_DETECTED_BEFORE_RENDER');
      return false;
    }
    try {
      controls?.update?.();
      onRenderCb?.({ state, epoch, timestamp });
      if (gl && typeof gl.isContextLost === 'function' && gl.isContextLost()) {
        markLost('WEBGL_CONTEXT_LOST_DURING_RENDER');
        return false;
      }
      return true;
    } catch (err) {
      if (isNullTrimContextError(err) || (gl && typeof gl.isContextLost === 'function' && gl.isContextLost())) {
        markLost(`WEBGL_RENDER_GUARDED_LOSS:${err?.message || 'null.trim'}`);
        return false;
      }
      markFailed(`WEBGL_RENDER_FAILED:${err?.message || String(err)}`);
      return false;
    }
  }

  function handleContextLost(event) {
    if (state === WEBGL_STATES.DISPOSED) return;
    if (event && typeof event.preventDefault === 'function') {
      event.preventDefault();
      if (event.cancelable !== false && event.defaultPrevented === false) {
        markLost('WEBGL_CONTEXT_LOST_UNRECOVERABLE', { unrecoverable: true });
        return;
      }
    }
    markLost('WEBGL_CONTEXT_LOST');
  }

  async function handleContextRestored() {
    if (state === WEBGL_STATES.DISPOSED) return snapshot();
    if (restoreAttempts >= maxRestoreAttempts) {
      return markFailed(`WEBGL_MAX_RESTORE_ATTEMPTS_EXCEEDED(${maxRestoreAttempts})`);
    }

    const myEpoch = ++epoch;
    restoreAttempts += 1;
    stopLoop();
    suspendControls();
    transition(WEBGL_STATES.RESTORING, `WEBGL_CONTEXT_RESTORING(attempt=${restoreAttempts})`);

    // Refresh gl reference in case driver swaps or updates context state.
    if (renderer && typeof renderer.getContext === 'function') {
      try {
        const nextGl = renderer.getContext();
        if (nextGl && nextGl !== gl) {
          uninstallGuard?.();
          gl = nextGl;
          uninstallGuard = installWebGLInfoLogGuard(gl, {
            onNullDuringLoss: () => {
              nullTrimPreventedCount += 1;
              markLost('WEBGL_NULL_TRIM_GUARD_TRIGGERED');
            },
          });
        }
      } catch (_err) {
        // Caught cleanly below if context remains lost.
      }
    }

    if (gl && typeof gl.isContextLost === 'function' && gl.isContextLost()) {
      if (myEpoch === epoch && state !== WEBGL_STATES.DISPOSED) {
        return markLost('WEBGL_CONTEXT_STILL_LOST_ON_RESTORE');
      }
      return snapshot();
    }

    try {
      if (typeof onRestoreResourcesCb === 'function') {
        const ok = await onRestoreResourcesCb({
          renderer,
          gl,
          controls,
          attempt: restoreAttempts,
          epoch: myEpoch,
        });
        if (ok === false) {
          if (myEpoch === epoch && state !== WEBGL_STATES.DISPOSED) {
            return markFailed('WEBGL_RESOURCE_RESTORE_RETURNED_FALSE');
          }
          return snapshot();
        }
      }

      // Critical guard: repeated context loss OR disposal/navigation during await!
      if (state === WEBGL_STATES.DISPOSED || myEpoch !== epoch) {
        return snapshot();
      }
      if (gl && typeof gl.isContextLost === 'function' && gl.isContextLost()) {
        return markLost('WEBGL_REPEATED_LOSS_DURING_RESTORE');
      }

      restoreSuccesses += 1;
      resumeControls();
      onResizeCb?.();
      const snap = transition(WEBGL_STATES.CONTEXT_READY, 'WEBGL_CONTEXT_RESTORED');
      renderOnce(0);
      if (loopRequested && isVisible) {
        scheduleNextFrame();
      }
      return snap;
    } catch (err) {
      if (state === WEBGL_STATES.DISPOSED || myEpoch !== epoch) {
        return snapshot();
      }
      return markFailed(`WEBGL_RESTORE_FAILED:${err?.message || String(err)}`);
    }
  }

  function handleContextCreationError(event) {
    const msg = event && typeof event.statusMessage === 'string' && event.statusMessage.trim()
      ? event.statusMessage.trim()
      : 'WEBGL_CONTEXT_CREATION_ERROR';
    markFailed(msg);
  }

  function attachListeners(targetCanvas) {
    if (!targetCanvas || typeof targetCanvas.addEventListener !== 'function' || attachedListeners) {
      return;
    }
    targetCanvas.addEventListener('webglcontextlost', handleContextLost);
    targetCanvas.addEventListener('webglcontextrestored', handleContextRestored);
    targetCanvas.addEventListener('webglcontextcreationerror', handleContextCreationError);
    attachedListeners = true;
  }

  function detachListeners() {
    if (!canvas || typeof canvas.removeEventListener !== 'function' || !attachedListeners) {
      return;
    }
    canvas.removeEventListener('webglcontextlost', handleContextLost);
    canvas.removeEventListener('webglcontextrestored', handleContextRestored);
    canvas.removeEventListener('webglcontextcreationerror', handleContextCreationError);
    attachedListeners = false;
  }

  function attachRenderer(opts = {}) {
    if (state === WEBGL_STATES.DISPOSED) {
      return snapshot();
    }
    detachListeners();
    uninstallGuard?.();
    uninstallGuard = null;

    renderer = opts.renderer || null;
    canvas = opts.canvas || renderer?.domElement || null;
    controls = opts.controls || null;
    onRenderCb = typeof opts.onRender === 'function' ? opts.onRender : null;
    onRestoreResourcesCb = typeof opts.onRestoreResources === 'function' ? opts.onRestoreResources : null;
    onResizeCb = typeof opts.onResize === 'function' ? opts.onResize : null;

    if (!canvas) {
      capabilities = probeWebGLCapabilities(null);
      return markFailed('MISSING_CANVAS_OR_RENDERER');
    }

    attachListeners(canvas);

    try {
      gl = opts.gl || renderer?.getContext?.() || null;
    } catch (err) {
      gl = null;
      capabilities = probeWebGLCapabilities(canvas);
      return markFailed(`WEBGL_GET_CONTEXT_FAILED:${err?.message || String(err)}`);
    }

    capabilities = probeWebGLCapabilities(canvas, gl);

    if (!gl) {
      return markFailed('WEBGL_CONTEXT_UNAVAILABLE');
    }

    uninstallGuard = installWebGLInfoLogGuard(gl, {
      onNullDuringLoss: () => {
        nullTrimPreventedCount += 1;
        markLost('WEBGL_NULL_TRIM_GUARD_TRIGGERED');
      },
    });

    if (typeof gl.isContextLost === 'function' && gl.isContextLost()) {
      return markLost('WEBGL_CONTEXT_ALREADY_LOST_ON_ATTACH');
    }

    return transition(WEBGL_STATES.CONTEXT_READY, 'WEBGL_CONTEXT_READY');
  }

  function startLoop() {
    if (state === WEBGL_STATES.DISPOSED || state === WEBGL_STATES.FAILED) {
      return false;
    }
    loopRequested = true;
    scheduleNextFrame();
    return state === WEBGL_STATES.CONTEXT_READY && isVisible;
  }

  function stopLoopPublic() {
    loopRequested = false;
    stopLoop();
  }

  function setVisible(nextVisible) {
    if (state === WEBGL_STATES.DISPOSED) return snapshot();
    const v = Boolean(nextVisible);
    if (v === isVisible) return snapshot();
    isVisible = v;
    if (!v) {
      stopLoop();
    } else if (state === WEBGL_STATES.CONTEXT_READY) {
      onResizeCb?.();
      renderOnce(0);
      if (loopRequested) {
        scheduleNextFrame();
      }
    }
    return snapshot();
  }

  function dispose(disposeReason = 'DISPOSED') {
    if (state === WEBGL_STATES.DISPOSED) return snapshot();
    epoch += 1;
    loopRequested = false;
    stopLoop();
    resumeControls();
    detachListeners();
    uninstallGuard?.();
    uninstallGuard = null;
    if (signal && typeof signal.removeEventListener === 'function') {
      signal.removeEventListener('abort', onAbort);
    }
    if (autoDisposeRenderer && renderer && typeof renderer.dispose === 'function') {
      try { renderer.dispose(); } catch (_err) { /* ignore disposal errors */ }
    }
    if (autoRemoveCanvas && canvas && typeof canvas.remove === 'function') {
      try { canvas.remove(); } catch (_err) { /* ignore removal errors */ }
    }
    onRenderCb = null;
    onRestoreResourcesCb = null;
    onResizeCb = null;
    controls = null;
    renderer = null;
    gl = null;
    state = WEBGL_STATES.DISPOSED;
    reason = disposeReason;
    const snap = snapshot();
    try { onStateChange(snap); } catch (_err) { /* ignore */ }
    return snap;
  }

  function onAbort() {
    dispose('NAVIGATION_ABORTED');
  }

  if (signal) {
    if (signal.aborted) {
      dispose('NAVIGATION_ABORTED');
    } else if (typeof signal.addEventListener === 'function') {
      signal.addEventListener('abort', onAbort, { once: true });
    }
  }

  return Object.freeze({
    attachRenderer,
    startLoop,
    stopLoop: stopLoopPublic,
    renderOnce,
    setVisible,
    markLost,
    markFailed,
    handleContextLost,
    handleContextRestored,
    dispose,
    getState: snapshot,
  });
}
