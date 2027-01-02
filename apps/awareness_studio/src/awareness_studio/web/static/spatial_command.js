/* Spatial command deck. The scene is a conceptual map, never a brain measurement. */
'use strict';

window.NTSSpatialCommand = (() => {
  const stages = [
    { id: 'prepare', label: 'Prepare', index: '01', description: 'Inspect input lineage, acquisition and authorization.' },
    { id: 'compare', label: 'Compare', index: '02', description: 'Review matched comparisons and independent splits.' },
    { id: 'review', label: 'Review', index: '03', description: 'Inspect paired reports, evidence and unresolved gates.' },
  ];
  function mount(root, { fetchJson, navigate, apiUrl = path => path }) {
    let active = true, selected = 'prepare', generation = 0, controller, viewport, catalog = null;
    let mode = 'workflow', xrSession = null, xrPending = false, xrEnded = false;
    const el = (tag, cls, value) => {
      const node = document.createElement(tag);
      if (cls) node.className = cls;
      if (value != null) node.textContent = String(value);
      return node;
    };
    const button = (label, action, cls = '') => {
      const b = el('button', cls, label);
      b.type = 'button';
      b.addEventListener('click', action);
      return b;
    };
    const shell = el('section', 'spatial-command');
    shell.setAttribute('aria-label', 'Spatial research command deck');
    const head = el('header', 'spatial-head');
    const title = el('div');
    title.append(el('p', 'spatial-kicker', 'NTS / SPATIAL OPERATIONS'),
      el('h2', '', 'Research command deck'),
      el('p', 'spatial-muted', 'A navigable map of the research workflow, not a measurement of a brain.'));
    const refresh = button('Refresh inventory', () => load(), 'spatial-action');
    const atlasLink = el('a', 'spatial-action', 'Open unified 3D atlas');
    atlasLink.href = apiUrl('/static/unified_spatial.html');
    const actions = el('div', 'spatial-controls');
    actions.append(atlasLink, refresh);
    head.append(title, actions);
    const layout = el('div', 'spatial-layout');
    const viewportPanel = el('div', 'spatial-viewport');
    const canvas = el('div', 'spatial-canvas');
    const overlay = el('div', 'spatial-overlay');
    overlay.append(el('span', '', 'WORKFLOW SPACE'), el('span', '', 'CONCEPTUAL · 3D'));
    const instrument = el('div', 'spatial-instrument');
    instrument.setAttribute('aria-live', 'polite');
    const legend = el('span', 'spatial-legend');
    const hint = el('span', 'spatial-hint', 'Drag to orbit · Focus to zoom · Home to reset');
    instrument.append(legend, hint);
    const controls = el('div', 'spatial-controls');
    const workflowMode = button('Workflow', () => setMode('workflow'));
    const connectomeMode = button('Synthetic connectome', () => setMode('connectome'));
    workflowMode.setAttribute('aria-pressed', 'true');
    connectomeMode.setAttribute('aria-pressed', 'false');
    controls.append(workflowMode, connectomeMode);
    controls.append(button('Reset view', () => viewport?.reset?.()),
      button('Zoom in', () => viewport?.zoomBy?.(1.2)),
      button('Zoom out', () => viewport?.zoomBy?.(1 / 1.2)));
    let touchOrbit = false;
    const touch = button('Touch orbit', () => {
      touchOrbit = !touchOrbit;
      viewport?.setTouchOrbit?.(touchOrbit);
      touch.setAttribute('aria-pressed', String(touchOrbit));
    });
    touch.setAttribute('aria-pressed', 'false');
    controls.append(touch);
    const xr = button('Enter VR', () => enterVR());
    xr.disabled = true;
    xr.title = 'Requires a supported WebXR headset and secure context';
    controls.append(xr);
    viewportPanel.append(canvas, overlay, instrument, controls);
    const side = el('aside', 'spatial-side');
    const panel = el('section', 'spatial-panel');
    panel.setAttribute('aria-label', 'Selected workflow stage');
    side.append(panel);
    layout.append(viewportPanel, side);
    const bottom = el('section', 'spatial-bottom');
    bottom.append(el('h3', '', 'Stage navigation'));
    const nav = el('div', 'spatial-node-list');
    const stageButtons = new Map();
    for (const s of stages) {
      const b = button(s.index + ' · ' + s.label, () => select(s.id), 'spatial-node');
      stageButtons.set(s.id, b);
      nav.append(b);
    }
    bottom.append(nav);
    const readout = el('div', 'spatial-readout');
    readout.setAttribute('role', 'status');
    bottom.append(readout);
    const inventory = el('section', 'spatial-panel spatial-inventory');
    inventory.setAttribute('aria-label', 'Inventory by workflow stage');
    bottom.append(inventory);
    const status = el('div', 'spatial-status', 'HOLD / CONDITIONAL · scientific_pass=false · DIAGNOSTIC_FLOAT_ONLY');
    shell.append(head, status, layout, bottom);
    root.replaceChildren(shell);

    function setMode(next) {
      if (!active || xrPending || xrSession || !['workflow', 'connectome'].includes(next)) return;
      if (viewport?.setMode && viewport.setMode(next) === false) return;
      if (!viewport?.setMode && next !== 'workflow') return;
      mode = next;
      workflowMode.setAttribute('aria-pressed', String(mode === 'workflow'));
      connectomeMode.setAttribute('aria-pressed', String(mode === 'connectome'));
      overlay.firstChild.textContent = mode === 'workflow' ? 'WORKFLOW SPACE' : 'PROCEDURAL MESH';
      overlay.lastChild.textContent = mode === 'workflow' ? 'CONCEPTUAL · 3D' : 'SYNTHETIC · NOT ANATOMY';
      legend.textContent = mode === 'workflow' ? 'CYAN · stages   AMBER · selected' : 'CYAN · mesh   AMBER · decorative links';
      hint.textContent = mode === 'workflow' ? 'Drag to orbit · Enter to select · Home to reset' : 'Drag to orbit · Focus to zoom · Home to reset';
    }
    async function enterVR() {
      if (!window.NTSSpatialXR || xrSession || xrPending || !active) return;
      xrPending = true; xrEnded = false;
      workflowMode.disabled = true; connectomeMode.disabled = true;
      for (const b of stageButtons.values()) b.disabled = true;
      xr.disabled = true;
      try {
        const session = await window.NTSSpatialXR.start({
          mode,
          onEnd: () => { xrEnded = true; xrSession = null; if (active) unlockXR(); },
          onError: () => { if (active) readout.textContent = 'Immersive rendering failed. Desktop controls remain available.'; },
        });
        if (!active || xrEnded) {
          if (!xrEnded) await session.end().catch(() => {});
        } else xrSession = session;
      } catch (_) {
        if (active) {
          readout.textContent = 'VR session unavailable or declined. Desktop controls remain available.';
        }
      } finally {
        xrPending = false;
        if (active && !xrSession) unlockXR();
      }
    }
    function unlockXR() {
      workflowMode.disabled = false;
      connectomeMode.disabled = !viewport?.setMode || viewport.available === false || !window.NTSSpatialConnectome;
      for (const b of stageButtons.values()) b.disabled = false;
      xr.disabled = true;
      window.NTSSpatialXR?.supported().then(ok => {
        if (active && !xrPending && !xrSession && ok) xr.disabled = false;
      }).catch(() => {});
    }
    window.NTSSpatialXR?.supported().then(ok => {
      if (active && ok) { xr.disabled = false; xr.title = 'Open immersive spatial view'; }
    }).catch(() => {});

    function select(id, fromScene = false) {
      if (!stages.some(s => s.id === id)) return;
      selected = id;
      if (!fromScene) {
        if (mode !== 'workflow') setMode('workflow');
        viewport?.select?.(id);
      }
      for (const [key, b] of stageButtons) b.setAttribute('aria-pressed', String(key === id));
      const stage = stages.find(s => s.id === id);
      panel.replaceChildren(el('p', 'spatial-kicker', 'STAGE ' + stage.index),
        el('h3', '', stage.label), el('p', 'spatial-muted', stage.description));
      const lanes = catalog ? catalog.lanes.filter(l => l.stage === id) : [];
      if (!catalog) panel.append(el('p', 'spatial-muted', 'Inventory not available yet.'));
      else if (!lanes.length) panel.append(el('p', 'spatial-muted', 'No catalogued lanes for this stage.'));
      for (const lane of lanes) {
        const item = el('div', 'spatial-lane');
        item.append(el('strong', '', lane.label), el('span', 'spatial-tag', lane.status === 'CODE_PRESENT' ? 'Code present' : lane.status === 'CHECKOUT_UNAVAILABLE' ? 'Checkout unavailable' : 'Not in checkout'),
          el('p', 'spatial-muted', lane.description));
        panel.append(item);
      }
      panel.append(button('Open workflow details', () => navigate('research-workflow'), 'spatial-action'));
      readout.textContent = catalog ? lanes.length + ' catalogued lanes in this stage · code presence is not execution.' : 'Inventory unavailable · no execution inferred.';
    }
    function renderInventory() {
      inventory.replaceChildren(el('h3', '', 'Coverage by stage'));
      if (!catalog) {
        inventory.append(el('p', 'spatial-muted', 'Inventory unavailable.'));
        return;
      }
      for (const stage of stages) {
        const lanes = catalog.lanes.filter(l => l.stage === stage.id);
        const present = lanes.filter(l => l.status === 'CODE_PRESENT').length;
        const row = el('div', 'spatial-coverage-row');
        const label = el('span', '', stage.label + ' · ' + present + '/' + lanes.length + ' code present');
        const bar = el('div', 'spatial-coverage-track');
        bar.setAttribute('aria-hidden', 'true');
        const fill = el('span', 'spatial-coverage-fill');
        fill.style.width = (lanes.length ? 100 * present / lanes.length : 0) + '%';
        bar.append(fill);
        row.append(label, bar);
        inventory.append(row);
      }
      inventory.append(el('p', 'spatial-muted', 'Source-file inventory only; not execution or validation.'));
    }
    if (window.NTSSpatialViewport) {
      try {
        viewport = window.NTSSpatialViewport.mount(canvas, { onSelect: id => select(id, true) });
      } catch (_) {
        canvas.replaceChildren(el('p', 'spatial-muted', 'Spatial rendering unavailable. Use stage navigation below.'));
      }
    } else canvas.append(el('p', 'spatial-muted', 'Spatial rendering unavailable. Use stage navigation below.'));
    if (!viewport?.setMode || viewport.available === false || !window.NTSSpatialConnectome) connectomeMode.disabled = true;
    legend.textContent = 'CYAN · stages   AMBER · selected';
    select(selected);
    if (!connectomeMode.disabled) setMode('connectome');
    async function load() {
      const seq = ++generation;
      controller?.abort();
      controller = typeof AbortController === 'function' ? new AbortController() : null;
      readout.textContent = 'Loading read-only inventory…';
      try {
        const next = await fetchJson('/command-center/research-workflow', controller ? { signal: controller.signal } : {});
        if (!active || seq !== generation) return;
        if (!next || next.schema_version !== 'nts-research-workflow-ui/v1' ||
            next.scientific_pass !== false || next.asankhata_firewall_intact !== true ||
            next.standing !== 'HOLD / CONDITIONAL' || next.numerical_mode !== 'DIAGNOSTIC_FLOAT_ONLY' ||
            !Array.isArray(next.lanes) || !next.lanes.length || new Set(next.lanes.map(l => l?.id)).size !== next.lanes.length ||
            !next.lanes.every(l => l && typeof l.id === 'string' && l.id && typeof l.label === 'string' && stages.some(s => s.id === l.stage) &&
              ['CODE_PRESENT', 'NOT_IN_CHECKOUT', 'CHECKOUT_UNAVAILABLE'].includes(l.status))) throw new Error('Invalid inventory');
        catalog = next;
      } catch (_) {
        if (!active || seq !== generation) return;
        catalog = null;
      }
      select(selected, true);
      renderInventory();
    }
    load();
    return () => {
      active = false;
      generation++;
      controller?.abort();
      if (xrSession) xrSession.end().catch(() => {});
      viewport?.destroy?.();
      shell.remove();
    };
  }
  return { mount };
})();

