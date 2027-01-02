/**
 * Reusable scene-to-WebGL lifecycle adapter & viewport coordinator composing
 * `#766` (`webgl_lifecycle_manager.mjs`) for the NeuroTopology-Sim `#752` /
 * `#776` scene APIs (`reference`, `template`, `connectome`, `planned_anatomy`,
 * and non-WebGL `svg_sensor`).
 *
 * Designed as an additive integration layer so Codex can wire lifecycle
 * guarantees into `unified_template_scene.mjs`, `unified_reference_scene.mjs`,
 * `unified_native_connectome_scene.mjs`, `anatomy_planned_scene.mjs`, and
 * `unified_spatial.mjs` without duplicating `#766` state-machine code.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY | clinical_claim_allowed=false
 */

import {
  WEBGL_STATES,
  GOVERNANCE,
  isNullTrimContextError,
  installWebGLInfoLogGuard,
  probeWebGLCapabilities,
  createWebGLLifecycleManager,
} from './webgl_lifecycle_manager.mjs';

export const SCHEMA_VERSION = 'nts.scene_webgl_lifecycle_adapter.v1';

export const SCENE_KINDS = Object.freeze({
  REFERENCE: 'reference',
  TEMPLATE: 'template',
  CONNECTOME: 'connectome',
  PLANNED_ANATOMY: 'planned_anatomy',
  SVG_SENSOR: 'svg_sensor',
});

const NON_WEBGL_KINDS = new Set([SCENE_KINDS.SVG_SENSOR]);

const DEFAULT_STATUS_COPY = Object.freeze({
  [SCENE_KINDS.REFERENCE]: Object.freeze({
    ready: 'Reference anatomy ready (not participant scan).',
    lost: 'WebGL context lost on reference anatomy. Waiting for restoration; selection controls suspended.',
    restoring: 'Restoring reference anatomy WebGL context and meshes…',
    failed: 'Reference 3D anatomy unavailable.',
    disposed: 'Reference anatomy disposed.',
  }),
  [SCENE_KINDS.TEMPLATE]: Object.freeze({
    ready: 'Template display ready; not source localization.',
    lost: 'WebGL context lost on template surface. Waiting for restoration (no stale READY).',
    restoring: 'Restoring template surface and overlay GPU resources…',
    failed: 'Template 3D renderer unavailable.',
    disposed: 'Template scene disposed.',
  }),
  [SCENE_KINDS.CONNECTOME]: Object.freeze({
    ready: 'Native connectome preview ready (unregistered native space).',
    lost: 'WebGL context lost on connectome view. Waiting for restoration.',
    restoring: 'Restoring native connectome WebGL context…',
    failed: 'Connectome 3D renderer unavailable.',
    disposed: 'Connectome view disposed.',
  }),
  [SCENE_KINDS.PLANNED_ANATOMY]: Object.freeze({
    ready: 'Planned reference anatomy ready (measured geometry budgets).',
    lost: 'WebGL context lost on planned anatomy view. Waiting for restoration.',
    restoring: 'Restoring planned anatomy geometry and GPU buffers…',
    failed: 'Planned anatomy 3D renderer unavailable.',
    disposed: 'Planned anatomy view disposed.',
  }),
  [SCENE_KINDS.SVG_SENSOR]: Object.freeze({
    ready: '2D schematic sensor display active (WebGL not required).',
    lost: '2D schematic sensor display active (3D WebGL unavailable/lost).',
    restoring: '2D schematic sensor display active (3D WebGL restoring).',
    failed: '2D schematic sensor display active (3D WebGL failed).',
    disposed: '2D schematic sensor display disposed.',
  }),
});

/**
 * Distinguish software WebGL (e.g., SwiftShader / llvmpipe / ANGLE SwiftShader)
 * from physical hardware GPU drivers without making unverified GPU claims.
 */
export function classifyWebGLEnvironment(gl) {
  if (!gl || typeof gl.getParameter !== 'function') {
    return Object.freeze({
      environment: 'webgl_unavailable',
      is_software_webgl: false,
      physical_gpu_validated: false,
      renderer_string: null,
      governance: GOVERNANCE,
    });
  }
  let rendererStr = null;
  try {
    let unmasked = null;
    const debugExt = typeof gl.getExtension === 'function' ? gl.getExtension('WEBGL_debug_renderer_info') : null;
    if (debugExt && debugExt.UNMASKED_RENDERER_WEBGL !== undefined) {
      const rawUnmasked = gl.getParameter(debugExt.UNMASKED_RENDERER_WEBGL);
      if (typeof rawUnmasked === 'string' && rawUnmasked.trim()) {
        unmasked = rawUnmasked.trim();
      }
    }
    const raw = gl.getParameter(gl.RENDERER);
    const masked = typeof raw === 'string' && raw.trim() ? raw.trim() : null;
    rendererStr = unmasked || masked;
  } catch (_err) {
    rendererStr = null;
  }
  const isSoftware = Boolean(
    rendererStr && /swiftshader|llvmpipe|softpipe|mesa\s+offscreen|basic\s+render/i.test(rendererStr)
  );
  return Object.freeze({
    environment: isSoftware ? 'software_webgl_swiftshader' : 'hardware_or_unidentified_webgl',
    is_software_webgl: isSoftware,
    physical_gpu_validated: false, // Synthetic browser tests never certify physical GPU fleet behavior.
    renderer_string: rendererStr,
    governance: GOVERNANCE,
  });
}

function writeStatusElement(statusEl, { text, state, ready, sceneKind }) {
  if (!statusEl) return;
  if ('textContent' in statusEl && typeof text === 'string') {
    statusEl.textContent = text;
  }
  if (statusEl.dataset) {
    statusEl.dataset.webglState = state;
    statusEl.dataset.webglReady = String(Boolean(ready));
    statusEl.dataset.sceneKind = sceneKind;
  }
}

/**
 * Wrap a single `#752` / `#776` WebGL scene mount with:
 *   - `#766` `createWebGLLifecycleManager`
 *   - Synchronous visible `#status` + `dataset.webglReady` sync (never stale READY)
 *   - Generation-pinned stale-callback rejection (`createStaleSafeCallbacks`)
 *   - Microtask/rAF-safe `wrapRenderHook` rejecting lost-context or null.trim draws
 */
export function createManagedSceneAdapter({
  sceneKind = SCENE_KINDS.TEMPLATE,
  statusElement = null,
  readyStatusText = null,
  onStatus = () => {},
  onStateChange = () => {},
  signal = null,
  maxRestoreAttempts = 5,
  visible = true,
  autoDisposeRenderer = true,
  autoRemoveCanvas = false,
  requestAnimationFrameFn,
  cancelAnimationFrameFn,
} = {}) {
  const webglRequired = !NON_WEBGL_KINDS.has(sceneKind);
  const copy = DEFAULT_STATUS_COPY[sceneKind] || DEFAULT_STATUS_COPY[SCENE_KINDS.TEMPLATE];
  let callbackGeneration = 0;
  let lastCustomReadyText = readyStatusText || copy.ready;
  let attachedGl = null;
  let nonWebglAttached = false;
  let nonWebglDisposed = Boolean(signal?.aborted);
  let nonWebglVisible = Boolean(visible);

  function buildNonWebglSnapshot(reasonOverride = null) {
    const disposedNow = nonWebglDisposed || Boolean(signal?.aborted);
    const ready = !disposedNow && nonWebglAttached;
    const state = disposedNow
      ? WEBGL_STATES.DISPOSED
      : ready
        ? WEBGL_STATES.CONTEXT_READY
        : WEBGL_STATES.INITIALIZING;
    const reason = reasonOverride || (disposedNow ? 'DISPOSED' : ready ? 'NON_WEBGL_SVG_READY' : 'INITIALIZING');
    return Object.freeze({
      schema_version: SCHEMA_VERSION,
      state,
      ready,
      usable: ready,
      render_suspended: !ready,
      reason,
      visible: nonWebglVisible,
      loop_active: false,
      controls_suspended: false,
      scene_kind: sceneKind,
      webgl_required: false,
      environment: classifyWebGLEnvironment(null),
      governance: GOVERNANCE,
    });
  }

  function emitStatus(text, snapshot) {
    writeStatusElement(statusElement, {
      text,
      state: snapshot.state,
      ready: snapshot.ready,
      sceneKind,
    });
    try {
      onStatus(text, snapshot);
    } catch (_err) {
      // Status callbacks must not break lifecycle cleanup.
    }
  }

  const manager = createWebGLLifecycleManager({
    signal,
    maxRestoreAttempts,
    visible,
    autoDisposeRenderer,
    autoRemoveCanvas,
    requestAnimationFrameFn,
    cancelAnimationFrameFn,
    onStateChange(snap) {
      let msg = copy.ready;
      if (snap.state === WEBGL_STATES.LOST) msg = copy.lost;
      else if (snap.state === WEBGL_STATES.RESTORING) msg = copy.restoring;
      else if (snap.state === WEBGL_STATES.FAILED) msg = `${copy.failed} (${snap.reason})`;
      else if (snap.state === WEBGL_STATES.DISPOSED) msg = copy.disposed;
      else if (snap.state === WEBGL_STATES.CONTEXT_READY) msg = lastCustomReadyText || copy.ready;

      emitStatus(msg, snap);
      try {
        onStateChange({
          ...snap,
          scene_kind: sceneKind,
          webgl_required: webglRequired,
          status_text: msg,
        });
      } catch (_err) {
        // Ignore observer errors.
      }
    },
  });

  if (!webglRequired && signal && typeof signal.addEventListener === 'function') {
    signal.addEventListener('abort', () => {
      if (!nonWebglDisposed) {
        dispose('ABORT_SIGNAL');
      }
    }, { once: true });
  }

  function attach(opts = {}) {
    callbackGeneration += 1;
    if (!webglRequired) {
      nonWebglDisposed = Boolean(signal?.aborted);
      nonWebglAttached = !nonWebglDisposed;
      const snap = buildNonWebglSnapshot(nonWebglDisposed ? 'NAVIGATION_ABORTED' : 'NON_WEBGL_SVG_READY');
      emitStatus(nonWebglDisposed ? copy.disposed : (lastCustomReadyText || copy.ready), snap);
      return snap;
    }

    attachedGl = opts.gl || opts.renderer?.getContext?.() || null;
    const snap = manager.attachRenderer({
      renderer: opts.renderer,
      canvas: opts.canvas,
      controls: opts.controls,
      gl: opts.gl,
      onResize: opts.onResize,
      onRestoreResources: opts.onRestoreResources,
      onRender(frameInfo) {
        if (typeof opts.onRender === 'function') {
          opts.onRender(frameInfo);
        } else if (opts.renderer && opts.scene && opts.camera) {
          opts.renderer.render(opts.scene, opts.camera);
        }
      },
    });
    if (opts.autoStart !== false && snap.state === WEBGL_STATES.CONTEXT_READY) {
      manager.startLoop();
    }
    return snap;
  }

  function getCurrentState() {
    if (!webglRequired) {
      return buildNonWebglSnapshot();
    }
    const base = manager.getState();
    return Object.freeze({
      ...base,
      scene_kind: sceneKind,
      webgl_required: webglRequired,
      environment: classifyWebGLEnvironment(attachedGl),
    });
  }

  /**
   * Wrap status/selection/ready callbacks so any late callback emitted after:
   *  - manager disposal / abort signal,
   *  - generation advance (`invalidateCallbacks()` / re-attach),
   *  - WebGL context loss/restoration/failure (for readiness messages)
   * is cleanly dropped instead of painting a stale READY indicator.
   */
  function createStaleSafeCallbacks(handlers = {}) {
    const boundGen = callbackGeneration;
    const isActive = ({ allowDuringLoss = false } = {}) => {
      if (signal?.aborted || boundGen !== callbackGeneration) return false;
      const st = getCurrentState();
      if (st.state === WEBGL_STATES.DISPOSED || st.state === WEBGL_STATES.FAILED) return false;
      if (!allowDuringLoss && webglRequired && st.state !== WEBGL_STATES.CONTEXT_READY) return false;
      if (!webglRequired && st.state !== WEBGL_STATES.CONTEXT_READY) return false;
      return true;
    };

    return Object.freeze({
      isCurrent: () => isActive({ allowDuringLoss: true }),
      onStatus(nextText) {
        if (!isActive({ allowDuringLoss: false })) return false;
        if (typeof nextText === 'string' && nextText.trim()) {
          lastCustomReadyText = nextText;
        }
        emitStatus(lastCustomReadyText, getCurrentState());
        return true;
      },
      onSelect(id, meta) {
        if (!isActive({ allowDuringLoss: false })) return false;
        handlers.onSelect?.(id, meta);
        return true;
      },
      onDataReady(payload) {
        if (!isActive({ allowDuringLoss: false })) return false;
        handlers.onDataReady?.(payload);
        return true;
      },
    });
  }

  /**
   * Wrap custom render or queueMicrotask deferred callbacks (e.g. #776
   * `createPlannedAnatomyScene`) so they abort safely if context was lost or
   * disposed before the microtask/frame ran, trapping any Three.js null.trim.
   */
  function wrapRenderHook(renderFn) {
    return (...args) => {
      const st = manager.getState();
      if (st.state !== WEBGL_STATES.CONTEXT_READY || !st.visible || st.render_suspended) {
        return false;
      }
      if (attachedGl && typeof attachedGl.isContextLost === 'function' && attachedGl.isContextLost()) {
        manager.markLost('WEBGL_CONTEXT_LOST_BEFORE_WRAPPED_RENDER');
        return false;
      }
      try {
        renderFn?.(...args);
        if (attachedGl && typeof attachedGl.isContextLost === 'function' && attachedGl.isContextLost()) {
          manager.markLost('WEBGL_CONTEXT_LOST_DURING_WRAPPED_RENDER');
          return false;
        }
        return true;
      } catch (err) {
        if (isNullTrimContextError(err)) {
          manager.markLost(`WEBGL_NULL_TRIM_TRAPPED:${err?.message || 'null.trim'}`);
          return false;
        }
        manager.markFailed(`WEBGL_WRAPPED_RENDER_FAILED:${err?.message || String(err)}`);
        return false;
      }
    };
  }

  function invalidateCallbacks() {
    callbackGeneration += 1;
  }

  function dispose(reason = 'DISPOSED') {
    callbackGeneration += 1;
    attachedGl = null;
    if (!webglRequired) {
      if (nonWebglDisposed) return buildNonWebglSnapshot(reason);
      nonWebglDisposed = true;
      const snap = buildNonWebglSnapshot(reason);
      emitStatus(copy.disposed, snap);
      return snap;
    }
    return manager.dispose(reason);
  }

  return Object.freeze({
    scene_kind: sceneKind,
    webgl_required: webglRequired,
    attach,
    startLoop: () => (webglRequired ? manager.startLoop() : !nonWebglDisposed),
    stopLoop: () => { if (webglRequired) manager.stopLoop(); },
    renderOnce: (ts) => (webglRequired ? manager.renderOnce(ts) : !nonWebglDisposed),
    setVisible: (v) => {
      if (webglRequired) return manager.setVisible(v);
      nonWebglVisible = Boolean(v);
      return buildNonWebglSnapshot();
    },
    handleContextLost: (e) => manager.handleContextLost(e),
    handleContextRestored: () => manager.handleContextRestored(),
    markLost: (r, o) => manager.markLost(r, o),
    markFailed: (r) => manager.markFailed(r),
    wrapRenderHook,
    createStaleSafeCallbacks,
    invalidateCallbacks,
    dispose,
    getState: getCurrentState,
  });
}

/**
 * Host-level coordinator across multiple views (`anatomy`, `eeg`, `connectome`,
 * `topology`, `mapper`). Ensures view transitions abort stale async mounts,
 * suspend inactive WebGL loops cleanly, never allow an inactive/lost WebGL
 * scene to overwrite `#status` with READY, and keep 2D SVG views alive when
 * WebGL is unavailable or lost.
 */
export function createAtlasViewportLifecycleCoordinator({
  statusElement = null,
  detailElement = null,
  onStateChange = () => {},
} = {}) {
  let activeViewId = null;
  let navigationSeq = 0;
  const views = new Map();

  function updateHostDetail(text) {
    if (detailElement && 'textContent' in detailElement && typeof text === 'string') {
      detailElement.textContent = text;
    }
  }

  function registerView(viewId, {
    sceneKind,
    sceneApi = null,
    adapter = null,
    abortController = null,
    isContextLost = null,
  } = {}) {
    const existing = views.get(viewId);
    if (existing) {
      existing.adapter?.invalidateCallbacks?.();
      existing.abortController?.abort?.();
      existing.adapter?.dispose?.('VIEW_REPLACED');
      existing.sceneApi?.dispose?.();
    }
    const record = {
      viewId,
      sceneKind: sceneKind || SCENE_KINDS.TEMPLATE,
      sceneApi,
      adapter,
      abortController,
      isContextLost,
      generation: navigationSeq,
    };
    views.set(viewId, record);
    return record;
  }

  function activateView(viewId, { detailText = null } = {}) {
    navigationSeq += 1;
    activeViewId = viewId;
    for (const [id, rec] of views.entries()) {
      const isTarget = id === viewId;
      rec.adapter?.setVisible?.(isTarget);
      rec.sceneApi?.setVisible?.(isTarget);
    }
    if (detailText !== null) updateHostDetail(detailText);

    const active = views.get(viewId);
    if (active?.adapter) {
      const st = active.adapter.getState();
      const lostExternally = Boolean(active.isContextLost?.() && active.adapter.webgl_required);
      const effectiveReady = Boolean(st.ready && !lostExternally);
      const effectiveState = lostExternally ? WEBGL_STATES.LOST : st.state;
      const copy = DEFAULT_STATUS_COPY[active.sceneKind];
      writeStatusElement(statusElement, {
        text: effectiveReady
          ? (copy?.ready || 'Ready')
          : lostExternally
            ? (copy?.lost || `${active.sceneKind}: lost`)
            : `${active.sceneKind}: ${effectiveState} (${st.reason})`,
        state: effectiveState,
        ready: effectiveReady,
        sceneKind: active.sceneKind,
      });
      onStateChange({ activeViewId, ...st, state: effectiveState, ready: effectiveReady });
    }
    return activeViewId;
  }

  function canEmitForView(viewId, seq) {
    const rec = views.get(viewId);
    return Boolean(rec && activeViewId === viewId && seq === rec.generation && !rec.abortController?.signal?.aborted);
  }

  function disposeView(viewId, reason = 'VIEW_DISPOSED') {
    const rec = views.get(viewId);
    if (!rec) return false;
    rec.adapter?.invalidateCallbacks?.();
    rec.abortController?.abort?.();
    rec.adapter?.dispose?.(reason);
    rec.sceneApi?.dispose?.();
    views.delete(viewId);
    if (activeViewId === viewId) activeViewId = null;
    return true;
  }

  function disposeAll(reason = 'COORDINATOR_DISPOSED') {
    navigationSeq += 1;
    for (const viewId of [...views.keys()]) {
      disposeView(viewId, reason);
    }
  }

  return Object.freeze({
    registerView,
    activateView,
    canEmitForView,
    disposeView,
    disposeAll,
    getActiveViewId: () => activeViewId,
    getSnapshot() {
      const out = {};
      for (const [id, rec] of views.entries()) {
        out[id] = rec.adapter ? rec.adapter.getState() : { sceneKind: rec.sceneKind, ready: null };
      }
      return Object.freeze({
        schema_version: SCHEMA_VERSION,
        active_view_id: activeViewId,
        navigation_seq: navigationSeq,
        views: Object.freeze(out),
        governance: GOVERNANCE,
      });
    },
  });
}

/**
 * Wrap a `#752` (`unified_scene_runtime.mjs`) shared runtime lease so:
 *  - Switching views while the shared WebGL context is already lost emits LOST
 *    and blocks stale READY status updates.
 *  - `move()` aborts immediately if `gl.isContextLost()` turned true before
 *    DOM `webglcontextlost` arrives, and traps any Three.js `null.trim`.
 */
export function wrapSharedRuntimeLease(
  lease,
  {
    sceneKind = SCENE_KINDS.TEMPLATE,
    statusElement = null,
    readyStatusText = null,
    onStatus = () => {},
  } = {},
) {
  const copy = DEFAULT_STATUS_COPY[sceneKind] || DEFAULT_STATUS_COPY[SCENE_KINDS.TEMPLATE];
  let lastReadyText = readyStatusText || copy.ready;

  const isContextLost = () => {
    const gl = lease?.renderer?.getContext?.();
    return Boolean(lease?.lost || (gl && typeof gl.isContextLost === 'function' && gl.isContextLost()));
  };

  function publishStatus(text, ready, state) {
    writeStatusElement(statusElement, { text, state, ready, sceneKind });
    try {
      onStatus(text, Object.freeze({
        schema_version: SCHEMA_VERSION,
        scene_kind: sceneKind,
        state,
        ready,
        active: Boolean(lease?.active),
        lost: !ready,
        governance: GOVERNANCE,
      }));
    } catch (_err) {
      // Ignore observer failures.
    }
  }

  return Object.freeze({
    scene_kind: sceneKind,
    isContextLost,
    setVisible(visible) {
      const next = Boolean(visible);
      lease?.setVisible?.(next);
      if (next && isContextLost()) {
        publishStatus(copy.lost, false, WEBGL_STATES.LOST);
      }
      return !isContextLost();
    },
    move(command) {
      if (!lease || isContextLost() || !lease.active) return false;
      try {
        return Boolean(lease.move?.(command));
      } catch (err) {
        if (isNullTrimContextError(err)) {
          publishStatus(copy.lost, false, WEBGL_STATES.LOST);
          return false;
        }
        publishStatus(`${copy.failed} (${err?.message || 'MOVE_FAILED'})`, false, WEBGL_STATES.FAILED);
        return false;
      }
    },
    emitStatusIfReady(nextText) {
      if (isContextLost()) {
        publishStatus(copy.lost, false, WEBGL_STATES.LOST);
        return false;
      }
      if (!lease?.active) return false;
      if (typeof nextText === 'string' && nextText.trim()) lastReadyText = nextText;
      publishStatus(lastReadyText, true, WEBGL_STATES.CONTEXT_READY);
      return true;
    },
    getStatusSnapshot() {
      const lostNow = isContextLost();
      const gl = lease?.renderer?.getContext?.() || null;
      return Object.freeze({
        schema_version: SCHEMA_VERSION,
        scene_kind: sceneKind,
        state: lostNow ? WEBGL_STATES.LOST : WEBGL_STATES.CONTEXT_READY,
        ready: !lostNow && Boolean(lease?.active),
        lost: lostNow,
        environment: classifyWebGLEnvironment(gl),
        governance: GOVERNANCE,
      });
    },
  });
}

export {
  WEBGL_STATES,
  GOVERNANCE,
  isNullTrimContextError,
  installWebGLInfoLogGuard,
  probeWebGLCapabilities,
};
