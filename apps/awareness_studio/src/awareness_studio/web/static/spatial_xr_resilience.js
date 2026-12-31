/* Resilient WebXR lifecycle and WebGL/canvas context-loss handling.
 * Standalone module extending Codex draft #699 without modifying spatial_xr.js.
 * Mocked capability/session checks NEVER claim physical headset validation.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 */
(function (root) {
  'use strict';

  const FALLBACK_SUFFIX = ' Desktop controls remain active. Capability checks do not establish physical headset validation.';

  function classifyXRError(err) {
    if (!err) return 'runtime_error';
    const name = String(err.name || '');
    const message = String(err.message || '').toLowerCase();
    if (name === 'NotAllowedError' || name === 'AbortError' || message.includes('cancel') || message.includes('declined') || message.includes('denied')) {
      return 'cancelled';
    }
    if (name === 'SecurityError' || message.includes('secure context')) {
      return 'security_blocked';
    }
    if (name === 'NotSupportedError' || message.includes('unsupported') || message.includes('not available')) {
      return 'unsupported';
    }
    if (message.includes('webgl') || message.includes('context') || message.includes('shader')) {
      return 'context_error';
    }
    if (message.includes('ended during initialization')) {
      return 'cancelled';
    }
    return 'runtime_error';
  }

  function messageForSupportReason(reason) {
    switch (reason) {
      case 'insecure_context':
        return 'Immersive WebXR unavailable: a secure HTTPS or localhost context is required.' + FALLBACK_SUFFIX;
      case 'no_webxr_api':
        return 'Immersive WebXR unavailable: this browser does not expose navigator.xr.' + FALLBACK_SUFFIX;
      case 'immersive_vr_unsupported':
        return 'Immersive WebXR unavailable: immersive-vr is not supported on this device.' + FALLBACK_SUFFIX;
      case 'capability_check_failed':
        return 'Immersive WebXR capability check failed.' + FALLBACK_SUFFIX;
      case 'supported':
        return 'WebXR immersive-vr reports available. Session starts only on explicit user action; physical headset testing is not yet verified.';
      default:
        return 'Immersive WebXR status unknown.' + FALLBACK_SUFFIX;
    }
  }

  function messageForErrorKind(kind) {
    switch (kind) {
      case 'cancelled':
        return 'Immersive session was cancelled or ended before starting.' + FALLBACK_SUFFIX;
      case 'security_blocked':
        return 'Immersive session blocked by browser security policy.' + FALLBACK_SUFFIX;
      case 'unsupported':
        return 'Immersive session is not supported on this browser or device.' + FALLBACK_SUFFIX;
      case 'context_error':
        return 'Immersive graphics context could not be initialized or was lost.' + FALLBACK_SUFFIX;
      default:
        return 'Immersive session encountered an unexpected error.' + FALLBACK_SUFFIX;
    }
  }

  function createXRController(options = {}) {
    const xr = options.xr || null;
    const win = options.win || (typeof window !== 'undefined' ? window : null);
    const nav = options.navigatorObj || (typeof navigator !== 'undefined' ? navigator : null);
    const getMode = typeof options.getMode === 'function' ? options.getMode : () => 'workflow';
    const onStateChange = typeof options.onStateChange === 'function' ? options.onStateChange : () => {};
    const onAnnounce = typeof options.onAnnounce === 'function' ? options.onAnnounce : () => {};
    const onLockControls = typeof options.onLockControls === 'function' ? options.onLockControls : () => {};
    const onRestoreFocus = typeof options.onRestoreFocus === 'function' ? options.onRestoreFocus : () => {};

    let state = {
      status: 'idle',
      reason: 'not_checked',
      message: 'WebXR capability has not been checked yet. Desktop controls remain active.',
      errorKind: null,
      physicalHeadsetValidated: false,
    };
    let activeSession = null;
    let sessionEndedFlag = false;
    let destroyed = false;

    function setState(patch, announceOpts = null) {
      if (destroyed) return getState();
      state = Object.assign({}, state, patch, { physicalHeadsetValidated: false });
      try { onStateChange(getState()); } catch (_) { /* ignore */ }
      if (announceOpts && state.message) {
        onAnnounce(state.message, announceOpts);
      }
      return getState();
    }

    function getState() {
      return Object.assign({}, state);
    }

    async function probeSupport() {
      if (destroyed) return getState();
      setState({ status: 'checking', reason: 'checking', message: 'Checking WebXR capability without starting a session…', errorKind: null });

      if (!win || !win.isSecureContext) {
        return setState({
          status: 'desktop_only',
          reason: 'insecure_context',
          message: messageForSupportReason('insecure_context'),
          errorKind: 'security_blocked',
        });
      }
      if (!nav || !nav.xr || !xr || typeof xr.supported !== 'function') {
        return setState({
          status: 'desktop_only',
          reason: 'no_webxr_api',
          message: messageForSupportReason('no_webxr_api'),
          errorKind: 'unsupported',
        });
      }
      try {
        const ok = await xr.supported();
        if (destroyed) return getState();
        if (ok === true) {
          return setState({
            status: 'ready',
            reason: 'supported',
            message: messageForSupportReason('supported'),
            errorKind: null,
          });
        }
        return setState({
          status: 'desktop_only',
          reason: 'immersive_vr_unsupported',
          message: messageForSupportReason('immersive_vr_unsupported'),
          errorKind: 'unsupported',
        });
      } catch (_) {
        if (destroyed) return getState();
        return setState({
          status: 'desktop_only',
          reason: 'capability_check_failed',
          message: messageForSupportReason('capability_check_failed'),
          errorKind: 'runtime_error',
        });
      }
    }

    async function enter({ userGesture = true } = {}) {
      if (destroyed) return { ok: false, reason: 'destroyed' };
      if (userGesture !== true) {
        const next = setState({
          status: state.status === 'ready' ? 'ready' : 'desktop_only',
          reason: 'gesture_required',
          message: 'WebXR sessions require an explicit user gesture (click or Enter/V).' + FALLBACK_SUFFIX,
          errorKind: 'security_blocked',
        }, { priority: 'polite', category: 'xr' });
        return { ok: false, reason: 'gesture_required', state: next };
      }
      if (state.status === 'requesting' || state.status === 'active' || state.status === 'ending') {
        return { ok: false, reason: 'busy', state: getState() };
      }
      if (!win || !win.isSecureContext || !xr || typeof xr.start !== 'function') {
        const reason = !win || !win.isSecureContext ? 'insecure_context' : 'no_webxr_api';
        const next = setState({
          status: 'desktop_only',
          reason,
          message: messageForSupportReason(reason),
          errorKind: reason === 'insecure_context' ? 'security_blocked' : 'unsupported',
        }, { priority: 'assertive', category: 'xr' });
        return { ok: false, reason, state: next };
      }

      sessionEndedFlag = false;
      onLockControls(true);
      setState({
        status: 'requesting',
        reason: 'requesting',
        message: 'Requesting immersive WebXR session…',
        errorKind: null,
      }, { priority: 'polite', category: 'xr' });

      try {
        const handle = await xr.start({
          mode: getMode(),
          onEnd: () => {
            sessionEndedFlag = true;
            activeSession = null;
            if (!destroyed) {
              onLockControls(false);
              setState({
                status: 'ready',
                reason: 'ended',
                message: 'Immersive session ended.' + FALLBACK_SUFFIX,
                errorKind: null,
              }, { priority: 'polite', category: 'xr' });
              onRestoreFocus();
            }
          },
          onError: (err) => {
            const kind = classifyXRError(err);
            if (!destroyed) {
              setState({
                status: 'error',
                reason: kind,
                message: messageForErrorKind(kind),
                errorKind: kind,
              }, { priority: 'assertive', category: 'xr' });
            }
          },
        });

        if (destroyed || sessionEndedFlag) {
          if (!sessionEndedFlag && handle && typeof handle.end === 'function') {
            try { await handle.end(); } catch (_) { /* ignore */ }
          }
          onLockControls(false);
          return { ok: false, reason: destroyed ? 'destroyed' : 'cancelled', state: getState() };
        }

        activeSession = handle || null;
        const next = setState({
          status: 'active',
          reason: 'active',
          message: 'Immersive session active. Conceptual synthetic geometry only; exit anytime to return to desktop controls.',
          errorKind: null,
        }, { priority: 'polite', category: 'xr' });
        return { ok: true, state: next };
      } catch (err) {
        const kind = classifyXRError(err);
        activeSession = null;
        onLockControls(false);
        const next = setState({
          status: kind === 'unsupported' || kind === 'security_blocked' ? 'desktop_only' : 'error',
          reason: kind,
          message: messageForErrorKind(kind),
          errorKind: kind,
        }, { priority: 'assertive', category: 'xr' });
        onRestoreFocus();
        return { ok: false, reason: kind, state: next };
      }
    }

    async function exit() {
      if (!activeSession || state.status === 'ending') return false;
      const session = activeSession;
      activeSession = null;
      if (!destroyed) {
        setState({ status: 'ending', reason: 'ending', message: 'Ending immersive session…' });
      }
      try {
        if (typeof session.end === 'function') await session.end();
      } catch (_) {
        sessionEndedFlag = true;
        if (!destroyed) {
          onLockControls(false);
          setState({
            status: 'ready',
            reason: 'ended',
            message: 'Immersive session ended.' + FALLBACK_SUFFIX,
            errorKind: null,
          }, { priority: 'polite', category: 'xr' });
          onRestoreFocus();
        }
      }
      return true;
    }

    return {
      getState,
      probeSupport,
      enter,
      exit,
      destroy() {
        if (destroyed) return;
        destroyed = true;
        const session = activeSession;
        activeSession = null;
        if (session && typeof session.end === 'function') {
          try { Promise.resolve(session.end()).catch(() => {}); } catch (_) { /* ignore */ }
        }
      },
    };
  }

  function attachContextResilience(canvasEl, options = {}) {
    const {
      onContextLost = () => {},
      onContextRestored = () => {},
      onAnnounce = () => {},
    } = options;

    let contextState = canvasEl ? 'ok' : 'unavailable';
    let lastReason = canvasEl ? null : 'canvas_missing';
    let destroyed = false;

    const handleLost = (event) => {
      if (destroyed) return;
      if (event && typeof event.preventDefault === 'function') {
        event.preventDefault();
      }
      contextState = 'lost';
      lastReason = 'webglcontextlost';
      const message = 'Spatial rendering context was lost. Waiting for recovery; accessible stage navigation remains usable.';
      onAnnounce(message, { priority: 'assertive', category: 'context' });
      try { onContextLost({ reason: lastReason, message }); } catch (_) { /* ignore */ }
    };

    const handleRestored = () => {
      if (destroyed) return;
      contextState = 'restored';
      lastReason = null;
      const message = 'Spatial rendering context restored.';
      onAnnounce(message, { priority: 'polite', category: 'context' });
      try { onContextRestored({ message }); } catch (_) { /* ignore */ }
    };

    if (canvasEl && typeof canvasEl.addEventListener === 'function') {
      canvasEl.addEventListener('webglcontextlost', handleLost);
      canvasEl.addEventListener('webglcontextrestored', handleRestored);
    }

    return {
      getContextState() {
        return { state: contextState, reason: lastReason };
      },
      reportUnavailable(reason = 'context_unavailable') {
        if (destroyed) return;
        contextState = 'unavailable';
        lastReason = String(reason);
        onAnnounce(
          'Spatial rendering unavailable (' + lastReason + '). Use the accessible stage list below.',
          { priority: 'assertive', category: 'context' }
        );
        try { onContextLost({ reason: lastReason, message: 'Spatial rendering unavailable.' }); } catch (_) { /* ignore */ }
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        if (canvasEl && typeof canvasEl.removeEventListener === 'function') {
          canvasEl.removeEventListener('webglcontextlost', handleLost);
          canvasEl.removeEventListener('webglcontextrestored', handleRestored);
        }
      },
    };
  }

  root.NTSSpatialXRResilience = Object.freeze({
    FALLBACK_SUFFIX,
    classifyXRError,
    messageForSupportReason,
    messageForErrorKind,
    createXRController,
    attachContextResilience,
  });
})(typeof window !== 'undefined' ? window : globalThis);
