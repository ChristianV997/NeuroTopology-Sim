/* Accessibility preferences, focus management, and touch gestures for spatial views.
 * Standalone module extending Codex draft #699 without modifying its rendering engine.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 * Synthetic conceptual UI only; no anatomical data or physical headset claims.
 */
(function (root) {
  'use strict';

  const MEDIA_QUERIES = Object.freeze({
    reducedMotion: '(prefers-reduced-motion: reduce)',
    highContrast: '(prefers-contrast: more)',
    forcedColors: '(forced-colors: active)',
    touchMode: '(pointer: coarse)',
  });

  const DATA_ATTRS = Object.freeze({
    reducedMotion: 'data-a11y-reduced-motion',
    highContrast: 'data-a11y-high-contrast',
    forcedColors: 'data-a11y-forced-colors',
    touchMode: 'data-a11y-touch-mode',
  });

  const FOCUSABLE_SELECTOR = [
    'button:not(:disabled)',
    '[href]',
    'input:not(:disabled)',
    'select:not(:disabled)',
    'textarea:not(:disabled)',
    '[tabindex]:not([tabindex="-1"])',
  ].join(', ');

  function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
  }

  function resolveAttributeTarget(rootEl) {
    if (!rootEl) return null;
    if (typeof rootEl.setAttribute === 'function') return rootEl;
    if (rootEl.documentElement && typeof rootEl.documentElement.setAttribute === 'function') {
      return rootEl.documentElement;
    }
    return null;
  }

  function applyAttributes(rootEl, state) {
    const target = resolveAttributeTarget(rootEl);
    if (!target) return;
    for (const key of Object.keys(DATA_ATTRS)) {
      target.setAttribute(DATA_ATTRS[key], state[key] ? 'true' : 'false');
    }
  }

  function createPreferencesController(rootEl, options = {}) {
    const win = options.win || (typeof window !== 'undefined' ? window : null);
    const listeners = new Set();
    if (typeof options.onChange === 'function') listeners.add(options.onChange);

    const mediaDetected = {
      reducedMotion: false,
      highContrast: false,
      forcedColors: false,
      touchMode: false,
    };
    const overrides = {};
    if (options.initial && typeof options.initial === 'object') {
      for (const key of Object.keys(MEDIA_QUERIES)) {
        if (typeof options.initial[key] === 'boolean') overrides[key] = options.initial[key];
      }
    }

    let destroyed = false;
    const cleanups = [];

    function computeState() {
      const next = {};
      for (const key of Object.keys(MEDIA_QUERIES)) {
        next[key] = Object.prototype.hasOwnProperty.call(overrides, key)
          ? Boolean(overrides[key])
          : Boolean(mediaDetected[key]);
      }
      return next;
    }

    function notify() {
      if (destroyed) return;
      const snapshot = computeState();
      applyAttributes(rootEl, snapshot);
      for (const fn of Array.from(listeners)) {
        try { fn(snapshot); } catch (_) { /* listener isolation */ }
      }
    }

    if (win && typeof win.matchMedia === 'function') {
      for (const [key, query] of Object.entries(MEDIA_QUERIES)) {
        let mql;
        try {
          mql = win.matchMedia(query);
        } catch (_) {
          continue;
        }
        if (!mql) continue;
        mediaDetected[key] = Boolean(mql.matches);
        const handler = (event) => {
          if (destroyed) return;
          mediaDetected[key] = Boolean(event && 'matches' in event ? event.matches : mql.matches);
          notify();
        };
        if (typeof mql.addEventListener === 'function') {
          mql.addEventListener('change', handler);
          cleanups.push(() => {
            if (typeof mql.removeEventListener === 'function') mql.removeEventListener('change', handler);
          });
        } else if (typeof mql.addListener === 'function') {
          mql.addListener(handler);
          cleanups.push(() => {
            if (typeof mql.removeListener === 'function') mql.removeListener(handler);
          });
        }
      }
    }

    applyAttributes(rootEl, computeState());

    return {
      getState() {
        return computeState();
      },
      setOverride(key, value) {
        if (destroyed || !Object.prototype.hasOwnProperty.call(MEDIA_QUERIES, key)) return false;
        if (typeof value !== 'boolean') return false;
        overrides[key] = value;
        notify();
        return true;
      },
      clearOverride(key) {
        if (destroyed || !Object.prototype.hasOwnProperty.call(MEDIA_QUERIES, key)) return false;
        delete overrides[key];
        notify();
        return true;
      },
      subscribe(fn) {
        if (destroyed || typeof fn !== 'function') return () => {};
        listeners.add(fn);
        return () => listeners.delete(fn);
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        while (cleanups.length) {
          const cleanup = cleanups.pop();
          try { cleanup(); } catch (_) { /* ignore */ }
        }
        listeners.clear();
      },
    };
  }

  function isElementConnected(el) {
    if (!el) return false;
    if (typeof el.isConnected === 'boolean') return el.isConnected;
    return true;
  }

  function isFocusableElement(el) {
    if (!el || typeof el.focus !== 'function') return false;
    if (el.disabled || el.hidden) return false;
    if (typeof el.getAttribute === 'function' && el.getAttribute('aria-hidden') === 'true') return false;
    return true;
  }

  function getFocusableElements(container) {
    if (!container || typeof container.querySelectorAll !== 'function') return [];
    const list = Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR));
    return list.filter(isFocusableElement);
  }

  function createFocusManager(options = {}) {
    const doc = options.doc || (typeof document !== 'undefined' ? document : null);
    let savedElement = null;
    let savedFallback = null;

    function safeFocus(el) {
      if (!isFocusableElement(el) || !isElementConnected(el)) return false;
      try {
        el.focus();
        return true;
      } catch (_) {
        return false;
      }
    }

    return {
      saveFocus(fallbackEl = null) {
        savedElement = doc ? doc.activeElement || null : null;
        savedFallback = fallbackEl || null;
        return savedElement;
      },
      restoreFocus(explicitFallback = null) {
        if (safeFocus(savedElement)) {
          savedElement = null;
          return true;
        }
        savedElement = null;
        if (safeFocus(explicitFallback)) return true;
        return safeFocus(savedFallback);
      },
      getFocusableElements,
      trapFocus(container, { onEscape } = {}) {
        if (!container || typeof container.addEventListener !== 'function') {
          return () => {};
        }
        const handleKeydown = (event) => {
          if (!event || container.hidden) return;
          if (event.key === 'Escape') {
            if (typeof event.preventDefault === 'function') event.preventDefault();
            if (typeof onEscape === 'function') onEscape(event);
            return;
          }
          if (event.key !== 'Tab') return;
          const items = getFocusableElements(container);
          if (!items.length) {
            return;
          }
          const first = items[0];
          const last = items[items.length - 1];
          const active = doc ? doc.activeElement : null;
          if (event.shiftKey) {
            if (active === first || !items.includes(active)) {
              if (typeof event.preventDefault === 'function') event.preventDefault();
              safeFocus(last);
            }
          } else if (active === last || !items.includes(active)) {
            if (typeof event.preventDefault === 'function') event.preventDefault();
            safeFocus(first);
          }
        };
        container.addEventListener('keydown', handleKeydown);
        return () => {
          if (typeof container.removeEventListener === 'function') {
            container.removeEventListener('keydown', handleKeydown);
          }
        };
      },
    };
  }

  function pointerDistance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
  }

  const NATIVE_TOUCH_TAGS = new Set(['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON', 'A', 'IFRAME', 'SUMMARY']);

  function isNativeTouchTarget(target) {
    if (!target) return false;
    const tag = String(target.tagName || '').toUpperCase();
    if (NATIVE_TOUCH_TAGS.has(tag)) return true;
    if (typeof target.getAttribute === 'function') {
      const role = String(target.getAttribute('role') || '').trim().toLowerCase();
      if (role === 'slider' || role === 'listbox' || role === 'option' || role === 'textbox' || role === 'searchbox') {
        return true;
      }
    }
    if (typeof target.closest === 'function') {
      try {
        if (target.closest('input, select, textarea, button, a, iframe, summary, [role="slider"], [role="listbox"]')) return true;
      } catch (_) { /* ignore non-standard closest */ }
    }
    return false;
  }

  function attachTouchControls(surfaceEl, options = {}) {
    if (!surfaceEl || typeof surfaceEl.addEventListener !== 'function') {
      return { getActivePointerCount: () => 0, destroy() {} };
    }
    const isCanvas = String(surfaceEl.tagName || '').toUpperCase() === 'CANVAS';
    const preservePageScroll = options.preservePageScroll !== undefined
      ? Boolean(options.preservePageScroll)
      : !isCanvas;
    const {
      onZoom = () => {},
      onPan = () => {},
      isReducedMotion = () => false,
      onGestureStart = () => {},
      onGestureEnd = () => {},
      win = typeof window !== 'undefined' ? window : null,
      doc = surfaceEl.ownerDocument || (typeof document !== 'undefined' ? document : null),
    } = options;

    if (surfaceEl.style) {
      if (typeof options.touchAction === 'string') {
        surfaceEl.style.touchAction = options.touchAction;
      } else {
        surfaceEl.style.touchAction = preservePageScroll ? 'pan-y pinch-zoom' : 'none';
      }
    }

    const pointers = new Map();
    let lastPinchDist = null;
    let gestureActive = false;
    let destroyed = false;
    const cleanups = [];

    const listen = (name, fn, opts) => {
      surfaceEl.addEventListener(name, fn, opts);
      cleanups.push(() => {
        if (typeof surfaceEl.removeEventListener === 'function') {
          surfaceEl.removeEventListener(name, fn, opts);
        }
      });
    };

    function twoPointerPair() {
      const values = Array.from(pointers.values());
      return values.length >= 2 ? [values[0], values[1]] : null;
    }

    function maybeEndGesture() {
      if (pointers.size === 0 && gestureActive) {
        gestureActive = false;
        lastPinchDist = null;
        try { onGestureEnd(); } catch (_) { /* ignore */ }
      }
    }

    listen('pointerdown', (event) => {
      if (destroyed || !event) return;
      if (isNativeTouchTarget(event.target)) return;
      const pointerType = event.pointerType || 'touch';
      // Only claim touch gestures; desktop mouse orbit belongs to #699's spatial_viewport.js.
      if (pointerType !== 'touch') return;
      const id = event.pointerId;
      pointers.set(id, { id, x: Number(event.clientX) || 0, y: Number(event.clientY) || 0, pointerType });
      if (typeof surfaceEl.setPointerCapture === 'function') {
        try { surfaceEl.setPointerCapture(id); } catch (_) { /* ignore synthetic events */ }
      }
      if (!gestureActive) {
        gestureActive = true;
        try { onGestureStart({ pointerCount: pointers.size }); } catch (_) { /* ignore */ }
      }
      const pair = twoPointerPair();
      if (pair) {
        lastPinchDist = Math.max(1, pointerDistance(pair[0], pair[1]));
      }
    });

    listen('pointermove', (event) => {
      if (destroyed || !event) return;
      const prev = pointers.get(event.pointerId);
      if (!prev) return;
      const next = {
        id: prev.id,
        x: Number(event.clientX) || 0,
        y: Number(event.clientY) || 0,
        pointerType: prev.pointerType,
      };
      const dx = next.x - prev.x;
      const dy = next.y - prev.y;
      pointers.set(prev.id, next);

      const pair = twoPointerPair();
      if (pair) {
        if (typeof event.preventDefault === 'function') event.preventDefault();
        const dist = Math.max(1, pointerDistance(pair[0], pair[1]));
        if (lastPinchDist && lastPinchDist > 0) {
          const rawRatio = dist / lastPinchDist;
          const damped = isReducedMotion() ? 1 + (rawRatio - 1) * 0.45 : rawRatio;
          const factor = clamp(damped, 0.75, 1.35);
          if (Math.abs(factor - 1) > 0.004) {
            try { onZoom(factor); } catch (_) { /* ignore */ }
          }
        }
        lastPinchDist = dist;
        return;
      }

      if (prev.pointerType === 'touch' && (dx !== 0 || dy !== 0)) {
        // When preserving vertical page scrolling, let single-finger vertical swipes scroll naturally.
        if (preservePageScroll && Math.abs(dy) > Math.abs(dx) * 1.15) {
          return;
        }
        const gain = isReducedMotion() ? 0.5 : 1;
        try { onPan(dx * gain, dy * gain); } catch (_) { /* ignore */ }
      }
    });

    const releasePointer = (event) => {
      if (!event) return;
      pointers.delete(event.pointerId);
      const pair = twoPointerPair();
      lastPinchDist = pair ? Math.max(1, pointerDistance(pair[0], pair[1])) : null;
      maybeEndGesture();
    };

    listen('pointerup', releasePointer);
    listen('pointercancel', releasePointer);
    listen('lostpointercapture', releasePointer);

    const clearAllPointers = () => {
      if (destroyed || pointers.size === 0) return;
      pointers.clear();
      lastPinchDist = null;
      maybeEndGesture();
    };
    const onVisibilityChange = () => {
      if (doc && (doc.hidden || doc.visibilityState === 'hidden')) {
        clearAllPointers();
      }
    };

    if (win && typeof win.addEventListener === 'function') {
      win.addEventListener('blur', clearAllPointers);
      cleanups.push(() => {
        if (typeof win.removeEventListener === 'function') win.removeEventListener('blur', clearAllPointers);
      });
    }
    if (doc && typeof doc.addEventListener === 'function') {
      doc.addEventListener('visibilitychange', onVisibilityChange);
      cleanups.push(() => {
        if (typeof doc.removeEventListener === 'function') doc.removeEventListener('visibilitychange', onVisibilityChange);
      });
    }

    return {
      getActivePointerCount() {
        return pointers.size;
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        pointers.clear();
        lastPinchDist = null;
        gestureActive = false;
        while (cleanups.length) {
          const cleanup = cleanups.pop();
          try { cleanup(); } catch (_) { /* ignore */ }
        }
      },
    };
  }

  root.NTSSpatialA11yPrefs = Object.freeze({
    MEDIA_QUERIES,
    DATA_ATTRS,
    FOCUSABLE_SELECTOR,
    createPreferencesController,
    createFocusManager,
    attachTouchControls,
  });
})(typeof window !== 'undefined' ? window : globalThis);
