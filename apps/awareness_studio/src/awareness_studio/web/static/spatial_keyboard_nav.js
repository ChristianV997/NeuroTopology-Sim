/* Keyboard-first spatial navigation and discoverable shortcut dialog.
 * Standalone module extending Codex draft #699 without modifying its rendering engine.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 */
(function (root) {
  'use strict';

  const SHORTCUTS = Object.freeze([
    Object.freeze({ keys: '1 – 9', group: 'Stages', description: 'Jump directly to workflow stage by number' }),
    Object.freeze({ keys: '[ / ]', group: 'Stages', description: 'Select previous or next workflow stage' }),
    Object.freeze({ keys: 'L', group: 'Accessibility', description: 'Focus screen-reader accessible stage list' }),
    Object.freeze({ keys: 'M', group: 'Viewport', description: 'Toggle conceptual workflow and synthetic mesh mode' }),
    Object.freeze({ keys: 'Arrow keys', group: 'Viewport', description: 'Orbit viewport (hold Shift for fine step)' }),
    Object.freeze({ keys: '+ / -', group: 'Viewport', description: 'Zoom in or out (reduced step in reduced motion)' }),
    Object.freeze({ keys: '0 / Home', group: 'Viewport', description: 'Reset camera view' }),
    Object.freeze({ keys: 'V', group: 'Immersive', description: 'Request or focus WebXR session affordance' }),
    Object.freeze({ keys: '?', group: 'Help', description: 'Open or close keyboard shortcuts dialog' }),
    Object.freeze({ keys: 'Escape', group: 'Help', description: 'Close open dialog and restore focus' }),
  ]);

  function isEditableTarget(target) {
    if (!target) return false;
    const tag = String(target.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
    return Boolean(target.isContentEditable);
  }

  function isCanvasElement(target) {
    if (!target) return false;
    return String(target.tagName || '').toUpperCase() === 'CANVAS';
  }

  function attachKeyboardNav(scopeEl, options = {}) {
    const {
      viewport = null,
      stages = [],
      getMode = () => 'workflow',
      setMode = () => {},
      getSelectedStage = () => (stages[0] ? stages[0].id : null),
      selectStage = () => {},
      isReducedMotion = () => false,
      onAnnounce = () => {},
      onToggleHelp = () => {},
      onRequestXR = () => {},
      onFocusStageList = () => {},
      ignoreCanvasOrbit = true,
    } = options;

    let destroyed = false;

    function handleKeydown(event) {
      if (destroyed || !event) return false;
      // Preserve OS/browser shortcuts and Command Centre Ctrl/Cmd+K palette.
      if (event.ctrlKey || event.metaKey || event.altKey) return false;
      if (isEditableTarget(event.target)) return false;

      const key = event.key;
      const reduced = Boolean(isReducedMotion());
      const prevent = () => {
        if (typeof event.preventDefault === 'function') event.preventDefault();
      };

      // Direct numeric stage selection (1..9).
      if (/^[1-9]$/.test(key)) {
        const idx = parseInt(key, 10) - 1;
        const stage = stages[idx];
        if (!stage) return false;
        prevent();
        selectStage(stage.id, { source: 'keyboard_shortcut' });
        onAnnounce('Jumped to stage ' + (stage.index || key) + ' ' + stage.label + '.', { priority: 'polite', category: 'selection' });
        return true;
      }

      if (key === '[' || key === ']') {
        if (!stages.length) return false;
        prevent();
        const cur = Math.max(0, stages.findIndex((s) => s.id === getSelectedStage()));
        const delta = key === ']' ? 1 : -1;
        const next = stages[(cur + delta + stages.length) % stages.length];
        selectStage(next.id, { source: 'keyboard_shortcut' });
        onAnnounce('Stage ' + (next.index ? next.index + ' ' : '') + next.label + '.', { priority: 'polite', category: 'selection' });
        return true;
      }

      if (key === 'm' || key === 'M') {
        prevent();
        const nextMode = getMode() === 'workflow' ? 'connectome' : 'workflow';
        const changed = setMode(nextMode);
        if (changed !== false) {
          onAnnounce(
            nextMode === 'connectome'
              ? 'Switched to synthetic decorative mesh mode (not anatomical data).'
              : 'Switched to conceptual workflow space mode.',
            { priority: 'polite', category: 'mode' }
          );
        }
        return true;
      }

      if (key === '0' || key === 'Home') {
        if (!viewport || typeof viewport.reset !== 'function') return false;
        // Let native canvas Home handler run if focused directly on canvas to avoid double reset.
        if (ignoreCanvasOrbit && key === 'Home' && isCanvasElement(event.target)) return false;
        prevent();
        viewport.reset();
        onAnnounce('Camera view reset.', { priority: 'polite', category: 'viewport' });
        return true;
      }

      if (key === '+' || key === '=' || key === '-' || key === '_') {
        if (!viewport || typeof viewport.zoomBy !== 'function') return false;
        if (ignoreCanvasOrbit && isCanvasElement(event.target)) return false;
        prevent();
        const step = reduced ? 1.08 : 1.2;
        const isZoomIn = key === '+' || key === '=';
        viewport.zoomBy(isZoomIn ? step : 1 / step);
        onAnnounce(isZoomIn ? 'Zoomed in.' : 'Zoomed out.', { priority: 'polite', category: 'orbit' });
        return true;
      }

      if (key === 'ArrowLeft' || key === 'ArrowRight' || key === 'ArrowUp' || key === 'ArrowDown') {
        // Respect #699 canvas native arrow orbit and accessible listbox arrow keys.
        const role = event.target && typeof event.target.getAttribute === 'function'
          ? event.target.getAttribute('role')
          : null;
        if (role === 'listbox' || role === 'option') return false;
        if (ignoreCanvasOrbit && isCanvasElement(event.target)) return false;
        if (!viewport || typeof viewport.orbitBy !== 'function') return false;
        prevent();
        const step = (event.shiftKey || reduced) ? 0.06 : 0.15;
        const dyaw = key === 'ArrowLeft' ? -step : key === 'ArrowRight' ? step : 0;
        const dpitch = key === 'ArrowUp' ? -step : key === 'ArrowDown' ? step : 0;
        viewport.orbitBy(dyaw, dpitch);
        onAnnounce('Orbit updated.', { priority: 'polite', category: 'orbit' });
        return true;
      }

      if (key === '?') {
        prevent();
        onToggleHelp();
        return true;
      }

      if (key === 'l' || key === 'L') {
        prevent();
        onFocusStageList();
        return true;
      }

      if (key === 'v' || key === 'V') {
        prevent();
        onRequestXR();
        return true;
      }

      return false;
    }

    if (scopeEl && typeof scopeEl.addEventListener === 'function') {
      scopeEl.addEventListener('keydown', handleKeydown);
    }

    return {
      getShortcuts() {
        return SHORTCUTS;
      },
      handleKeydown,
      destroy() {
        if (destroyed) return;
        destroyed = true;
        if (scopeEl && typeof scopeEl.removeEventListener === 'function') {
          scopeEl.removeEventListener('keydown', handleKeydown);
        }
      },
    };
  }

  function createShortcutDialog(container, options = {}) {
    const doc = options.doc || (container && container.ownerDocument) || (typeof document !== 'undefined' ? document : null);
    if (!container || !doc) throw new TypeError('Container and document required');
    const shortcuts = Array.isArray(options.shortcuts) ? options.shortcuts : SHORTCUTS;
    const focusManager = options.focusManager || null;
    const onAnnounce = typeof options.onAnnounce === 'function' ? options.onAnnounce : () => {};

    const backdrop = doc.createElement('div');
    backdrop.className = 'nts-a11y-dialog-backdrop';
    backdrop.hidden = true;

    const dialog = doc.createElement('div');
    dialog.className = 'nts-a11y-dialog';
    dialog.setAttribute('role', 'dialog');
    dialog.setAttribute('aria-modal', 'true');
    const titleId = 'nts-spatial-shortcuts-title';
    dialog.setAttribute('aria-labelledby', titleId);

    const header = doc.createElement('div');
    header.className = 'nts-a11y-dialog-head';
    const title = doc.createElement('h3');
    title.id = titleId;
    title.textContent = 'Spatial keyboard shortcuts';

    const closeBtn = doc.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'nts-a11y-btn';
    closeBtn.textContent = 'Close';
    closeBtn.setAttribute('aria-label', 'Close keyboard shortcuts dialog');

    header.append(title, closeBtn);

    const intro = doc.createElement('p');
    intro.className = 'nts-a11y-note';
    intro.textContent = 'Shortcuts are disabled while typing in inputs. Governance: HOLD / CONDITIONAL · scientific_pass=false · Synthetic conceptual controls only.';

    const list = doc.createElement('dl');
    list.className = 'nts-a11y-shortcut-list';
    for (const item of shortcuts) {
      const row = doc.createElement('div');
      row.className = 'nts-a11y-shortcut-row';
      const dt = doc.createElement('dt');
      const kbd = doc.createElement('kbd');
      kbd.textContent = item.keys;
      dt.append(kbd);
      const dd = doc.createElement('dd');
      dd.textContent = item.group + ': ' + item.description;
      row.append(dt, dd);
      list.append(row);
    }

    dialog.append(header, intro, list);
    backdrop.append(dialog);
    container.append(backdrop);

    let opened = false;
    let releaseTrap = null;
    let destroyed = false;

    function open(fallbackEl = null) {
      if (destroyed || opened) return false;
      opened = true;
      if (focusManager && typeof focusManager.saveFocus === 'function') {
        focusManager.saveFocus(fallbackEl);
      }
      backdrop.hidden = false;
      if (focusManager && typeof focusManager.trapFocus === 'function') {
        releaseTrap = focusManager.trapFocus(dialog, { onEscape: () => close() });
      }
      if (typeof closeBtn.focus === 'function') closeBtn.focus();
      onAnnounce('Keyboard shortcuts dialog opened. Press Escape to close.', { priority: 'polite', category: 'dialog' });
      return true;
    }

    function close() {
      if (destroyed || !opened) return false;
      opened = false;
      backdrop.hidden = true;
      if (typeof releaseTrap === 'function') {
        releaseTrap();
        releaseTrap = null;
      }
      if (focusManager && typeof focusManager.restoreFocus === 'function') {
        focusManager.restoreFocus();
      }
      onAnnounce('Keyboard shortcuts dialog closed.', { priority: 'polite', category: 'dialog' });
      return true;
    }

    function toggle(fallbackEl = null) {
      return opened ? close() : open(fallbackEl);
    }

    const onCloseClick = () => close();
    closeBtn.addEventListener('click', onCloseClick);

    return {
      open,
      close,
      toggle,
      isOpen() {
        return opened;
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        if (typeof releaseTrap === 'function') {
          releaseTrap();
          releaseTrap = null;
        }
        if (typeof closeBtn.removeEventListener === 'function') {
          closeBtn.removeEventListener('click', onCloseClick);
        }
        if (typeof backdrop.remove === 'function') backdrop.remove();
      },
    };
  }

  root.NTSSpatialKeyboardNav = Object.freeze({
    SHORTCUTS,
    isEditableTarget,
    attachKeyboardNav,
    createShortcutDialog,
  });
})(typeof window !== 'undefined' ? window : globalThis);
