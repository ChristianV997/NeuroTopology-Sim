/* Unified accessibility and interaction adapter for Codex draft #699 spatial command deck.
 * Composes standalone modules without modifying spatial_command.js, spatial_viewport.js,
 * spatial_xr.js, or command_center.js.
 * Governance: HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY.
 * Synthetic conceptual geometry only; physical_headset_validated is always false.
 */
(function (root) {
  'use strict';

  const DEFAULT_STAGES = Object.freeze([
    Object.freeze({ id: 'prepare', label: 'Prepare', index: '01', description: 'Inspect input lineage, acquisition and authorization.' }),
    Object.freeze({ id: 'compare', label: 'Compare', index: '02', description: 'Review matched comparisons and independent splits.' }),
    Object.freeze({ id: 'review', label: 'Review', index: '03', description: 'Inspect paired reports, evidence and unresolved gates.' }),
  ]);

  const GOVERNANCE_POSTURE = Object.freeze({
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
    visualization_scope: 'synthetic_conceptual_only',
    physical_headset_validated: false,
  });

  function getGovernancePosture() {
    return Object.assign({}, GOVERNANCE_POSTURE);
  }

  function makeEl(doc, tag, cls, text) {
    const el = doc.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = String(text);
    return el;
  }

  function attach(deckRoot, options = {}) {
    if (!deckRoot) throw new TypeError('deckRoot is required');
    const doc = options.doc || deckRoot.ownerDocument || (typeof document !== 'undefined' ? document : null);
    const win = options.win || (doc && doc.defaultView) || (typeof window !== 'undefined' ? window : null);
    const nav = options.navigatorObj || (typeof navigator !== 'undefined' ? navigator : null);
    if (!doc) throw new TypeError('document context is required');

    const prefsMod = options.prefsModule || root.NTSSpatialA11yPrefs;
    const srMod = options.srModule || root.NTSSpatialSRBridge;
    const kbMod = options.keyboardModule || root.NTSSpatialKeyboardNav;
    const xrMod = options.xrModule || root.NTSSpatialXRResilience;

    if (!prefsMod || !srMod || !kbMod || !xrMod) {
      throw new Error('Standalone spatial a11y modules must be loaded before NTSSpatialInteractionAdapter');
    }

    const stages = Array.isArray(options.stages) && options.stages.length ? options.stages : DEFAULT_STAGES;
    const viewport = options.viewport || null;
    const onSelectStage = typeof options.onSelectStage === 'function' ? options.onSelectStage : () => {};
    const onSetMode = typeof options.onSetMode === 'function' ? options.onSetMode : () => true;
    const getMode = typeof options.getMode === 'function' ? options.getMode : () => currentMode;
    const getSelectedStage = typeof options.getSelectedStage === 'function' ? options.getSelectedStage : () => currentStage;
    const onLockControls = typeof options.onLockControls === 'function' ? options.onLockControls : () => {};

    let currentMode = options.initialMode === 'connectome' ? 'connectome' : 'workflow';
    let currentStage = options.initialStage || (stages[0] ? stages[0].id : null);
    let destroyed = false;

    const layerRoot = makeEl(doc, 'section', 'nts-a11y-layer');
    layerRoot.setAttribute('aria-label', 'Spatial accessibility and interaction controls');

    // Non-intrusive toolbar anchored inside layerRoot.
    const toolbar = makeEl(doc, 'div', 'nts-a11y-toolbar');
    toolbar.setAttribute('role', 'region');
    toolbar.setAttribute('aria-label', 'Accessibility preferences and shortcuts');

    const stageAltHost = makeEl(doc, 'div', 'nts-a11y-stage-host');
    stageAltHost.id = 'nts-a11y-stage-alt-host';

    const skipLink = makeEl(doc, 'a', 'nts-sr-only nts-skip-link', 'Skip 3D viewport to accessible stage list');
    skipLink.href = '#nts-a11y-stage-alt-host';

    const btnShortcuts = makeEl(doc, 'button', 'nts-a11y-btn', 'Shortcuts (?)');
    btnShortcuts.type = 'button';

    const btnReduced = makeEl(doc, 'button', 'nts-a11y-btn', 'Reduced motion');
    btnReduced.type = 'button';

    const btnContrast = makeEl(doc, 'button', 'nts-a11y-btn', 'High contrast');
    btnContrast.type = 'button';

    const btnTouch = makeEl(doc, 'button', 'nts-a11y-btn', 'Touch targets');
    btnTouch.type = 'button';

    const xrStatusId = 'nts-a11y-xr-status';
    const xrStatus = makeEl(doc, 'p', 'nts-a11y-xr-status', 'Checking WebXR capability…');
    xrStatus.id = xrStatusId;
    xrStatus.setAttribute('role', 'status');
    xrStatus.setAttribute('aria-live', 'polite');

    const xrActionBtn = options.xrButton || makeEl(doc, 'button', 'nts-a11y-btn nts-a11y-xr-btn', 'Enter VR');
    xrActionBtn.type = 'button';
    xrActionBtn.setAttribute('aria-describedby', xrStatusId);
    const ownsXrButton = !options.xrButton;

    toolbar.append(skipLink, btnShortcuts, btnReduced, btnContrast, btnTouch);
    if (ownsXrButton) toolbar.append(xrActionBtn);

    const dialogHost = makeEl(doc, 'div', 'nts-a11y-dialog-host');
    const liveHost = makeEl(doc, 'div', 'nts-a11y-live-host');

    const governanceBadge = makeEl(
      doc,
      'p',
      'nts-a11y-boundary',
      GOVERNANCE_POSTURE.standing +
        ' · scientific_pass=false · asankhata_firewall_intact=true · ' +
        GOVERNANCE_POSTURE.numerical_mode +
        ' · Synthetic conceptual controls; no physical headset validation claimed.'
    );

    layerRoot.append(toolbar, xrStatus, stageAltHost, governanceBadge, dialogHost, liveHost);

    // Mount non-destructively inside deckRoot without replacing #699 nodes.
    if (typeof deckRoot.append === 'function') {
      deckRoot.append(layerRoot);
    }

    const focusManager = prefsMod.createFocusManager({ doc });
    const announcer = srMod.createAnnouncer(liveHost, { doc });

    const prefs = prefsMod.createPreferencesController(deckRoot, {
      win,
      initial: options.initialPrefs,
      onChange: (snap) => {
        syncPrefButtons(snap);
        if (layerRoot && typeof layerRoot.setAttribute === 'function') {
          layerRoot.setAttribute('data-a11y-reduced-motion', snap.reducedMotion ? 'true' : 'false');
          layerRoot.setAttribute('data-a11y-high-contrast', snap.highContrast ? 'true' : 'false');
          layerRoot.setAttribute('data-a11y-forced-colors', snap.forcedColors ? 'true' : 'false');
          layerRoot.setAttribute('data-a11y-touch-mode', snap.touchMode ? 'true' : 'false');
        }
      },
    });

    function syncPrefButtons(snap) {
      btnReduced.setAttribute('aria-pressed', snap.reducedMotion ? 'true' : 'false');
      btnContrast.setAttribute('aria-pressed', snap.highContrast ? 'true' : 'false');
      btnTouch.setAttribute('aria-pressed', snap.touchMode ? 'true' : 'false');
    }
    syncPrefButtons(prefs.getState());
    {
      const snap = prefs.getState();
      layerRoot.setAttribute('data-a11y-reduced-motion', snap.reducedMotion ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-high-contrast', snap.highContrast ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-forced-colors', snap.forcedColors ? 'true' : 'false');
      layerRoot.setAttribute('data-a11y-touch-mode', snap.touchMode ? 'true' : 'false');
    }

    function handleSelect(id, meta) {
      if (destroyed) return;
      currentStage = id;
      stageList.select(id);
      onSelectStage(id, meta);
    }

    function handleSetMode(nextMode) {
      if (destroyed) return false;
      const result = onSetMode(nextMode);
      if (result === false) return false;
      currentMode = nextMode;
      stageList.setMode(nextMode);
      return true;
    }

    const stageList = srMod.mountAccessibleStageList(stageAltHost, {
      doc,
      stages,
      selectedId: currentStage,
      mode: currentMode,
      onSelect: handleSelect,
      onAnnounce: (msg, opts) => announcer.announce(msg, opts),
    });

    const shortcutDialog = kbMod.createShortcutDialog(dialogHost, {
      doc,
      shortcuts: kbMod.SHORTCUTS,
      focusManager,
      onAnnounce: (msg, opts) => announcer.announce(msg, opts),
    });

    const xr = xrMod.createXRController({
      xr: options.xr || (win && win.NTSSpatialXR) || null,
      win,
      navigatorObj: nav,
      getMode,
      onLockControls,
      onRestoreFocus: () => focusManager.restoreFocus(xrActionBtn),
      onAnnounce: (msg, opts) => announcer.announce(msg, opts),
      onStateChange: (xrState) => {
        xrStatus.textContent = xrState.message;
        xrStatus.setAttribute('data-xr-status', xrState.status);
        if (ownsXrButton) {
          xrActionBtn.disabled = (
            xrState.status === 'desktop_only' ||
            xrState.status === 'checking' ||
            xrState.status === 'rechecking' ||
            xrState.status === 'requesting' ||
            xrState.status === 'ending'
          );
          xrActionBtn.textContent = xrState.status === 'active'
            ? 'Exit VR'
            : (xrState.status === 'checking' || xrState.status === 'rechecking' ? 'Checking VR…' : 'Enter VR');
        }
      },
    });

    const surfaceEl = options.canvasEl || (typeof deckRoot.querySelector === 'function' ? deckRoot.querySelector('canvas') : null);
    const contextResilience = xrMod.attachContextResilience(surfaceEl, {
      onAnnounce: (msg, opts) => announcer.announce(msg, opts),
      onContextLost: (info) => {
        if (typeof options.onContextLost === 'function') options.onContextLost(info);
      },
      onContextRestored: (info) => {
        if (typeof options.onContextRestored === 'function') options.onContextRestored(info);
      },
    });

    const touch = prefsMod.attachTouchControls(surfaceEl, {
      isReducedMotion: () => prefs.getState().reducedMotion,
      onZoom: (factor) => {
        if (viewport && typeof viewport.zoomBy === 'function') viewport.zoomBy(factor);
      },
      onPan: (dx, dy) => {
        if (viewport && typeof viewport.orbitBy === 'function') {
          viewport.orbitBy(dx * 0.006, dy * 0.006);
        }
      },
    });

    const keyboard = kbMod.attachKeyboardNav(deckRoot, {
      viewport,
      stages,
      getMode,
      setMode: handleSetMode,
      getSelectedStage,
      selectStage: handleSelect,
      isReducedMotion: () => prefs.getState().reducedMotion,
      onAnnounce: (msg, opts) => announcer.announce(msg, opts),
      onToggleHelp: () => shortcutDialog.toggle(btnShortcuts),
      onFocusStageList: () => {
        stageList.focus();
        announcer.announce('Focused accessible stage list.', { priority: 'polite', category: 'navigation' });
      },
      onRequestXR: () => {
        const st = xr.getState();
        if (st.status === 'ready') {
          focusManager.saveFocus(xrActionBtn);
          xr.enter({ userGesture: true });
        } else if (st.status === 'active') {
          xr.exit();
        } else {
          if (typeof xrActionBtn.focus === 'function') xrActionBtn.focus();
          announcer.announce(st.message, { priority: 'polite', category: 'xr' });
        }
      },
    });

    const onShortcutsClick = () => shortcutDialog.toggle(btnShortcuts);
    const onReducedClick = () => {
      const next = !prefs.getState().reducedMotion;
      prefs.setOverride('reducedMotion', next);
      announcer.announce('Reduced motion ' + (next ? 'enabled.' : 'disabled.'), { priority: 'polite', category: 'pref' });
    };
    const onContrastClick = () => {
      const next = !prefs.getState().highContrast;
      prefs.setOverride('highContrast', next);
      announcer.announce('High contrast ' + (next ? 'enabled.' : 'disabled.'), { priority: 'polite', category: 'pref' });
    };
    const onTouchClick = () => {
      const next = !prefs.getState().touchMode;
      prefs.setOverride('touchMode', next);
      announcer.announce('Large touch targets ' + (next ? 'enabled.' : 'disabled.'), { priority: 'polite', category: 'pref' });
    };
    const onSkipClick = (event) => {
      if (event && typeof event.preventDefault === 'function') event.preventDefault();
      stageList.focus();
    };
    const onXrClick = () => {
      const st = xr.getState();
      if (st.status === 'active') {
        xr.exit();
      } else {
        focusManager.saveFocus(xrActionBtn);
        xr.enter({ userGesture: true });
      }
    };

    btnShortcuts.addEventListener('click', onShortcutsClick);
    btnReduced.addEventListener('click', onReducedClick);
    btnContrast.addEventListener('click', onContrastClick);
    btnTouch.addEventListener('click', onTouchClick);
    skipLink.addEventListener('click', onSkipClick);
    if (ownsXrButton) xrActionBtn.addEventListener('click', onXrClick);

    if (options.autoProbeXR !== false) {
      xr.probeSupport().catch(() => {});
    }

    return {
      prefs,
      focusManager,
      announcer,
      stageList,
      keyboard,
      shortcutDialog,
      xr,
      contextResilience,
      touch,
      getGovernancePosture,
      syncFromDeck(snapshot = {}) {
        if (destroyed) return;
        if (snapshot.stageId) {
          currentStage = snapshot.stageId;
          stageList.select(snapshot.stageId);
        }
        if (snapshot.mode) {
          currentMode = snapshot.mode;
          stageList.setMode(snapshot.mode);
        }
        if (snapshot.stageSummaries && typeof snapshot.stageSummaries === 'object') {
          for (const [id, text] of Object.entries(snapshot.stageSummaries)) {
            stageList.setStageSummary(id, text);
          }
        }
      },
      destroy() {
        if (destroyed) return;
        destroyed = true;
        btnShortcuts.removeEventListener('click', onShortcutsClick);
        btnReduced.removeEventListener('click', onReducedClick);
        btnContrast.removeEventListener('click', onContrastClick);
        btnTouch.removeEventListener('click', onTouchClick);
        skipLink.removeEventListener('click', onSkipClick);
        if (ownsXrButton) xrActionBtn.removeEventListener('click', onXrClick);
        keyboard.destroy();
        shortcutDialog.destroy();
        touch.destroy();
        contextResilience.destroy();
        xr.destroy();
        stageList.destroy();
        announcer.destroy();
        prefs.destroy();
        if (typeof layerRoot.remove === 'function') layerRoot.remove();
      },
    };
  }

  root.NTSSpatialInteractionAdapter = Object.freeze({
    DEFAULT_STAGES,
    GOVERNANCE_POSTURE,
    getGovernancePosture,
    attach,
  });
})(typeof window !== 'undefined' ? window : globalThis);
