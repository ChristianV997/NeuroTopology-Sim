/* Screen-reader live announcer and semantic listbox alternative to 3D canvas picking.
 * Standalone module extending Codex draft #699 without modifying its rendering engine.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 * All UI copy uses textContent only; no raw data or anatomical claims.
 */
(function (root) {
  'use strict';

  const GOVERNANCE_BOUNDARY_TEXT =
    'HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY · Synthetic conceptual map, not anatomical or measured data.';

  function makeEl(doc, tag, cls, text) {
    const el = doc.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = String(text);
    return el;
  }

  function createAnnouncer(container, options = {}) {
    const doc = options.doc || (container && container.ownerDocument) || (typeof document !== 'undefined' ? document : null);
    if (!container || !doc) throw new TypeError('Container and document required');
    const minOrbitIntervalMs = Number.isFinite(options.minOrbitIntervalMs)
      ? Math.max(0, options.minOrbitIntervalMs)
      : 350;

    const politeEl = makeEl(doc, 'div', 'nts-sr-only');
    politeEl.setAttribute('role', 'status');
    politeEl.setAttribute('aria-live', 'polite');
    politeEl.setAttribute('aria-atomic', 'true');

    const assertiveEl = makeEl(doc, 'div', 'nts-sr-only');
    assertiveEl.setAttribute('role', 'alert');
    assertiveEl.setAttribute('aria-live', 'assertive');
    assertiveEl.setAttribute('aria-atomic', 'true');

    container.append(politeEl, assertiveEl);

    let lastMessage = '';
    let lastPriority = 'polite';
    let lastOrbitAt = -Infinity;
    let toggleZeroWidth = false;
    let destroyed = false;

    function announce(message, opts = {}) {
      if (destroyed) return false;
      const text = String(message == null ? '' : message).trim();
      if (!text) return false;
      const priority = opts.priority === 'assertive' ? 'assertive' : 'polite';
      const category = opts.category || 'general';
      const now = Number.isFinite(opts.now) ? opts.now : Date.now();

      if (category === 'orbit' && now - lastOrbitAt < minOrbitIntervalMs) {
        return false;
      }
      if (category === 'orbit') {
        lastOrbitAt = now;
      }

      // Alternating a trailing zero-width space ensures screen readers re-announce
      // identical consecutive status strings without mutating visible text.
      let rendered = text;
      if (text === lastMessage && priority === lastPriority) {
        toggleZeroWidth = !toggleZeroWidth;
        rendered = toggleZeroWidth ? text + '\u200B' : text;
      } else {
        toggleZeroWidth = false;
      }

      const target = priority === 'assertive' ? assertiveEl : politeEl;
      target.textContent = rendered;
      lastMessage = text;
      lastPriority = priority;
      return true;
    }

    return {
      announce,
      getLastAnnouncement() {
        return { message: lastMessage, priority: lastPriority };
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        if (typeof politeEl.remove === 'function') politeEl.remove();
        if (typeof assertiveEl.remove === 'function') assertiveEl.remove();
      },
    };
  }

  function mountAccessibleStageList(container, options = {}) {
    const doc = options.doc || (container && container.ownerDocument) || (typeof document !== 'undefined' ? document : null);
    if (!container || !doc) throw new TypeError('Container and document required');
    const stages = Array.isArray(options.stages) ? options.stages.slice() : [];
    const onSelect = typeof options.onSelect === 'function' ? options.onSelect : () => {};
    const onAnnounce = typeof options.onAnnounce === 'function' ? options.onAnnounce : () => {};

    let selectedId = options.selectedId && stages.some((s) => s.id === options.selectedId)
      ? options.selectedId
      : (stages[0] ? stages[0].id : null);
    let mode = options.mode === 'connectome' ? 'connectome' : 'workflow';
    let destroyed = false;
    const summaries = new Map();

    const wrapper = makeEl(doc, 'section', 'nts-a11y-stage-alt');
    wrapper.setAttribute('aria-label', 'Screen-reader accessible spatial stage list');

    const heading = makeEl(doc, 'h3', 'nts-a11y-heading', 'Accessible stage navigation');
    const modeNote = makeEl(doc, 'p', 'nts-a11y-note');
    const listbox = makeEl(doc, 'div', 'nts-a11y-listbox');
    listbox.tabIndex = 0;
    listbox.setAttribute('role', 'listbox');
    listbox.setAttribute('aria-label', 'Accessible spatial stage selector');

    const optionEls = new Map();
    const summaryEls = new Map();

    for (const stage of stages) {
      const opt = makeEl(doc, 'div', 'nts-a11y-option');
      const optId = 'nts-a11y-stage-opt-' + stage.id;
      opt.id = optId;
      opt.setAttribute('role', 'option');
      opt.setAttribute('data-stage-id', stage.id);

      const title = makeEl(doc, 'span', 'nts-a11y-option-title', (stage.index ? stage.index + ' · ' : '') + stage.label);
      const desc = makeEl(doc, 'span', 'nts-a11y-option-desc', stage.description || '');
      const sum = makeEl(doc, 'span', 'nts-a11y-option-summary', summaries.get(stage.id) || 'No inventory loaded yet.');

      opt.append(title, desc, sum);
      opt.addEventListener('click', () => {
        if (destroyed) return;
        applySelection(stage.id, { emit: true, announce: true });
      });

      optionEls.set(stage.id, opt);
      summaryEls.set(stage.id, sum);
      listbox.append(opt);
    }

    const boundary = makeEl(doc, 'p', 'nts-a11y-boundary', GOVERNANCE_BOUNDARY_TEXT);
    wrapper.append(heading, modeNote, listbox, boundary);
    container.append(wrapper);

    function syncModeText() {
      modeNote.textContent = mode === 'connectome'
        ? 'Current viewport mode: synthetic decorative mesh (not anatomical data). Selecting a stage switches back to workflow space.'
        : 'Current viewport mode: conceptual workflow space. Use Arrow keys, Home, End, Enter, or Space to select a stage.';
    }

    function syncSelectionUI() {
      for (const stage of stages) {
        const opt = optionEls.get(stage.id);
        if (!opt) continue;
        const isSelected = stage.id === selectedId;
        opt.setAttribute('aria-selected', isSelected ? 'true' : 'false');
        if (isSelected) {
          listbox.setAttribute('aria-activedescendant', opt.id);
        }
      }
    }

    function applySelection(nextId, { emit = false, announce = false } = {}) {
      if (destroyed || !stages.some((s) => s.id === nextId)) return false;
      const changed = selectedId !== nextId;
      selectedId = nextId;
      syncSelectionUI();
      const stage = stages.find((s) => s.id === nextId);
      if (emit && (changed || mode !== 'workflow')) {
        try { onSelect(nextId, { source: 'accessible_listbox' }); } catch (_) { /* ignore */ }
      }
      if (announce && stage) {
        const summary = summaries.get(nextId);
        onAnnounce(
          'Stage ' + (stage.index ? stage.index + ' ' : '') + stage.label + ' selected.' +
          (summary ? ' ' + summary : ''),
          { priority: 'polite', category: 'selection' }
        );
      }
      return true;
    }

    function handleKeydown(event) {
      if (destroyed || !event || !stages.length) return;
      const curIndex = Math.max(0, stages.findIndex((s) => s.id === selectedId));
      let handled = true;
      if (event.key === 'ArrowDown' || event.key === 'ArrowRight') {
        const next = stages[(curIndex + 1) % stages.length];
        applySelection(next.id, { emit: true, announce: true });
      } else if (event.key === 'ArrowUp' || event.key === 'ArrowLeft') {
        const next = stages[(curIndex - 1 + stages.length) % stages.length];
        applySelection(next.id, { emit: true, announce: true });
      } else if (event.key === 'Home') {
        applySelection(stages[0].id, { emit: true, announce: true });
      } else if (event.key === 'End') {
        applySelection(stages[stages.length - 1].id, { emit: true, announce: true });
      } else if (event.key === 'Enter' || event.key === ' ') {
        applySelection(stages[curIndex].id, { emit: true, announce: true });
      } else {
        handled = false;
      }
      if (handled && typeof event.preventDefault === 'function') {
        event.preventDefault();
      }
    }

    listbox.addEventListener('keydown', handleKeydown);
    syncModeText();
    syncSelectionUI();

    return {
      select(id) {
        return applySelection(id, { emit: false, announce: false });
      },
      setMode(nextMode) {
        if (destroyed || !['workflow', 'connectome'].includes(nextMode)) return false;
        mode = nextMode;
        syncModeText();
        return true;
      },
      setStageSummary(stageId, summaryText) {
        if (destroyed || !summaryEls.has(stageId)) return false;
        const text = String(summaryText == null ? '' : summaryText);
        summaries.set(stageId, text);
        summaryEls.get(stageId).textContent = text;
        return true;
      },
      focus() {
        if (destroyed || typeof listbox.focus !== 'function') return false;
        listbox.focus();
        return true;
      },
      getSelectedId() {
        return selectedId;
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        if (typeof listbox.removeEventListener === 'function') {
          listbox.removeEventListener('keydown', handleKeydown);
        }
        if (typeof wrapper.remove === 'function') wrapper.remove();
      },
    };
  }

  root.NTSSpatialSRBridge = Object.freeze({
    GOVERNANCE_BOUNDARY_TEXT,
    createAnnouncer,
    mountAccessibleStageList,
  });
})(typeof window !== 'undefined' ? window : globalThis);
