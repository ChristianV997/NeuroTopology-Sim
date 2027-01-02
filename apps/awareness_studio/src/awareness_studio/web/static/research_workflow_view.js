/* Read-only workflow catalogue. The host supplies fetchJson(path, {signal}). */
'use strict';

window.NTSResearchWorkflowView = (() => {
  const endpoint = '/command-center/research-workflow';
  const schema = 'nts-research-workflow-ui/v1';

  function mount(root, { fetchJson } = {}) {
    if (!root || typeof fetchJson !== 'function') throw new TypeError('Root and fetchJson are required');
    let active = true, generation = 0, controller, selected = null, data = null;
    const el = (tag, cls, value) => {
      const node = document.createElement(tag);
      if (cls) node.className = cls;
      if (value !== undefined && value !== null) node.textContent = String(value);
      return node;
    };
    const shell = el('section', 'nts-workflow');
    shell.setAttribute('aria-label', 'Unified research workflow');
    root.replaceChildren(shell);
    const header = el('header', 'nw-header');
    const title = el('div');
    title.append(el('p', 'nw-kicker', 'Research architecture'), el('h2', '', 'Unified research workflow'),
      el('p', 'nw-muted', 'Read-only catalogue of declared workflow components.'));
    const refresh = el('button', 'nw-refresh', 'Refresh catalogue');
    refresh.type = 'button';
    header.append(title, refresh);
    const boundary = el('div', 'nw-boundary');
    boundary.append(el('strong', '', 'HOLD / CONDITIONAL'),
      el('span', '', 'Scientific pass: false · Firewall intact: true · Diagnostic float only'),
      el('p', '', 'Conditioned processes only. No awakening, Nibbāna or experience inference.'));
    const message = el('p', 'nw-message');
    message.setAttribute('role', 'status');
    const content = el('div', 'nw-content');
    shell.append(header, boundary, message, content);

    function section(label) {
      const node = el('section', 'nw-section');
      node.append(el('h3', '', label));
      return node;
    }
    function measurementMap() {
      const map = section('Six distinct measurement surfaces');
      map.append(el('p', 'nw-muted', 'Conceptual map of conditioned readouts. No measurements or independence are implied.'));
      const grid = el('div', 'nw-surface-grid');
      const surfaces = [
        ['φ_N', 'Neural response', 'Recorded neural responses to the task or stimulus.'],
        ['φ_F', 'Perturbation response', 'Response or susceptibility to a defined perturbation.'],
        ['φ_A', 'Objective sensitivity', 'Task-specific sensitivity, such as d′ or a threshold.'],
        ['φ_C', 'Confidence', 'Confidence judgments and metacognitive measures.'],
        ['φ_R', 'Explicit report', 'Time-stamped or retrospective self-report.'],
        ['φ_P', 'Action policy', 'History-conditioned action when a real opportunity exists.']
      ];
      surfaces.forEach(([symbol, label, description]) => {
        const card = el('article', 'nw-surface');
        card.append(el('span', 'nw-symbol', symbol), el('strong', '', label), el('p', '', description));
        grid.append(card);
      });
      map.append(grid);
      return map;
    }
    function render() {
      content.replaceChildren();
      const stages = section('Workflow stages');
      const rail = el('div', 'nw-stages');
      const detail = el('div', 'nw-detail');
      const stage = data.stages.find(s => s.id === selected) || data.stages[0];
      selected = stage ? stage.id : null;
      data.stages.forEach((s, i) => {
        const button = el('button', 'nw-stage');
        button.type = 'button';
        button.setAttribute('aria-pressed', String(s.id === selected));
        button.append(el('span', 'nw-number', String(i + 1).padStart(2, '0')), el('span', '', s.label));
        button.addEventListener('click', () => {
          selected = s.id;
          Array.from(rail.children).forEach((b, j) => b.setAttribute('aria-pressed', String(j === i)));
          detail.replaceChildren(el('strong', '', s.label), el('p', '', s.description));
          renderLanes();
        });
        rail.append(button);
      });
      if (stage) detail.append(el('strong', '', stage.label), el('p', '', stage.description));
      stages.append(rail, detail);
      const lanes = section('Capability lanes');
      lanes.append(el('p', 'nw-muted', 'Code presence describes the checkout only. Execution has not been established.'));
      const grid = el('div', 'nw-grid');
      const count = el('p', 'nw-count');
      count.setAttribute('role', 'status');
      function renderLanes() {
        grid.replaceChildren();
        const visible = data.lanes.filter(l => l.stage === selected);
        count.textContent = visible.length + ' of ' + data.lanes.length + ' lanes';
        visible.forEach(l => {
        const card = el('article', 'nw-card');
        const status = l.status === 'CODE_PRESENT' ? 'Code present' : l.status === 'NOT_IN_CHECKOUT' ? 'Not in checkout' : l.status;
        card.append(el('span', 'nw-tag', status), el('h4', '', l.label),
          el('p', 'nw-muted', `${l.kind} · ${l.stage}`), el('p', '', l.description));
        if (l.requirements != null) {
          const details = el('details');
          details.append(el('summary', '', 'Source markers'));
          const values = Array.isArray(l.requirements) ? l.requirements : [l.requirements];
          const list = el('ul');
          values.forEach(v => list.append(el('li', '', v)));
          details.append(list);
          card.append(details);
        }
          grid.append(card);
        });
      }
      renderLanes();
      lanes.append(count, grid);
      const gates = section('Evidence and boundaries');
      const list = el('ul', 'nw-gates');
      data.gates.forEach(g => {
        const item = el('li');
        item.append(el('span', 'nw-tag', g.status), el('strong', '', g.label), el('p', '', g.detail));
        list.append(item);
      });
      gates.append(list);
      content.append(measurementMap(), stages, lanes, gates);
    }
    async function load() {
      const request = ++generation;
      if (controller) controller.abort();
      controller = typeof AbortController === 'function' ? new AbortController() : null;
      message.textContent = 'Loading catalogue…';
      shell.setAttribute('aria-busy', 'true');
      try {
        const next = await fetchJson(endpoint, controller ? { signal: controller.signal } : {});
        if (!active || request !== generation) return;
        if (!next || next.schema_version !== schema || next.standing !== 'HOLD / CONDITIONAL' ||
            next.scientific_pass !== false || next.asankhata_firewall_intact !== true ||
            next.numerical_mode !== 'DIAGNOSTIC_FLOAT_ONLY' ||
            !['stages', 'lanes', 'gates'].every(k => Array.isArray(next[k]) && next[k].length &&
              next[k].every(v => v && typeof v === 'object' && typeof v.id === 'string') &&
              new Set(next[k].map(v => v.id)).size === next[k].length) ||
            !next.stages.every(s => ['prepare','compare','review'].includes(s.id) &&
              typeof s.label === 'string' && typeof s.description === 'string') ||
            !next.lanes.every(l => next.stages.some(s => s.id === l.stage) &&
              typeof l.label === 'string' && typeof l.description === 'string' &&
              ['CODE_PRESENT','NOT_IN_CHECKOUT','CHECKOUT_UNAVAILABLE'].includes(l.status)) ||
            !next.gates.every(g => typeof g.label === 'string' && typeof g.detail === 'string' &&
              ['NOT_ASSESSED','REVIEW_REQUIRED','HOLD'].includes(g.status))) {
          throw new Error('Unexpected catalogue contract');
        }
        data = next;
        render();
        message.textContent = 'Catalogue loaded. No execution or validation result is implied.';
      } catch (_) {
        if (!active || request !== generation) return;
        data = null;
        content.replaceChildren();
        message.textContent = 'Catalogue unavailable or incompatible. Refresh to try again.';
      } finally {
        if (active && request === generation) shell.removeAttribute('aria-busy');
      }
    }
    refresh.addEventListener('click', load);
    load();
    return () => {
      active = false;
      generation++;
      if (controller) controller.abort();
      refresh.removeEventListener('click', load);
      shell.remove();
    };
  }
  return { mount };
})();

