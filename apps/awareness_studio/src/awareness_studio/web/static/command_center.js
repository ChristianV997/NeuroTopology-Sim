/* SCIENCER-D Command Centre v2 — Zero-dependency interactive frontend.
 * Aligns with the Stitch "NeuroTopology Research Command Center" DESIGN.md.
 * Safety invariants:
 *   - All untrusted/server text is escaped via esc() before HTML rendering.
 *   - Synthetic sandbox is visibly watermarked SYNTHETIC_ONLY / scientific_pass=false.
 *   - Accepts both data_mode === 'artifact_backed' and legacy 'real' when available.
 *   - No empirical data fabrication; no pipeline dataset execution from the UI.
 */
'use strict';

(() => {
  const $ = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => Array.from(ctx.querySelectorAll(sel));

  const STORAGE_THEME = 'nts.cc.theme';
  const STORAGE_DENSITY = 'nts.cc.density';
  const STORAGE_BASE_URL = 'nts.cc.baseUrl';
  const SESSION_API_KEY = 'nts.cc.apiKey';
  const SESSION_KEY_ORIGIN = 'nts.cc.apiKeyOrigin';

  const VIEW_META = {
    overview: { crumb: 'RESEARCH OPS HUB / SCIENCER-D', title: 'Overview' },
    spatial: { crumb: 'RESEARCH OPS HUB / SPATIAL', title: 'Spatial Deck' },
    'research-workflow': { crumb: 'RESEARCH OPS HUB / INTEGRATION', title: 'Research Workflow' },
    workbench: { crumb: 'SIGNAL & TOPOLOGY / WORKBENCH', title: 'Signal Reader & Topology Sandbox' },
    agents: { crumb: 'AUTONOMOUS RESEARCH / ORCHESTRATOR', title: 'Runs, Agents & Copilot' },
    graph: { crumb: 'KNOWLEDGE VAULT / REGISTRY', title: 'Registry, Concept Graph & Guardrails' },
    atlas: { crumb: 'BRAIN DATA / VISUALIZATION', title: 'Brain Atlas' },
  };

  const state = {
    workspace: 'spatial',
    workbenchTab: 'synthetic',
    registryTab: 'graph',
    baseUrl: safeLoadBaseUrl(),
    overview: null,
    overviewError: null,
    graph: null,
    synth: null,
    synthParams: {
      frequency_hz: 10.0,
      coupling: 0.65,
      noise: 0.15,
      perturbation: 0.0,
      seed: 0,
      compare_mode: false,
    },
    selectedSubject: '',
    vizId: '',
    vizForce: '',
    selectedRunId: '',
    selectedRunArtifacts: null,
    runStreamText: '',
    selectedNodeId: null,
    graphFilter: 'all',
    graphSearch: '',
    graphZoom: 1,
    graphPanX: 0,
    graphPanY: 0,
    synthPlaying: false,
    synthPhaseOffset: 0,
    toolsList: null,
    toolsError: null,
    airtableSyncResult: null,
    airtableError: null,
    readiness: null,
    graphLoading: false,
    graphError: null,
    synthLoading: false,
    synthError: null,
    paletteIndex: 0,
    litSource: 'pubmed',
    litResults: null,
    dsResults: null,
    chatMode: 'EXPLAIN',
    chatStream: true,
    chatOutput: '',
    chatSources: [],
  };

  let synthTimer = null;
  let renderedWorkspace = null;
  let toastTimer = null;
  let synthPlayTimer = null;
  let workflowCleanup = null;
  let spatialCleanup = null;
  const reqSeq = { overview: 0, synth: 0, graph: 0, preview: 0, tools: 0, airtable: 0,
    chat: 0, lit: 0, datasets: 0, run: 0, runFile: 0, runStream: 0, dryRun: 0 };

  function deriveIntegrationStatus(overview) {
    const integrations = overview && typeof overview.integrations === 'object' && overview.integrations !== null
      ? overview.integrations
      : null;

    const at = integrations && typeof integrations.airtable === 'object' && integrations.airtable !== null
      ? integrations.airtable
      : null;
    let airtable;
    if (!at || typeof at.api_key_set !== 'boolean' || typeof at.base_id_set !== 'boolean') {
      airtable = {
        status: 'UNKNOWN',
        pill: 'pill--warn',
        detail: 'Backend did not report Airtable api_key_set/base_id_set status',
      };
    } else if (at.api_key_set === true && at.base_id_set === true) {
      airtable = {
        status: 'CONFIGURED',
        pill: 'pill--ok',
        detail: at.note || (at.enabled === true
          ? 'Enabled · dry-run default (allow_write=false)'
          : 'Credentials set · AIRTABLE_ENABLED=false · allow_write=false'),
      };
    } else {
      airtable = {
        status: 'UNAVAILABLE',
        pill: 'pill--warn',
        detail: at.note || 'AIRTABLE_API_KEY / AIRTABLE_BASE_ID not set · dry-run ready',
      };
    }

    const lin = integrations ? integrations.linear_configured : undefined;
    let linear;
    if (typeof lin !== 'boolean') {
      linear = {
        status: 'UNKNOWN',
        pill: 'pill--warn',
        detail: 'Backend did not report linear_configured status',
      };
    } else if (lin === true) {
      linear = {
        status: 'CONFIGURED',
        pill: 'pill--ok',
        detail: 'LINEAR_API_KEY configured',
      };
    } else {
      linear = {
        status: 'UNAVAILABLE',
        pill: 'pill--warn',
        detail: 'LINEAR_API_KEY not set',
      };
    }

    const te = integrations ? integrations.tools_enabled : undefined;
    const allowlist = integrations && Array.isArray(integrations.tools_allowlist)
      ? integrations.tools_allowlist
      : null;
    let tools;
    if (typeof te !== 'boolean') {
      tools = {
        status: 'UNKNOWN',
        pill: 'pill--warn',
        detail: 'Backend did not report tools_enabled status',
      };
    } else if (te === true) {
      tools = {
        status: 'CONFIGURED',
        pill: 'pill--ok',
        detail: `${allowlist ? allowlist.length : 'unknown'} allowlisted`,
      };
    } else {
      tools = {
        status: 'UNAVAILABLE',
        pill: 'pill--warn',
        detail: `tools_enabled=false · ${allowlist ? allowlist.length : 0} allowlisted`,
      };
    }

    return { airtable, linear, tools };
  }

  function deriveReadinessStatus(payload, error) {
    if (error) {
      if (error.status === 503) {
        return {
          status: 'UNAVAILABLE',
          pill: 'pill--warn',
          label: 'NOT READY',
          detail: error.message || 'Readiness probe returned 503',
        };
      }
      return {
        status: 'UNKNOWN',
        pill: 'pill--warn',
        label: 'UNKNOWN',
        detail: error.message || 'Readiness probe unavailable',
      };
    }
    if (!payload || typeof payload !== 'object' || typeof payload.ready !== 'boolean') {
      return {
        status: 'UNKNOWN',
        pill: 'pill--warn',
        label: 'UNKNOWN',
        detail: 'Readiness payload missing boolean ready field',
      };
    }
    if (payload.ready === true && payload.static_assets_ready === true) {
      return {
        status: 'READY',
        pill: 'pill--ok',
        label: 'READY',
        detail: `${payload.backend || 'unknown backend'} · static assets ready`,
      };
    }
    if (payload.ready === false || payload.static_assets_ready === false) {
      const missing = Array.isArray(payload.missing_assets) && payload.missing_assets.length
        ? `Missing assets: ${payload.missing_assets.join(', ')}`
        : 'Readiness reported not ready';
      return {
        status: 'UNAVAILABLE',
        pill: 'pill--warn',
        label: 'NOT READY',
        detail: missing,
      };
    }
    return {
      status: 'UNKNOWN',
      pill: 'pill--warn',
      label: 'UNKNOWN',
      detail: 'Readiness payload missing boolean static_assets_ready field',
    };
  }

  function normalizeBackendUrl(value) {
    const raw = String(value || '').trim();
    if (!raw) return '';
    if (!/^https?:\/\//i.test(raw) || /[?#\\\s]/.test(raw)) {
      throw new Error('Use an HTTP(S) base URL without credentials, query or fragment');
    }
    const parsed = new URL(raw);
    if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password) {
      throw new Error('Use an HTTP(S) base URL without credentials, query or fragment');
    }
    return parsed.origin + parsed.pathname.replace(/\/+$/, '');
  }

  function safeLoadBaseUrl() {
    try {
      return normalizeBackendUrl(localStorage.getItem(STORAGE_BASE_URL));
    } catch {
      return '';
    }
  }

  function apiUrl(path) {
    return `${state.baseUrl}${path}`;
  }

  function authHeaders() {
    const key = sessionStorage.getItem(SESSION_API_KEY) || '';
    return key && sessionStorage.getItem(SESSION_KEY_ORIGIN) === backendOrigin(state.baseUrl)
      ? { 'X-Awareness-Key': key } : {};
  }

  function backendOrigin(base) {
    try { return new URL(base || '/', window.location.origin).origin; } catch { return ''; }
  }

  function beginRequest(kind) {
    const seq = ++reqSeq[kind];
    return () => seq === reqSeq[kind];
  }

  function resetBackendState() {
    clearTimeout(synthTimer);
    synthTimer = null;
    Object.keys(reqSeq).forEach(k => { reqSeq[k]++; });
    const dialog = $('#preview-dialog');
    if (dialog?.open) dialog.close();
    Object.assign(state, { overview: null, overviewError: null, graph: null, synth: null, readiness: null,
      graphLoading: false, graphError: null, synthLoading: false, synthError: null,
      toolsList: null, toolsError: null, selectedNodeId: null, selectedRunId: '',
      selectedRunArtifacts: null, runStreamText: '', chatOutput: '', chatSources: [],
      litResults: null, dsResults: null, airtableSyncResult: null, airtableError: null });
  }

  function syncAtlasLink() {
    const link = $('[data-unified-atlas-link]');
    if (link) link.href = apiUrl('/static/unified_spatial.html');
  }

  function esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]
    ));
  }

  function fmtNum(value, digits = 3) {
    const n = Number(value);
    return Number.isFinite(n) ? n.toFixed(digits) : 'n/a';
  }

  function fmtSci(value) {
    const n = Number(value);
    return Number.isFinite(n) ? n.toExponential(2) : 'n/a';
  }

  function fmtBytes(value) {
    const n = Number(value || 0);
    if (n < 1024) return `${n} B`;
    if (n < 1048576) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / 1048576).toFixed(1)} MB`;
  }

  function fmtAge(iso) {
    if (!iso) return 'n/a';
    const ms = Date.now() - new Date(iso).getTime();
    if (!Number.isFinite(ms)) return 'n/a';
    const mins = Math.floor(ms / 60000);
    if (mins < 2) return 'just now';
    if (mins < 60) return `${mins}m ago`;
    const hours = Math.floor(mins / 60);
    if (hours < 24) return `${hours}h ago`;
    return `${Math.floor(hours / 24)}d ago`;
  }

  function isEmpiricalAvailable() {
    const st = state.overview?.command_center_status;
    return Boolean(
      st
      && (st.data_mode === 'artifact_backed' || st.data_mode === 'real')
      && st.real_results?.status === 'available'
    );
  }

  function toast(message) {
    const el = $('#cc-toast');
    if (!el) return;
    el.textContent = message;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }

  function applyTheme(theme) {
    const mode = theme === 'light' ? 'light' : 'dark';
    document.documentElement.classList.toggle('dark', mode === 'dark');
    document.documentElement.classList.toggle('light', mode === 'light');
    $('#theme-dark')?.classList.toggle('active', mode === 'dark');
    $('#theme-light')?.classList.toggle('active', mode === 'light');
    try { localStorage.setItem(STORAGE_THEME, mode); } catch { /* ignore */ }
    $$('.atlas-frame').forEach((frame) => {
      try {
        frame.contentWindow?.postMessage({ type: 'nts:theme', theme: mode }, window.location.origin);
      } catch { /* cross-origin safe */ }
    });
  }

  function applyDensity(density) {
    const mode = density === 'compact' ? 'compact' : 'comfortable';
    document.documentElement.dataset.density = mode;
    $('#density-compact')?.classList.toggle('active', mode === 'compact');
    $('#density-comfortable')?.classList.toggle('active', mode === 'comfortable');
    try { localStorage.setItem(STORAGE_DENSITY, mode); } catch { /* ignore */ }
  }

  function updateBackendPill(ok, label) {
    const pill = $('#backend-pill');
    if (!pill) return;
    pill.className = `pill ${ok ? 'pill--ok' : 'pill--warn'}`;
    pill.innerHTML = `<span class="pill-dot"></span>${esc(label)}`;
  }

  async function fetchJson(path, options = {}) {
    const resp = await fetch(apiUrl(path), {
      cache: 'no-store',
      redirect: 'error',
      ...options,
      headers: { ...authHeaders(), ...(options.headers || {}) },
    });
    const text = await resp.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { /* keep text */ }
    if (!resp.ok) {
      const detail = data?.detail
        ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail))
        : (text || resp.statusText);
      const err = new Error(`${resp.status}: ${detail}`);
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  async function openArtifactPreview(path) {
    const seq = ++reqSeq.preview;
    ++reqSeq.runFile;
    const dlg = $('#preview-dialog');
    $('#preview-title').textContent = path;
    $('#preview-body').textContent = 'Loading repository artifact…';
    if (dlg && !dlg.open) dlg.showModal();
    try {
      const data = await fetchJson(`/research-ops/file?path=${encodeURIComponent(path)}`);
      if (seq !== reqSeq.preview) return;
      $('#preview-body').textContent = data?.content || '(empty file)';
    } catch (err) {
      if (seq !== reqSeq.preview) return;
      $('#preview-body').textContent = `Preview unavailable: ${err.message}`;
    }
  }

  async function loadOverview() {
    const seq = ++reqSeq.overview;
    try {
      const [overviewResult, readyResult] = await Promise.allSettled([
        fetchJson('/command-center/overview'),
        fetchJson('/ready'),
      ]);
      if (seq !== reqSeq.overview) return;
      if (overviewResult.status === 'rejected') {
        throw overviewResult.reason;
      }
      const overview = overviewResult.value;
      if (!overview || overview.schema_version !== 'command-center-overview/v2' ||
          overview.scientific_pass !== false ||
          overview.claim_scope !== 'research_operations_inventory_not_clinical_or_physical_proof' ||
          !['artifact_backed', 'unavailable'].includes(overview.data_mode)) {
        state.overview = null;
        throw new Error('Incompatible Command Centre overview or governance status.');
      }
      state.overview = overview;
      state.overviewError = null;
      state.readiness = readyResult.status === 'fulfilled'
        ? deriveReadinessStatus(readyResult.value, null)
        : deriveReadinessStatus(null, readyResult.reason);
      const ok = state.overview?.health?.status === 'ok';
      let label;
      let pillOk = ok;
      if (state.readiness.status === 'UNAVAILABLE') {
        label = 'DEGRADED · NOT READY';
        pillOk = false;
      } else if (isEmpiricalAvailable()) {
        label = 'ARTIFACT-BACKED · READ ONLY';
      } else if (ok) {
        label = 'BACKEND ONLINE · INVENTORY ONLY';
      } else if (state.overview?.health?.status) {
        label = 'DEGRADED';
      } else {
        label = 'STATUS UNKNOWN';
      }
      updateBackendPill(pillOk, label);
      render();
    } catch (err) {
      if (seq !== reqSeq.overview) return;
      state.overview = null;
      state.overviewError = err.message;
      state.readiness = deriveReadinessStatus(null, err);
      updateBackendPill(false, 'BACKEND UNAVAILABLE');
      // render() keeps overview-independent workspaces (spatial,
      // research-workflow, atlas) usable from their own endpoints and
      // fails closed with the error card everywhere else.
      render();
    }
  }

  async function loadSynth() {
    const seq = ++reqSeq.synth;
    state.synthLoading = true;
    state.synthError = null;
    const p = state.synthParams;
    const qs = new URLSearchParams({
      frequency_hz: String(p.frequency_hz),
      coupling: String(p.coupling),
      noise: String(p.noise),
      perturbation: String(p.perturbation),
      seed: String(p.seed),
      compare_mode: String(p.compare_mode),
    });
    try {
      const data = await fetchJson(`/command-center/workbench/synthetic?${qs.toString()}`);
      if (seq !== reqSeq.synth) return;
      state.synth = data;
      state.synthLoading = false;
      state.synthError = null;
      if (state.workspace === 'workbench') render();
    } catch (err) {
      if (seq !== reqSeq.synth) return;
      state.synthLoading = false;
      state.synthError = err.message;
      toast(`Synthetic sandbox error: ${err.message}`);
      if (state.workspace === 'workbench') render();
    }
  }

  function scheduleSynth() {
    clearTimeout(synthTimer);
    synthTimer = setTimeout(loadSynth, 120);
  }

  async function loadGraph() {
    const seq = ++reqSeq.graph;
    state.graphLoading = true;
    state.graphError = null;
    try {
      const data = await fetchJson('/research-ops/graph');
      if (seq !== reqSeq.graph) return;
      state.graph = data;
      state.graphLoading = false;
      state.graphError = null;
      if (state.workspace === 'graph') render();
    } catch (err) {
      if (seq !== reqSeq.graph) return;
      state.graphLoading = false;
      state.graphError = err.message;
      toast(`Graph load failed: ${err.message}`);
      if (state.workspace === 'graph') render();
    }
  }

  // ── Brain Atlas ──────────────────────────────────────────────────────────

  function currentTheme() {
    return document.documentElement.classList.contains('light') ? 'light' : 'dark';
  }

  function atlasViews() {
    return (state.overview?.visualizers || []).filter((v) => v.id !== 'studio');
  }

  // Deep links: #overview, #atlas/<viewer-id>, #workbench, #agents, #graph
  function applyHash() {
    const raw = window.location.hash;
    const atlasMatch = /^#atlas(?:\/([a-z0-9-]+))?$/.exec(raw);
    if (atlasMatch) {
      state.workspace = 'atlas';
      if (atlasMatch[1]) state.vizId = atlasMatch[1];
      return true;
    }
    const wsMatch = /^#(overview|workbench|agents|graph|research-workflow|spatial)$/.exec(raw);
    if (wsMatch) {
      switch (wsMatch[1]) {
        case 'overview': state.workspace = 'overview'; break;
        case 'spatial': state.workspace = 'spatial'; break;
        case 'research-workflow': state.workspace = 'research-workflow'; break;
        case 'workbench': state.workspace = 'workbench'; break;
        case 'agents': state.workspace = 'agents'; break;
        case 'graph': state.workspace = 'graph'; break;
        default: return false;
      }
      return true;
    }
    return false;
  }

  function syncHash() {
    const target = state.workspace === 'atlas'
      ? `#atlas/${state.vizId}`
      : `#${state.workspace}`;
    if (window.location.hash !== target) {
      window.history.replaceState(null, '', target);
    }
  }

  function viewAtlas() {
    const views = atlasViews();
    if (!views.length) {
      return '<section class="card"><div class="empty-state">No viewers are registered by this backend.</div></section>';
    }
    let cur = views.find((v) => v.id === state.vizId);
    if (!cur) {
      cur = views.find((v) => v.available && v.data_ready) || views[0];
      state.vizId = cur.id;
    }
    const tabs = views.map((v) => `
      <button type="button" role="tab" data-viz="${esc(v.id)}" aria-selected="${v.id === cur.id}" class="${v.id === cur.id ? 'active' : ''}">
        <span class="atlas-dot ${v.available && v.data_ready ? 'atlas-dot--ready' : ''}" aria-hidden="true"></span>${esc(v.label)}
      </button>`).join('');
    const show = cur.available && (cur.data_ready || state.vizForce === cur.id);
    const src = `${apiUrl(cur.route)}?embed=1&theme=${currentTheme()}`;
    const stage = show
      ? `<iframe class="atlas-frame" src="${esc(src)}" title="${esc(cur.label)}"></iframe>`
      : `<div class="card stack-md">
          <div class="notice notice--warn">
            <strong>${cur.available ? 'No data for this view yet.' : 'This viewer page is not shipped.'}</strong>
            ${esc(cur.data_hint || '')}
          </div>
          ${cur.available ? `<div><button class="btn btn--secondary btn--sm" type="button" data-viz-force="${esc(cur.id)}">Show the page anyway</button></div>` : ''}
        </div>`;
    return `
      <section class="stack-md">
        <div class="cc-seg atlas-tabs" role="tablist" aria-label="Brain viewers">${tabs}</div>
        <div class="row-between row-wrap">
          <p class="muted" style="margin:0">${esc(cur.description)}</p>
          <div class="row-wrap">
            <span class="pill ${cur.data_ready ? 'pill--ok' : 'pill--warn'}">${cur.data_ready ? 'DATA ON DISK' : 'NO DATA'}</span>
            <a class="btn btn--secondary btn--sm" href="${esc(apiUrl(cur.route))}" target="_blank" rel="noopener">Open full page</a>
          </div>
        </div>
        ${stage}
      </section>`;
  }

  // ── SVG Renderers ────────────────────────────────────────────────────────────

  function renderPhaseContourSvg(states) {
    if (!states || !states.length) return '';
    const W = 620, H = 210, pad = 42;
    const xs = states.map((s) => Number(s.q_net_mean) || 0);
    const ys = states.map((s) => Number(s.f_dress_mean) || 0);
    const minX = Math.min(...xs), maxX = Math.max(...xs);
    const minY = Math.min(...ys), maxY = Math.max(...ys);
    const sx = (v) => pad + ((v - minX) / Math.max(maxX - minX, 1e-9)) * (W - pad * 2);
    const sy = (v) => H - pad - ((v - minY) / Math.max(maxY - minY, 1e-9)) * (H - pad * 2);
    const pts = states.map((s) => `${sx(Number(s.q_net_mean) || 0).toFixed(1)},${sy(Number(s.f_dress_mean) || 0).toFixed(1)}`).join(' ');
    const dots = states.map((s, i) => {
      const cx = sx(Number(s.q_net_mean) || 0).toFixed(1);
      const cy = sy(Number(s.f_dress_mean) || 0).toFixed(1);
      const fill = i === states.length - 1 ? 'var(--secondary)' : 'var(--primary)';
      return `<circle cx="${cx}" cy="${cy}" r="5.5" fill="${fill}"/><text x="${cx}" y="${Number(cy) - 10}" text-anchor="middle" fill="var(--on-surface)" font-size="11" font-family="var(--font-mono)">${esc(s.task_label)}</text>`;
    }).join('');
    return `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="State mean q_net versus f_dress proxy contour">
        <line x1="${pad}" y1="24" x2="${W - pad}" y2="24" stroke="var(--outline-variant)" stroke-dasharray="3 3"/>
        <line x1="${pad}" y1="${H / 2}" x2="${W - pad}" y2="${H / 2}" stroke="var(--outline-variant)" stroke-dasharray="3 3"/>
        <line x1="${pad}" y1="${H - pad}" x2="${W - pad}" y2="${H - pad}" stroke="var(--outline-variant)"/>
        <polyline points="${pts}" fill="none" stroke="var(--primary)" stroke-width="2.5"/>
        ${dots}
        <text x="${W / 2}" y="${H - 10}" text-anchor="middle" fill="var(--on-surface-variant)" font-size="10" font-family="var(--font-mono)">q_net proxy (mean)</text>
      </svg>`;
  }

  function renderWaveformsSvg(primary, compare) {
    const W = 760, rowH = 38, labelW = 68, H = primary.channels.length * rowH + 22;
    const n = primary.n_samples;
    const xOf = (i) => labelW + (i / Math.max(n - 1, 1)) * (W - labelW - 14);
    const pert = Number(state.synthParams.perturbation || 0) > 0;
    const pertBand = pert
      ? `<rect x="${xOf(Math.round(0.35 * 128)).toFixed(1)}" y="0" width="${(xOf(Math.round(0.60 * 128)) - xOf(Math.round(0.35 * 128))).toFixed(1)}" height="${H - 18}" fill="var(--secondary)" fill-opacity="0.11"/>`
      : '';
    const rows = primary.channels.map((ch, idx) => {
      const mid = idx * rowH + rowH * 0.55;
      const amp = rowH * 0.34;
      const shift = state.synthPhaseOffset % n;
      const sampleAt = (arr, i) => arr[(i + shift) % arr.length];
      const pathA = ch.samples.map((_, i) => {
        const v = sampleAt(ch.samples, i);
        return `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${(mid - Math.max(-1.6, Math.min(1.6, v)) * amp * 0.65).toFixed(1)}`;
      }).join(' ');
      let pathB = '';
      if (compare && compare.channels[idx]) {
        const cmp = compare.channels[idx].samples;
        pathB = `<path d="${cmp.map((_, i) => {
          const v = sampleAt(cmp, i);
          return `${i === 0 ? 'M' : 'L'}${xOf(i).toFixed(1)},${(mid - Math.max(-1.6, Math.min(1.6, v)) * amp * 0.65).toFixed(1)}`;
        }).join(' ')}" fill="none" stroke="var(--tertiary)" stroke-width="1.3" stroke-opacity="0.8" stroke-dasharray="4 2"/>`;
      }
      return `
        <line x1="${labelW}" y1="${mid.toFixed(1)}" x2="${W - 14}" y2="${mid.toFixed(1)}" stroke="var(--outline-variant)" stroke-opacity="0.45" stroke-width="0.7"/>
        <text x="8" y="${(mid + 4).toFixed(1)}" fill="var(--on-surface-variant)" font-size="11" font-family="var(--font-mono)">${esc(ch.id)}</text>
        ${pathB}
        <path d="${pathA}" fill="none" stroke="var(--primary)" stroke-width="1.6"/>`;
    }).join('');
    return `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Synthetic 8-channel waveform preview">
        ${pertBand}
        ${rows}
        <text x="${labelW}" y="${H - 4}" fill="var(--on-surface-variant)" font-size="10" font-family="var(--font-mono)">0.0 s</text>
        <text x="${W - 14}" y="${H - 4}" text-anchor="end" fill="var(--on-surface-variant)" font-size="10" font-family="var(--font-mono)">1.0 s · 128 Hz (synthetic)</text>
      </svg>`;
  }

  function renderPersistenceSvg(points) {
    const S = 260, p = 32;
    const mapX = (v) => p + v * (S - p * 1.5);
    const mapY = (v) => (S - p) - v * (S - p * 1.5);
    const dots = (points || []).map((pt) => {
      const color = pt.dim === 2 ? 'var(--secondary)' : 'var(--primary)';
      return `<circle cx="${mapX(pt.birth).toFixed(1)}" cy="${mapY(pt.death).toFixed(1)}" r="4.8" fill="${color}" fill-opacity="0.9"><title>H${pt.dim} birth=${pt.birth}, death=${pt.death}</title></circle>`;
    }).join('');
    return `
      <svg viewBox="0 0 ${S} ${S}" role="img" aria-label="Synthetic persistence diagram scatter">
        <rect x="${p}" y="${p * 0.5}" width="${S - p * 1.5}" height="${S - p * 1.5}" fill="var(--surface-lowest)" stroke="var(--outline-variant)"/>
        <line x1="${p}" y1="${S - p}" x2="${S - p * 0.5}" y2="${p * 0.5}" stroke="var(--outline-variant)" stroke-dasharray="4 3"/>
        ${dots}
        <text x="${S / 2}" y="${S - 8}" text-anchor="middle" fill="var(--on-surface-variant)" font-size="10" font-family="var(--font-mono)">Birth (synthetic)</text>
        <text x="12" y="${S / 2}" transform="rotate(-90 12 ${S / 2})" text-anchor="middle" fill="var(--on-surface-variant)" font-size="10" font-family="var(--font-mono)">Death</text>
      </svg>`;
  }

  // ── Workspace Views ──────────────────────────────────────────────────────────

  function viewOverview() {
    const ov = state.overview;
    const ro = ov.research_ops || {};
    const counts = ro.counts || {};
    const real = ov.command_center_status?.real_results || {};
    const empirical = isEmpiricalAvailable();
    const groups = (ro.artifact_groups || []).slice(0, 7);
    const maxGroup = Math.max(...groups.map((g) => g.count), 1);

    const feedItems = [
      ...(ov.recent_runs || []).slice(0, 3).map((r) => ({
        tag: 'RUN',
        cls: 'pill--info',
        title: r.run_id,
        meta: `${r.artifact_count} orchestrator artifacts`,
        time: 'orchestrator',
        action: `data-open-run="${esc(r.run_id)}"`,
      })),
      ...(ro.recent_artifacts || []).slice(0, 5).map((a) => ({
        tag: (a.kind || 'FILE').toUpperCase(),
        cls: '',
        title: a.name,
        meta: `${a.path} · ${fmtBytes(a.bytes)}`,
        time: fmtAge(a.updated_at),
        action: `data-preview-path="${esc(a.path)}"`,
      })),
    ].slice(0, 6);

    const visualizers = (ov.visualizers || []).map((v) => `
      <a class="viz-tile ${v.available ? '' : 'disabled'}" href="${v.id === 'studio' ? esc(v.route) : `#atlas/${esc(v.id)}`}">
        <div class="row-between">
          <strong>${esc(v.label)}</strong>
          <span class="pill ${v.available && v.data_ready ? 'pill--ok' : 'pill--warn'}" style="padding:2px 6px;font-size:10px">${v.available ? (v.data_ready ? 'DATA ON DISK' : 'NO DATA') : 'MISSING'}</span>
        </div>
        <span>${esc(v.description)}</span>
      </a>`).join('');

    const contourCard = empirical
      ? `${renderPhaseContourSvg(real.state_summaries || [])}`
      : `<div class="stack-sm">
          ${groups.length ? groups.map((g) => `
            <div class="dist-row">
              <span class="mono" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(g.name.replaceAll('_', ' '))}</span>
              <div class="dist-bar"><span style="width:${Math.max(4, (g.count / maxGroup) * 100)}%"></span></div>
              <span class="mono" style="text-align:right">${esc(g.count)}</span>
            </div>`).join('') : '<div class="empty-state">No generated output artifacts in this checkout.</div>'}
          <div class="notice notice--warn" style="margin-top:8px">
            <strong>Empirical artifacts unavailable.</strong> Showing repository artifact distribution instead. The UI never fabricates empirical subjects; use the <em>Signal &amp; Topology</em> synthetic sandbox for interactive waveform checks.
          </div>
        </div>`;

    return `
      <section class="grid-12">
        <article class="card col-8 hero-card">
          <div>
            <span class="cc-eyebrow">LIVE RESEARCH OPS · ${esc(ov.schema_version)}</span>
            <h2 class="hero-title">Build, monitor, and steer the NeuroTopology stack from one place.</h2>
            <p class="hero-copy">Unified read-only command centre combining repository telemetry, watermarked synthetic topology previews, autonomous orchestrator runs, and a grounded artifact concept graph.</p>
          </div>
          <div class="kpi-grid">
            <div class="kpi-cell">
              <span class="k">Dataset Mode</span>
              <span class="v" style="color:${empirical ? 'var(--primary)' : 'var(--secondary)'}">${empirical ? esc(real.dataset || 'ds005620') : 'STANDBY'}</span>
              <span class="s">${empirical ? 'artifact-backed run' : 'no local empirical artifacts'}</span>
            </div>
            <div class="kpi-cell">
              <span class="k">Sim Reports</span>
              <span class="v tabular">${esc(counts.simulation_reports ?? 0)}</span>
              <span class="s">committed REPORT_*.md</span>
            </div>
            <div class="kpi-cell">
              <span class="k">Artifacts</span>
              <span class="v tabular">${esc(counts.output_artifacts ?? 0)}</span>
              <span class="s">${esc(counts.rag_artifacts ?? 0)} RAG assets indexed</span>
            </div>
            <div class="kpi-cell">
              <span class="k">Orchestrator</span>
              <span class="v tabular">${esc((ov.recent_runs || []).length)}</span>
              <span class="s">recent run directories</span>
            </div>
          </div>
        </article>

        <article class="card col-4 stack-md">
          <div class="card-head" style="margin-bottom:0">
            <div>
              <h3>Command signal</h3>
              <p>Live posture from FastAPI backend</p>
            </div>
            <span class="pill pill--ok"><span class="pill-dot"></span>CONNECTED</span>
          </div>
          <div class="stack-sm">
            <div class="card--subtle row-between">
              <div><div style="font-weight:600;font-size:13px">Backend source</div><div class="mono muted" style="font-size:11px">${esc(state.baseUrl || 'same-origin')}</div></div>
              <span class="pill ${ov.health?.status === 'ok' ? 'pill--ok' : 'pill--warn'}">${ov.health?.status === 'ok' ? 'ONLINE' : (ov.health?.status ? 'DEGRADED' : 'UNKNOWN')}</span>
            </div>
            <div class="card--subtle row-between">
              <div><div style="font-weight:600;font-size:13px">Readiness probe</div><div class="mono muted" style="font-size:11px">${esc(state.readiness?.detail || 'GET /ready not yet reported')}</div></div>
              <span class="pill ${esc(state.readiness?.pill || 'pill--warn')}">${esc(state.readiness?.label || 'UNKNOWN')}</span>
            </div>
            <div class="card--subtle row-between">
              <div><div style="font-weight:600;font-size:13px">Retrieval backend</div><div class="mono muted" style="font-size:11px">${esc(ov.health?.backend || 'unknown')} · tools ${typeof ov.health?.tools_enabled === 'boolean' ? (ov.health.tools_enabled ? 'on' : 'off') : 'unknown'}</div></div>
              <span class="pill pill--info">${esc(ov.health?.version || 'unknown')}</span>
            </div>
            <div class="card--subtle row-between">
              <div><div style="font-weight:600;font-size:13px">Write auth gate</div><div class="muted" style="font-size:11px">X-Awareness-Key enforcement</div></div>
              <span class="pill ${ov.health?.auth_enabled === true ? 'pill--ok' : 'pill--warn'}">${typeof ov.health?.auth_enabled === 'boolean' ? (ov.health.auth_enabled ? 'ENFORCED' : 'DEFAULT OFF') : 'UNKNOWN'}</span>
            </div>
            <div class="card--subtle row-between">
              <div><div style="font-weight:600;font-size:13px">Scientific posture</div><div class="muted" style="font-size:11px">HOLD / CONDITIONAL · DIAGNOSTIC_FLOAT_ONLY</div></div>
              <span class="pill pill--synthetic">NO PROOF</span>
            </div>
          </div>
        </article>
      </section>

      <section class="grid-12">
        <article class="card col-7">
          <div class="card-head">
            <div>
              <h3>${empirical ? 'Telemetry contour (state means)' : 'Artifact surface distribution'}</h3>
              <p>${empirical ? 'q_net and f_dress pipeline proxies across observed states' : 'Counts grouped under outputs/ in the active checkout'}</p>
            </div>
            <button class="btn btn--secondary btn--sm" type="button" data-jump="workbench">Open Signal Workbench</button>
          </div>
          ${contourCard}
        </article>

        <article class="card col-5">
          <div class="card-head">
            <div>
              <h3>Live feed</h3>
              <p>Recent orchestrator runs &amp; repository artifacts</p>
            </div>
            <button class="btn btn--ghost btn--sm" type="button" data-jump="agents">All runs</button>
          </div>
          <div class="stack-sm">
            ${feedItems.length ? feedItems.map((item) => `
              <button class="feed-row" type="button" ${item.action} style="width:100%;border:0;text-align:left;cursor:pointer;color:inherit">
                <span class="pill ${item.cls}" style="padding:2px 7px;font-size:10px">${esc(item.tag)}</span>
                <div style="min-width:0">
                  <div class="title">${esc(item.title)}</div>
                  <div class="meta">${esc(item.meta)}</div>
                </div>
                <span class="muted mono" style="font-size:10px">${esc(item.time)}</span>
              </button>`).join('') : '<div class="empty-state">No recent artifacts or runs recorded yet.</div>'}
          </div>
        </article>
      </section>

      <section class="card">
        <div class="card-head">
          <div>
            <h3>Interactive visualizer launchers</h3>
            <p>3D cortex, vortex field, Mapper, connectome, and volumetric views, shown in Brain Atlas</p>
          </div>
          <button class="btn btn--secondary btn--sm" type="button" data-jump="graph">Explore Concept Graph</button>
        </div>
        <div class="viz-grid">${visualizers}</div>
      </section>`;
  }

  function viewWorkbench() {
    const empirical = isEmpiricalAvailable();
    const real = state.overview?.command_center_status?.real_results || {};
    const tabBar = `
      <div class="row-between row-wrap">
        <div class="cc-seg" role="tablist" aria-label="Workbench mode">
          <button type="button" role="tab" data-wb-tab="synthetic" class="${state.workbenchTab === 'synthetic' ? 'active' : ''}">Synthetic Sandbox</button>
          <button type="button" role="tab" data-wb-tab="subjects" class="${state.workbenchTab === 'subjects' ? 'active' : ''}">Empirical Subjects</button>
          <button type="button" role="tab" data-wb-tab="quality" class="${state.workbenchTab === 'quality' ? 'active' : ''}">Data Quality</button>
        </div>
        <div class="row-wrap">
          <span class="pill pill--synthetic"><span class="pill-dot"></span>SYNTHETIC_ONLY · scientific_pass=false</span>
          <a class="btn btn--secondary btn--sm" href="/vortex-field" target="_blank" rel="noopener">Open Vortex Field</a>
        </div>
      </div>`;

    if (state.workbenchTab === 'subjects') {
      const rows = real.subject_summaries || [];
      if (!empirical || !rows.length) {
        return `<section class="stack-md">${tabBar}<div class="card"><div class="empty-state">No empirical subject summaries are mounted in this deployment. Mount <code>outputs/</code> read-only or switch to the <strong>Synthetic Sandbox</strong> tab.</div></div></section>`;
      }
      if (!state.selectedSubject) state.selectedSubject = rows[0].subject_id;
      const cur = rows.find((r) => r.subject_id === state.selectedSubject) || rows[0];
      return `
        <section class="stack-md">
          ${tabBar}
          <div class="subject-layout">
            <aside class="subject-list" aria-label="Empirical subjects">
              ${rows.map((r) => `
                <button class="subject-item ${r.subject_id === cur.subject_id ? 'active' : ''}" type="button" data-subject="${esc(r.subject_id)}">
                  <div>
                    <div class="mono" style="font-weight:600;font-size:12px">${esc(r.subject_id)}</div>
                    <div class="muted" style="font-size:11px">quality ${fmtSci(r.topology_quality_mean)} · ${esc(r.warning_count)} warn</div>
                  </div>
                  <span class="mono" style="color:var(--primary);font-size:11px">${esc(r.window_count)}</span>
                </button>`).join('')}
            </aside>
            <article class="card stack-md">
              <div class="row-between">
                <div><h3 style="margin:0;font-family:var(--font-display)">${esc(cur.subject_id)}</h3><p class="muted" style="margin:3px 0 0;font-size:12px">${esc(cur.window_count)} windows across ${esc((cur.states || []).length)} states</p></div>
                <span class="pill pill--info">EMPIRICAL TELEMETRY</span>
              </div>
              <div class="kpi-grid">
                <div class="kpi-cell"><span class="k">q_net proxy</span><span class="v">${fmtSci(cur.q_net_mean)}</span></div>
                <div class="kpi-cell"><span class="k">f_dress proxy</span><span class="v">${fmtSci(cur.f_dress_mean)}</span></div>
                <div class="kpi-cell"><span class="k">defect density</span><span class="v">${fmtSci(cur.defect_density_mean)}</span></div>
                <div class="kpi-cell"><span class="k">quality mean</span><span class="v">${fmtNum(cur.topology_quality_mean)}</span></div>
              </div>
              ${renderPhaseContourSvg(cur.states || [])}
            </article>
          </div>
        </section>`;
    }

    if (state.workbenchTab === 'quality') {
      const states = real.state_summaries || [];
      if (!empirical || !states.length) {
        return `<section class="stack-md">${tabBar}<div class="card"><div class="empty-state">No empirical data-quality telemetry available. Pipeline quality reports valid-triangle coverage with zero imputation once outputs are mounted.</div></div></section>`;
      }
      return `
        <section class="stack-md">
          ${tabBar}
          <article class="card stack-md">
            <div class="card-head"><div><h3>Mean topology quality by task</h3><p>Valid-triangle coverage from Level T artifacts (no imputation)</p></div><span class="pill pill--ok">NO IMPUTATION</span></div>
            ${states.map((s) => `
              <div class="dist-row">
                <span class="mono">${esc(s.task_label)}</span>
                <div class="dist-bar"><span style="width:${Math.max(0, Math.min(100, (s.topology_quality_mean || 0) * 100))}%"></span></div>
                <span class="mono">${fmtNum(s.topology_quality_mean, 2)}</span>
              </div>`).join('')}
          </article>
        </section>`;
    }

    if (!state.synth) {
      if (state.synthError) {
        return `<section class="stack-md">${tabBar}<div class="card"><div class="notice notice--err"><strong>Synthetic sandbox unavailable.</strong> ${esc(state.synthError)}<div style="margin-top:8px"><button class="btn btn--secondary btn--sm" type="button" id="btn-retry-synth">Retry</button></div></div></div></section>`;
      }
      if (!state.synthLoading) {
        loadSynth();
      }
      return `<section class="stack-md">${tabBar}<div class="card"><div class="empty-state">Generating synthetic sandbox waveforms…</div></div></section>`;
    }

    const p = state.synthParams;
    const px = state.synth.primary.proxies;
    return `
      <section class="stack-md">
        ${tabBar}
        <article class="card stack-md">
          <div class="control-grid">
            <div class="slider-field">
              <label for="s-freq"><span>Frequency</span><span class="mono">${p.frequency_hz.toFixed(1)} Hz</span></label>
              <input id="s-freq" type="range" min="1" max="45" step="0.5" value="${p.frequency_hz}" data-param="frequency_hz">
            </div>
            <div class="slider-field">
              <label for="s-coupling"><span>Coupling</span><span class="mono">${p.coupling.toFixed(2)}</span></label>
              <input id="s-coupling" type="range" min="0" max="1" step="0.05" value="${p.coupling}" data-param="coupling">
            </div>
            <div class="slider-field">
              <label for="s-noise"><span>Sensor noise</span><span class="mono">${p.noise.toFixed(2)}</span></label>
              <input id="s-noise" type="range" min="0" max="1" step="0.05" value="${p.noise}" data-param="noise">
            </div>
            <div class="slider-field">
              <label for="s-pert"><span>Perturbation</span><span class="mono">${p.perturbation.toFixed(2)}</span></label>
              <input id="s-pert" type="range" min="0" max="1" step="0.05" value="${p.perturbation}" data-param="perturbation">
            </div>
            <div class="slider-field">
              <label for="s-seed"><span>Seed</span><span class="mono">${p.seed}</span></label>
              <input id="s-seed" type="range" min="0" max="50" step="1" value="${p.seed}" data-param="seed">
            </div>
          </div>

          <div class="row-between row-wrap">
            <div class="row-wrap">
              <button class="chip ${p.compare_mode ? 'active' : ''}" type="button" id="btn-split-compare" aria-pressed="${p.compare_mode}">
                Split-Compare Baseline ${p.compare_mode ? 'ON' : 'OFF'}
              </button>
              <button class="btn btn--secondary btn--sm" type="button" id="btn-synth-play">${state.synthPlaying ? 'Pause' : 'Play'}</button>
              <button class="btn btn--secondary btn--sm" type="button" id="btn-inject-pulse">Inject Perturbation (0.75)</button>
              <button class="btn btn--secondary btn--sm" type="button" id="btn-synth-download">Download JSON</button>
              <button class="btn btn--ghost btn--sm" type="button" id="btn-reset-synth">Reset defaults</button>
            </div>
            <span class="mono muted" style="font-size:11px">params_sha256: ${esc(state.synth.params_sha256_prefix)}</span>
          </div>

          <div class="kpi-grid">
            <div class="kpi-cell"><span class="k">Betti-0 / 1 / 2 (proxy)</span><span class="v tabular">${px.betti_0_proxy} / ${px.betti_1_proxy} / ${px.betti_2_proxy}</span><span class="s">synthetic scatter counts</span></div>
            <div class="kpi-cell"><span class="k">Phase coherence r</span><span class="v tabular">${fmtNum(px.r_proxy)}</span><span class="s">mean resultant length</span></div>
            <div class="kpi-cell"><span class="k">q_net proxy</span><span class="v tabular">${fmtNum(px.q_net_proxy)}</span><span class="s">ring winding (synthetic)</span></div>
            <div class="kpi-cell"><span class="k">q_abs proxy</span><span class="v tabular">${fmtNum(px.q_abs_proxy)}</span><span class="s">abs ring winding (synthetic)</span></div>
          </div>
        </article>

        <div class="grid-12">
          <article class="card col-8">
            <div class="card-head">
              <div>
                <h3>8-Channel synthetic waveform stack</h3>
                <p>Primary trace (cobalt)${p.compare_mode ? ' vs. perturbed baseline overlay (terracotta dashed)' : ''} · shaded band marks injected perturbation</p>
              </div>
              <span class="pill pill--synthetic">SYNTHETIC</span>
            </div>
            <div class="chart-box" id="synth-waveform-box">${renderWaveformsSvg(state.synth.primary, state.synth.compare)}</div>
          </article>

          <article class="card col-4">
            <div class="card-head">
              <div>
                <h3>Persistence diagram</h3>
                <p>H₁ (cobalt) &amp; H₂ (amber) synthetic birth/death pairs</p>
              </div>
              <span class="pill pill--synthetic">PROXY</span>
            </div>
            <div class="chart-box" style="align-items:center">${renderPersistenceSvg(state.synth.primary.persistence_diagram)}</div>
          </article>
        </div>

        <div class="notice notice--warn">
          <strong>Synthetic watermark.</strong> ${esc(state.synth.disclaimer)}
        </div>
      </section>`;
  }

  function viewAgents() {
    const runs = state.overview?.recent_runs || [];
    const litHtml = state.litResults
      ? state.litResults.items.length
        ? state.litResults.items.map((item) => `
          <div class="card--subtle stack-sm">
            <div class="row-between">
              <strong style="font-size:13px">${esc(item.title || '(untitled)')}</strong>
              <span class="pill pill--info">${esc(state.litResults.source)}</span>
            </div>
            <div class="muted mono" style="font-size:11px">${esc(item.doi || item.pmid || item.url || '')}</div>
            ${item.card_draft ? `<pre style="margin:0;white-space:pre-wrap;font-size:11px;font-family:var(--font-mono)">${esc(item.card_draft)}</pre>` : ''}
          </div>`).join('')
        : '<div class="empty-state">No results returned.</div>'
      : '<div class="muted" style="font-size:12px">Run an explicit literature query to scout PubMed, bioRxiv, or medRxiv.</div>';

    const dsHtml = state.dsResults
      ? `<div class="stack-sm">
          <span class="pill pill--warn">CANDIDATES ONLY · execution_allowed = false</span>
          ${(state.dsResults.candidates || []).map((c) => `
            <div class="card--subtle">
              <strong class="mono" style="font-size:12px">${esc(c.dataset_id || c.name || JSON.stringify(c).slice(0, 80))}</strong>
              <div class="muted" style="font-size:11px">${esc(c.title || c.description || '')}</div>
            </div>`).join('') || '<div class="muted" style="font-size:12px">No dataset candidates found.</div>'}
        </div>`
      : '<div class="muted" style="font-size:12px">EEGDash search returns candidates for manual review only.</div>';

    return `
      <section class="stack-md">
        <article class="card row-between row-wrap">
          <div class="pipeline-ribbon">
            <div class="stage-chip"><code>01 SCOUT</code><span>Literature &amp; candidates</span></div>
            <span class="muted">→</span>
            <div class="stage-chip"><code>02 HYPOTHESIZE</code><span>Claim-gated drafts</span></div>
            <span class="muted">→</span>
            <div class="stage-chip"><code>03 SIMULATE</code><span>Dry-run orchestrator</span></div>
            <span class="muted">→</span>
            <div class="stage-chip"><code>04 VALIDATE</code><span>Offline audit checks</span></div>
          </div>
          <button class="btn btn--primary btn--sm" type="button" id="btn-run-dry">Run Dry-Run Orchestrator</button>
        </article>

        <div class="grid-12">
          <article class="card col-6 stack-md">
            <div class="card-head" style="margin-bottom:0">
              <div>
                <h3>Orchestrator runs</h3>
                <p>Inspect recent run directories and stream event logs (SSE)</p>
              </div>
              <span class="pill pill--info">${runs.length} ${runs.length === 1 ? 'run' : 'runs'}</span>
            </div>
            <div class="stack-sm">
              ${runs.length ? runs.map((r) => `
                <button class="feed-row" type="button" data-open-run="${esc(r.run_id)}" style="width:100%;border:0;text-align:left;cursor:pointer;color:inherit;${state.selectedRunId === r.run_id ? 'outline:1px solid var(--primary)' : ''}">
                  <span class="pill pill--info" style="font-size:10px">RUN</span>
                  <div style="min-width:0">
                    <div class="title mono">${esc(r.run_id)}</div>
                    <div class="meta">${esc(r.artifact_count)} files</div>
                  </div>
                  <span class="muted" style="font-size:11px">Inspect</span>
                </button>`).join('') : '<div class="empty-state">No orchestrator runs found yet. Click <strong>Run Dry-Run Orchestrator</strong> to create an offline dry-run.</div>'}
            </div>
            ${state.selectedRunId ? `
              <div class="card--subtle stack-sm">
                <div class="row-between">
                  <strong class="mono" style="font-size:12px">Run: ${esc(state.selectedRunId)}</strong>
                  <button class="btn btn--secondary btn--sm" type="button" id="btn-stream-run">Stream Event Log (SSE)</button>
                </div>
                <div class="row-wrap">
                  ${Object.keys(state.selectedRunArtifacts || {}).map((name) => `
                    <button class="chip" type="button" data-run-file="${esc(name)}">${esc(name)}</button>`).join('')}
                </div>
                ${state.runStreamText ? `<div class="output-log mono" style="font-size:11px">${esc(state.runStreamText)}</div>` : ''}
              </div>` : ''}
          </article>

          <article class="card col-6 stack-md">
            <div class="card-head" style="margin-bottom:0">
              <div>
                <h3>Awareness Studio RAG Copilot</h3>
                <p>Grounded retrieval across repository knowledge chunks (<code>POST /chat</code>)</p>
              </div>
              <span class="pill pill--ok">SSE READY</span>
            </div>
            <form id="chat-form" class="stack-sm">
              <div class="row-wrap">
                <select class="select" id="chat-mode" style="width:150px" aria-label="Answer mode">
                  ${['EXPLAIN', 'TEACH', 'ELABORATE', 'MATRIX', 'CARD', 'CANONICAL'].map((m) => `<option value="${m}" ${state.chatMode === m ? 'selected' : ''}>${m}</option>`).join('')}
                </select>
                <label class="row-wrap muted" style="font-size:12px;cursor:pointer">
                  <input type="checkbox" id="chat-stream" ${state.chatStream ? 'checked' : ''}> Stream SSE
                </label>
              </div>
              <textarea class="textarea" id="chat-question" placeholder="Ask about vedanā, gain/latch/loop framing, or repository evidence contracts…"></textarea>
              <div class="row-between">
                <span class="muted" style="font-size:11px">Requires an LLM key configured on the server for live completion.</span>
                <button class="btn btn--primary btn--sm" type="submit">Send query</button>
              </div>
            </form>
            ${state.chatOutput ? `
              <div class="output-log">${esc(state.chatOutput)}</div>
              ${state.chatSources.length ? `<div class="row-wrap">${state.chatSources.map((s) => `<span class="pill pill--info">${esc(s)}</span>`).join('')}</div>` : ''}` : ''}
          </article>
        </div>

        <div class="grid-12">
          <article class="card col-6 stack-md">
            <div class="card-head" style="margin-bottom:0">
              <div><h3>Literature scout</h3><p>Explicit query against PubMed, bioRxiv, or medRxiv</p></div>
            </div>
            <form id="lit-form" class="stack-sm">
              <div class="row-wrap">
                <input class="input" id="lit-query" style="flex:1;min-width:180px" placeholder="e.g. EEG phase winding meditation">
                <select class="select" id="lit-source" style="width:120px" aria-label="Literature source">
                  <option value="pubmed">PubMed</option>
                  <option value="biorxiv">bioRxiv</option>
                  <option value="medrxiv">medRxiv</option>
                </select>
              </div>
              <div class="row-between">
                <label class="muted row-wrap" style="font-size:12px;cursor:pointer"><input type="checkbox" id="lit-card"> Draft Evidence Cards</label>
                <button class="btn btn--secondary btn--sm" type="submit">Scout literature</button>
              </div>
            </form>
            <div class="stack-sm">${litHtml}</div>
          </article>

          <article class="card col-6 stack-md">
            <div class="card-head" style="margin-bottom:0">
              <div><h3>Dataset discovery</h3><p>Candidate-only EEGDash catalogue lookup (no downloads)</p></div>
            </div>
            <form id="ds-form" class="row-wrap">
              <input class="input" id="ds-query" style="flex:1;min-width:180px" placeholder="e.g. resting state propofol EEG">
              <button class="btn btn--secondary btn--sm" type="submit">Find candidates</button>
            </form>
            ${dsHtml}
          </article>
        </div>

        <article class="card stack-md">
          <div class="card-head" style="margin-bottom:0">
            <div>
              <h3>Integrations &amp; Tools</h3>
              <p>Read-only status from <code>/tools/list</code>, <code>/command-center/overview</code>, and dry-run sync</p>
            </div>
            <div class="row-wrap">
              <button class="btn btn--secondary btn--sm" type="button" id="btn-load-tools">Load Tools</button>
              <button class="btn btn--secondary btn--sm" type="button" id="btn-airtable-dry">Dry-Run Airtable Sync</button>
            </div>
          </div>
          ${(() => {
            const integ = deriveIntegrationStatus(state.overview);
            return `<div class="kpi-grid">
            <div class="kpi-cell">
              <span class="k">Airtable</span>
              <span class="v" style="font-size:16px">${esc(integ.airtable.status)}</span>
              <span class="s">${esc(integ.airtable.detail)}</span>
            </div>
            <div class="kpi-cell">
              <span class="k">Linear</span>
              <span class="v" style="font-size:16px">${esc(integ.linear.status)}</span>
              <span class="s">${esc(integ.linear.detail)}</span>
            </div>
            <div class="kpi-cell">
              <span class="k">Chat Tools</span>
              <span class="v" style="font-size:16px">${esc(integ.tools.status)}</span>
              <span class="s">${esc(integ.tools.detail)}</span>
            </div>
            <div class="kpi-cell">
              <span class="k">Loaded Tool Specs</span>
              <span class="v tabular">${state.toolsError ? 'UNAVAILABLE' : (state.toolsList ? (Array.isArray(state.toolsList.tools) ? state.toolsList.tools.length : 'UNKNOWN') : '—')}</span>
              <span class="s">via GET /tools/list</span>
            </div>
          </div>`;
          })()}
          ${state.toolsError ? `<div class="notice notice--err"><strong>Tool list unavailable.</strong> ${esc(state.toolsError)}</div>` : ''}
          ${!state.toolsError && state.toolsList ? `<div class="row-wrap">${(Array.isArray(state.toolsList.tools) ? state.toolsList.tools : []).map((t) => `<span class="pill pill--info" title="${esc(t.description || '')}">${esc(t.name)}</span>`).join('') || '<span class="muted" style="font-size:12px">No tools currently enabled.</span>'}</div>` : ''}
          ${state.airtableError ? `<div class="notice notice--err"><strong>Airtable dry-run unavailable.</strong> ${esc(state.airtableError)}</div>` : ''}
          ${!state.airtableError && state.airtableSyncResult ? `<div class="output-log mono" style="font-size:11px">${esc(JSON.stringify(state.airtableSyncResult, null, 2))}</div>` : ''}
        </article>
      </section>`;
  }

  function renderGraphSvg(graph) {
    const colors = {
      dataset: 'var(--primary)',
      report: 'var(--nt-accent)',
      artifact_group: '#38bdf8',
      payload: '#a78bfa',
      guardrail: 'var(--nt-success)',
    };
    const search = state.graphSearch.trim().toLowerCase();
    const filter = state.graphFilter;
    const match = (n) => (filter === 'all' || n.category === filter)
      && (!search || `${n.label} ${n.path || ''} ${n.category}`.toLowerCase().includes(search));
    const visibleIds = new Set(graph.nodes.filter(match).map((n) => n.id));
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    const W = graph.bounds.width, H = graph.bounds.height;
    const vw = W / state.graphZoom, vh = H / state.graphZoom;
    const vx = (W - vw) / 2 + state.graphPanX;
    const vy = (H - vh) / 2 + state.graphPanY;

    const edges = graph.edges.map((e) => {
      const a = byId.get(e.source), b = byId.get(e.target);
      if (!a || !b) return '';
      const dim = !visibleIds.has(a.id) || !visibleIds.has(b.id);
      return `<line class="graph-edge ${dim ? 'dimmed' : ''}" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="var(--outline-variant)" stroke-width="${e.kind === 'documents' ? 1.5 : 1}" stroke-dasharray="${e.kind === 'shares_dataset' ? '4 3' : ''}"/>`;
    }).join('');

    const nodes = graph.nodes.map((n) => {
      const active = state.selectedNodeId === n.id;
      const dim = !visibleIds.has(n.id);
      const r = n.category === 'guardrail' ? 11 : n.category === 'dataset' ? 9 : 7;
      const c = colors[n.category] || 'var(--primary)';
      return `
        <g class="graph-node ${dim ? 'dimmed' : ''}" data-node-id="${esc(n.id)}" tabindex="0" role="button" aria-label="${esc(n.label)} (${esc(n.category)})">
          <title>${esc(n.label)} (${esc(n.category)})${n.path ? ` — ${esc(n.path)}` : ''}</title>
          <circle cx="${n.x}" cy="${n.y}" r="${active ? r + 4 : r}" fill="${c}" fill-opacity="${active ? 1 : 0.88}" stroke="${active ? 'var(--on-surface)' : 'var(--surface-lowest)'}" stroke-width="${active ? 2.5 : 1.5}"/>
          <text x="${n.x}" y="${n.y + r + 11}" text-anchor="middle" fill="var(--on-surface)" font-size="9" font-family="var(--font-mono)">${esc(n.label.slice(0, active ? 32 : 24))}</text>
        </g>`;
    }).join('');

    return `<svg viewBox="${vx.toFixed(1)} ${vy.toFixed(1)} ${vw.toFixed(1)} ${vh.toFixed(1)}" role="img" aria-label="Repository concept and artifact graph">${edges}${nodes}</svg>`;
  }

  function viewGraph() {
    const reg = state.overview?.command_center_registry || {};
    const tabs = `
      <div class="cc-seg" role="tablist" aria-label="Registry and graph views">
        <button type="button" role="tab" data-reg-tab="graph" class="${state.registryTab === 'graph' ? 'active' : ''}">Concept Graph</button>
        <button type="button" role="tab" data-reg-tab="datasets" class="${state.registryTab === 'datasets' ? 'active' : ''}">Datasets</button>
        <button type="button" role="tab" data-reg-tab="artifacts" class="${state.registryTab === 'artifacts' ? 'active' : ''}">Artifacts</button>
        <button type="button" role="tab" data-reg-tab="commands" class="${state.registryTab === 'commands' ? 'active' : ''}">Commands</button>
        <button type="button" role="tab" data-reg-tab="guardrails" class="${state.registryTab === 'guardrails' ? 'active' : ''}">Guardrails</button>
      </div>`;

    if (state.registryTab === 'datasets') {
      const ds = reg.dataset_registry || [];
      return `<section class="stack-md">${tabs}<div class="table-wrap"><table><thead><tr><th>Accession</th><th>Run</th><th>Status</th><th>Windows</th><th>States</th><th>Evidence</th></tr></thead><tbody>${ds.length ? ds.map((d) => `<tr><td class="mono">${esc(d.accession)}</td><td>${esc(d.label)}</td><td><span class="pill pill--info">${esc(d.status)}</span></td><td class="mono">${esc(d.window_count)}</td><td class="mono">${esc((d.state_order || []).join(' → '))}</td><td>${esc(d.evidence_state)}</td></tr>`).join('') : '<tr><td colspan="6" class="muted">No empirical dataset runs mounted in this checkout.</td></tr>'}</tbody></table></div></section>`;
    }

    if (state.registryTab === 'artifacts') {
      const arts = reg.artifact_registry || [];
      return `<section class="stack-md">${tabs}<div class="table-wrap"><table><thead><tr><th>Artifact</th><th>Kind</th><th>Description</th><th>Access</th></tr></thead><tbody>${arts.length ? arts.map((a) => `<tr><td class="mono">${esc(a.name)}</td><td><span class="pill ${a.downloadable ? 'pill--ok' : 'pill--warn'}">${esc(a.kind)}</span></td><td class="muted">${esc(a.description)}</td><td>${a.downloadable ? `<a class="btn btn--secondary btn--sm" href="${esc(apiUrl('/command-center/artifacts/' + encodeURIComponent(a.id)))}">Download</a>` : '<span class="muted">API only</span>'}</td></tr>`).join('') : '<tr><td colspan="4" class="muted">No allowlisted empirical artifacts registered yet.</td></tr>'}</tbody></table></div></section>`;
    }

    if (state.registryTab === 'commands') {
      const cmds = reg.command_registry || [];
      return `<section class="stack-md">${tabs}<div class="stack-sm">${cmds.map((c) => `<div class="card row-between row-wrap"><div><strong>${esc(c.label)}</strong><div class="mono muted" style="font-size:11px">${esc(c.kind)} · execution_allowed=${esc(c.execution_allowed)}</div></div><code class="mono muted" style="font-size:12px">${esc(c.endpoint)}</code></div>`).join('')}</div></section>`;
    }

    if (state.registryTab === 'guardrails') {
      const g = reg.guardrails || {};
      const items = [
        ['pipeline_execution', g.pipeline_execution || 'blocked_from_ui', 'Dashboard actions cannot execute datasets or download raw cohorts.'],
        ['dataset_discovery', g.dataset_discovery || 'candidate_only', 'EEGDash lookups return candidates requiring manual audit.'],
        ['metric_interpretation', g.metric_interpretation || 'proxy_only', 'Q, Qabs, and f_dress are pipeline proxies—not clinical or physical proof.'],
        ['claim_scope', state.overview?.claim_scope || 'inventory_only', 'Artifact presence never implies scientific validity or consciousness claims.'],
      ];
      return `<section class="stack-md">${tabs}<div class="table-wrap"><table><thead><tr><th>Control</th><th>State</th><th>Operational Meaning</th></tr></thead><tbody>${items.map(([k, v, m]) => `<tr><td class="mono">${esc(k)}</td><td><span class="pill pill--warn">${esc(v)}</span></td><td>${esc(m)}</td></tr>`).join('')}</tbody></table></div></section>`;
    }

    if (!state.graph) {
      if (state.graphError) {
        return `<section class="stack-md">${tabs}<div class="card"><div class="notice notice--err"><strong>Concept graph unavailable.</strong> ${esc(state.graphError)}<div style="margin-top:8px"><button class="btn btn--secondary btn--sm" type="button" id="btn-retry-graph">Retry</button></div></div></div></section>`;
      }
      if (!state.graphLoading) {
        loadGraph();
      }
      return `<section class="stack-md">${tabs}<div class="card"><div class="empty-state">Building repository concept &amp; artifact graph…</div></div></section>`;
    }

    const selected = state.graph.nodes.find((n) => n.id === state.selectedNodeId) || null;
    const neighbors = selected
      ? state.graph.edges.filter((e) => e.source === selected.id || e.target === selected.id)
      : [];
    const filterButtons = [
      ['all', 'All'],
      ['dataset', 'Datasets'],
      ['report', 'Reports'],
      ['artifact_group', 'Groups'],
      ['payload', 'Payloads'],
      ['guardrail', 'Guardrails'],
    ];

    return `
      <section class="stack-md">
        ${tabs}
        <article class="card row-between row-wrap">
          <div class="row-wrap">
            <input class="input" id="graph-search" style="width:240px" placeholder="Filter nodes, datasets, paths…" value="${esc(state.graphSearch)}">
            ${filterButtons.map(([id, label]) => `<button class="chip ${state.graphFilter === id ? 'active' : ''}" type="button" data-gfilter="${id}">${label}</button>`).join('')}
          </div>
          <div class="row-wrap">
            <span class="mono muted" style="font-size:11px">${state.graph.counts.nodes} nodes · ${state.graph.counts.edges} edges</span>
            <button class="btn btn--secondary btn--sm" type="button" id="zoom-out" aria-label="Zoom out">−</button>
            <span class="mono" style="font-size:11px">${Math.round(state.graphZoom * 100)}%</span>
            <button class="btn btn--secondary btn--sm" type="button" id="zoom-in" aria-label="Zoom in">+</button>
            <button class="btn btn--ghost btn--sm" type="button" id="zoom-reset" aria-label="Reset pan and zoom">Reset</button>
          </div>
        </article>

        <div class="grid-12">
          <article class="card col-8" style="padding:12px">
            <div class="graph-stage">${renderGraphSvg(state.graph)}</div>
          </article>

          <article class="card col-4 stack-md">
            <div class="card-head" style="margin-bottom:0">
              <div><h3>Node inspector</h3><p>Repository-backed inventory metadata</p></div>
              <span class="pill pill--ok">NO INFERENCE</span>
            </div>
            ${selected ? `
              <div class="stack-sm">
                <span class="pill pill--info" style="align-self:flex-start">${esc(selected.category)}</span>
                <strong style="font-size:15px">${esc(selected.label)}</strong>
                ${selected.path ? `<code class="mono muted" style="font-size:11px;overflow-wrap:anywhere">${esc(selected.path)}</code>` : ''}
                <div class="card--subtle mono" style="font-size:11px;white-space:pre-wrap">${esc(JSON.stringify(selected.metadata || {}, null, 2))}</div>
                <div class="row-wrap">${(selected.safety_labels || []).map((s) => `<span class="pill pill--warn" style="font-size:10px">${esc(s)}</span>`).join('')}</div>
                ${selected.path ? `<button class="btn btn--primary btn--sm" type="button" data-preview-path="${esc(selected.path)}">Preview artifact file</button>` : ''}
                <div class="muted" style="font-size:12px">${neighbors.length} connected edges</div>
              </div>` : '<div class="empty-state">Select any node in the graph to inspect its metadata, safety labels, and file preview.</div>'}
          </article>
        </div>
      </section>`;
  }

  // ── Render & Event Binding ───────────────────────────────────────────────────

  function render() {
    if (renderedWorkspace !== state.workspace) {
      ++reqSeq.runFile;
      renderedWorkspace = state.workspace;
    }
    // Sync the shell (title, crumb, nav aria-current) before the
    // overview-null guard so navigating while the backend is down never
    // leaves the previous workspace claimed as current.
    const meta = VIEW_META[state.workspace] || VIEW_META.overview;
    $('#cc-crumb').textContent = meta.crumb;
    $('#cc-view-title').textContent = meta.title;
    $$('[data-workspace]').forEach((btn) => {
      const active = btn.dataset.workspace === state.workspace;
      btn.classList.toggle('active', active);
      if (active) btn.setAttribute('aria-current', 'page');
      else btn.removeAttribute('aria-current');
    });
    if (!state.overview && !['spatial', 'research-workflow', 'atlas'].includes(state.workspace)) {
      if (workflowCleanup) {
        workflowCleanup();
        workflowCleanup = null;
      }
      if (spatialCleanup) {
        spatialCleanup();
        spatialCleanup = null;
      }
      $('#cc-root').innerHTML = `
        <div class="card">
          <div class="notice notice--err">
            <strong>Could not reach Command Centre API.</strong> ${esc(state.overviewError || 'Backend unavailable. Check the backend connection to load this workspace.')}
            <div style="margin-top:8px">Check the <em>Backend URL</em> setting or confirm <code>uvicorn awareness_studio.web.app:app</code> is running.</div>
          </div>
        </div>`;
      syncHash();
      return;
    }

    let html;
    switch (state.workspace) {
      case 'spatial': html = '<div id="spatial-command-root"></div>'; break;
      case 'research-workflow': html = '<div id="research-workflow-root"></div>'; break;
      case 'workbench': html = viewWorkbench(); break;
      case 'agents': html = viewAgents(); break;
      case 'graph': html = viewGraph(); break;
      case 'atlas': html = viewAtlas(); break;
      default: html = viewOverview(); break;
    }
    if (workflowCleanup) {
      workflowCleanup();
      workflowCleanup = null;
    }
    if (spatialCleanup) {
      spatialCleanup();
      spatialCleanup = null;
    }
    $('#cc-root').innerHTML = html;
    if (state.workspace === 'spatial') {
      const root = $('#spatial-command-root');
      if (window.NTSSpatialCommand) {
        spatialCleanup = window.NTSSpatialCommand.mount(root, {
          fetchJson, apiUrl, navigate: workspace => { state.workspace = workspace; render(); },
        });
      } else root.textContent = 'Spatial deck unavailable. Reload the page.';
    }
    if (state.workspace === 'research-workflow') {
      const root = $('#research-workflow-root');
      if (window.NTSResearchWorkflowView) {
        workflowCleanup = window.NTSResearchWorkflowView.mount(root, { fetchJson });
      } else {
        root.textContent = 'Research workflow view unavailable. Reload the page.';
      }
    }
    syncHash();
    bindViewEvents();
  }

  function bindViewEvents() {
    $$('[data-viz]').forEach((el) => el.addEventListener('click', () => {
      state.vizId = el.dataset.viz;
      state.vizForce = '';
      render();
    }));

    $$('[data-viz-force]').forEach((el) => el.addEventListener('click', () => {
      state.vizForce = el.dataset.vizForce;
      render();
    }));

    $$('[data-jump]').forEach((el) => el.addEventListener('click', () => {
      state.workspace = el.dataset.jump;
      render();
    }));

    $$('[data-preview-path]').forEach((el) => el.addEventListener('click', () => {
      openArtifactPreview(el.dataset.previewPath);
    }));

    $$('[data-wb-tab]').forEach((el) => el.addEventListener('click', () => {
      state.workbenchTab = el.dataset.wbTab;
      render();
    }));

    $$('[data-reg-tab]').forEach((el) => el.addEventListener('click', () => {
      state.registryTab = el.dataset.regTab;
      render();
    }));

    $$('[data-subject]').forEach((el) => el.addEventListener('click', () => {
      state.selectedSubject = el.dataset.subject;
      render();
    }));

    $$('[data-param]').forEach((input) => input.addEventListener('input', (e) => {
      const key = e.target.dataset.param;
      state.synthParams[key] = key === 'seed' ? parseInt(e.target.value, 10) : parseFloat(e.target.value);
      const labelSpan = e.target.parentElement?.querySelector('label span:last-child');
      if (labelSpan) {
        labelSpan.textContent = key === 'frequency_hz'
          ? `${state.synthParams[key].toFixed(1)} Hz`
          : (key === 'seed' ? String(state.synthParams[key]) : state.synthParams[key].toFixed(2));
      }
      scheduleSynth();
    }));

    $('#btn-split-compare')?.addEventListener('click', () => {
      state.synthParams.compare_mode = !state.synthParams.compare_mode;
      loadSynth();
    });

    $('#btn-inject-pulse')?.addEventListener('click', () => {
      state.synthParams.perturbation = 0.75;
      loadSynth();
    });

    $('#btn-reset-synth')?.addEventListener('click', () => {
      stopSynthPlay();
      state.synthPhaseOffset = 0;
      state.synthParams = { frequency_hz: 10.0, coupling: 0.65, noise: 0.15, perturbation: 0.0, seed: 0, compare_mode: false };
      loadSynth();
    });

    $('#btn-synth-play')?.addEventListener('click', () => {
      if (state.synthPlaying) {
        stopSynthPlay();
      } else {
        const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        if (reduced) {
          toast('Playback disabled due to prefers-reduced-motion');
          return;
        }
        state.synthPlaying = true;
        synthPlayTimer = setInterval(() => {
          if (state.workspace !== 'workbench' || !state.synth) return;
          state.synthPhaseOffset = (state.synthPhaseOffset + 2) % state.synth.primary.n_samples;
          const box = $('#synth-waveform-box');
          if (box) box.innerHTML = renderWaveformsSvg(state.synth.primary, state.synth.compare);
        }, 90);
      }
      const btn = $('#btn-synth-play');
      if (btn) btn.textContent = state.synthPlaying ? 'Pause' : 'Play';
    });

    $('#btn-synth-download')?.addEventListener('click', () => {
      if (!state.synth) return;
      const blob = new Blob([JSON.stringify(state.synth, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `nts_synthetic_workbench_${state.synth.params_sha256_prefix || 'unknown'}.json`;
      a.click();
      URL.revokeObjectURL(url);
      toast('Downloaded synthetic workbench JSON');
    });

    $('#btn-retry-synth')?.addEventListener('click', () => loadSynth());
    $('#btn-retry-graph')?.addEventListener('click', () => loadGraph());

    $$('[data-open-run]').forEach((el) => el.addEventListener('click', async () => {
      const runId = el.dataset.openRun;
      const current = beginRequest('run');
      ++reqSeq.runFile;
      ++reqSeq.runStream;
      state.workspace = 'agents';
      state.selectedRunId = runId;
      state.selectedRunArtifacts = null;
      state.runStreamText = '';
      try {
        const data = await fetchJson(`/cmd/runs/${encodeURIComponent(runId)}/artifacts`);
        if (!current() || state.selectedRunId !== runId) return;
        state.selectedRunArtifacts = data.artifacts || {};
      } catch (err) {
        if (!current() || state.selectedRunId !== runId) return;
        toast(`Could not inspect run: ${err.message}`);
        state.selectedRunArtifacts = {};
      }
      render();
    }));

    $$('[data-run-file]').forEach((el) => el.addEventListener('click', async () => {
      const fname = el.dataset.runFile;
      const runId = state.selectedRunId;
      const current = beginRequest('runFile');
      ++reqSeq.preview;
      try {
        const data = await fetchJson(`/cmd/runs/${encodeURIComponent(runId)}/file/${encodeURIComponent(fname)}`);
        if (!current() || state.selectedRunId !== runId) return;
        $('#preview-title').textContent = `${runId}/${fname}`;
        $('#preview-body').textContent = data.content || '(empty)';
        $('#preview-dialog').showModal();
      } catch (err) {
        if (!current() || state.selectedRunId !== runId) return;
        toast(`Could not open run artifact: ${err.message}`);
      }
    }));

    $('#btn-stream-run')?.addEventListener('click', async () => {
      const runId = state.selectedRunId;
      const current = beginRequest('runStream');
      state.runStreamText = 'Connecting to SSE stream…\n';
      render();
      try {
        const resp = await fetch(apiUrl(`/cmd/orchestrate/stream?run_id=${encodeURIComponent(runId)}`), {
          redirect: 'error',
          headers: authHeaders(),
        });
        const text = await resp.text();
        if (!current() || state.selectedRunId !== runId) return;
        state.runStreamText = text;
      } catch (err) {
        if (!current() || state.selectedRunId !== runId) return;
        state.runStreamText = `Stream error: ${err.message}`;
      }
      render();
    });

    $('#btn-run-dry')?.addEventListener('click', async () => {
      const current = beginRequest('dryRun');
      try {
        const res = await fetchJson('/cmd/orchestrate?dry_run=true', { method: 'POST' });
        if (!current()) return;
        toast(`Dry-run completed: ${res.run_id || 'ok'}`);
        await loadOverview();
      } catch (err) {
        if (!current()) return;
        toast(`Dry-run blocked: ${err.message}`);
      }
    });

    $('#chat-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const question = ($('#chat-question')?.value || '').trim();
      if (!question) return;
      const current = beginRequest('chat');
      state.chatMode = $('#chat-mode').value;
      state.chatStream = $('#chat-stream').checked;
      state.chatOutput = 'Querying Awareness Studio…';
      state.chatSources = [];
      render();
      try {
        if (state.chatStream) {
          const resp = await fetch(apiUrl('/chat'), {
            method: 'POST',
          redirect: 'error',
            headers: { 'Content-Type': 'application/json', ...authHeaders() },
            body: JSON.stringify({ question, mode: state.chatMode, stream: true }),
          });
          if (!resp.ok) throw new Error(`${resp.status}: ${await resp.text()}`);
          const raw = await resp.text();
          if (!current()) return;
          let text = '';
          let sources = [];
          for (const line of raw.split('\n')) {
            if (!line.startsWith('data: ')) continue;
            const payload = line.slice(6).trim();
            if (payload === '[DONE]') break;
            try {
              const obj = JSON.parse(payload);
              if (obj.token) text += obj.token;
              if (obj.meta?.sources_used) sources = obj.meta.sources_used;
            } catch { /* ignore */ }
          }
          state.chatOutput = text || '(no tokens returned)';
          state.chatSources = sources;
        } else {
          const res = await fetchJson('/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question, mode: state.chatMode, stream: false }),
          });
          if (!current()) return;
          state.chatOutput = res.answer || '';
          state.chatSources = res.sources_used || [];
        }
      } catch (err) {
        if (!current()) return;
        state.chatOutput = `Chat backend unavailable (configure LLM key on server): ${err.message}`;
      }
      render();
    });

    $('#lit-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const query = ($('#lit-query')?.value || '').trim();
      if (!query) return;
      const current = beginRequest('lit');
      try {
        const data = await fetchJson('/literature/search', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            query,
            source: $('#lit-source').value,
            max_results: 5,
            as_card: $('#lit-card').checked,
          }),
        });
        if (!current()) return;
        state.litResults = data;
        render();
      } catch (err) {
        if (!current()) return;
        toast(`Literature scout failed: ${err.message}`);
      }
    });

    $('#ds-form')?.addEventListener('submit', async (e) => {
      e.preventDefault();
      const query = ($('#ds-query')?.value || '').trim();
      if (!query) return;
      const current = beginRequest('datasets');
      try {
        const data = await fetchJson('/datasets/search', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ query, max_results: 8 }),
        });
        if (!current()) return;
        state.dsResults = data;
        render();
      } catch (err) {
        if (!current()) return;
        toast(`Dataset search unavailable: ${err.message}`);
      }
    });

    $('#graph-search')?.addEventListener('input', (e) => {
      state.graphSearch = e.target.value;
      const stage = $('.graph-stage');
      if (stage && state.graph) {
        stage.innerHTML = renderGraphSvg(state.graph);
        bindGraphNodes();
      }
    });

    $$('[data-gfilter]').forEach((el) => el.addEventListener('click', () => {
      state.graphFilter = el.dataset.gfilter;
      render();
    }));

    $('#btn-load-tools')?.addEventListener('click', async () => {
      const seq = ++reqSeq.tools;
      state.toolsError = null;
      try {
        const data = await fetchJson('/tools/list');
        if (seq !== reqSeq.tools) return;
        state.toolsList = data;
        state.toolsError = null;
        render();
      } catch (err) {
        if (seq !== reqSeq.tools) return;
        state.toolsList = null;
        state.toolsError = err.message;
        toast(`Could not load tools: ${err.message}`);
        render();
      }
    });

    $('#btn-airtable-dry')?.addEventListener('click', async () => {
      const seq = ++reqSeq.airtable;
      state.airtableError = null;
      try {
        const data = await fetchJson('/airtable/sync/runs?allow_write=false', { method: 'POST' });
        if (seq !== reqSeq.airtable) return;
        state.airtableSyncResult = data;
        state.airtableError = null;
        toast('Airtable dry-run completed');
        render();
      } catch (err) {
        if (seq !== reqSeq.airtable) return;
        state.airtableSyncResult = null;
        state.airtableError = err.message;
        toast(`Airtable dry-run failed: ${err.message}`);
        render();
      }
    });

    $('#zoom-in')?.addEventListener('click', () => {
      state.graphZoom = Math.min(2.4, Number((state.graphZoom + 0.2).toFixed(2)));
      render();
    });

    $('#zoom-out')?.addEventListener('click', () => {
      state.graphZoom = Math.max(0.7, Number((state.graphZoom - 0.2).toFixed(2)));
      render();
    });

    $('#zoom-reset')?.addEventListener('click', () => {
      state.graphZoom = 1;
      state.graphPanX = 0;
      state.graphPanY = 0;
      render();
    });

    bindGraphPanWheel();
    bindGraphNodes();
  }

  function stopSynthPlay() {
    state.synthPlaying = false;
    if (synthPlayTimer) {
      clearInterval(synthPlayTimer);
      synthPlayTimer = null;
    }
  }

  function bindGraphPanWheel() {
    const svg = $('.graph-stage svg');
    if (!svg || !state.graph) return;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    svg.addEventListener('pointerdown', (e) => {
      if (e.target.closest?.('.graph-node')) return;
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
      svg.classList.add('dragging');
      svg.setPointerCapture?.(e.pointerId);
    });
    svg.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      const rect = svg.getBoundingClientRect();
      const scaleX = (state.graph.bounds.width / state.graphZoom) / Math.max(rect.width, 1);
      const scaleY = (state.graph.bounds.height / state.graphZoom) / Math.max(rect.height, 1);
      state.graphPanX -= (e.clientX - lastX) * scaleX;
      state.graphPanY -= (e.clientY - lastY) * scaleY;
      lastX = e.clientX;
      lastY = e.clientY;
      const W = state.graph.bounds.width, H = state.graph.bounds.height;
      const vw = W / state.graphZoom, vh = H / state.graphZoom;
      svg.setAttribute('viewBox', `${((W - vw) / 2 + state.graphPanX).toFixed(1)} ${((H - vh) / 2 + state.graphPanY).toFixed(1)} ${vw.toFixed(1)} ${vh.toFixed(1)}`);
    });
    const endDrag = () => {
      dragging = false;
      svg.classList.remove('dragging');
    };
    svg.addEventListener('pointerup', endDrag);
    svg.addEventListener('pointercancel', endDrag);
    svg.addEventListener('wheel', (e) => {
      e.preventDefault();
      const delta = e.deltaY < 0 ? 0.15 : -0.15;
      state.graphZoom = Math.max(0.7, Math.min(2.4, Number((state.graphZoom + delta).toFixed(2))));
      const W = state.graph.bounds.width, H = state.graph.bounds.height;
      const vw = W / state.graphZoom, vh = H / state.graphZoom;
      svg.setAttribute('viewBox', `${((W - vw) / 2 + state.graphPanX).toFixed(1)} ${((H - vh) / 2 + state.graphPanY).toFixed(1)} ${vw.toFixed(1)} ${vh.toFixed(1)}`);
    }, { passive: false });
  }

  function paletteItems() {
    const items = [
      { label: 'Overview', group: 'Workspace', keywords: 'overview home hub kpi telemetry', run: () => { state.workspace = 'overview'; render(); } },
      { label: 'Spatial Deck', group: 'Workspace', keywords: '3d spatial cockpit workflow orbit command', run: () => { state.workspace = 'spatial'; render(); } },
      { label: 'Research Workflow', group: 'Workspace', keywords: 'research integration pipeline eeg hcp provenance', run: () => { state.workspace = 'research-workflow'; render(); } },
      { label: 'Brain Atlas', group: 'Workspace', keywords: 'atlas brain viewer 3d holo cortex mapper bold fmri', run: () => { state.workspace = 'atlas'; render(); } },
      { label: 'Signal & Topology Sandbox', group: 'Workspace', keywords: 'workbench signal topology sandbox sim synthetic', run: () => { state.workspace = 'workbench'; render(); } },
      { label: 'Runs, Agents & Copilot', group: 'Workspace', keywords: 'agents runs copilot tools airtable linear orchestrator', run: () => { state.workspace = 'agents'; render(); } },
      { label: 'Registry & Concept Graph', group: 'Workspace', keywords: 'graph registry datasets artifacts commands guardrails', run: () => { state.workspace = 'graph'; render(); } },
      { label: 'Toggle Dark / Ivory Theme', group: 'Action', keywords: 'theme dark light ivory appearance', run: () => switchTheme(currentTheme() === 'dark' ? 'light' : 'dark') },
      { label: 'Toggle Focus Mode', group: 'Action', keywords: 'focus sidebar fullscreen', run: () => $('#cc-shell')?.classList.toggle('focus-mode') },
      { label: 'Refresh Live State', group: 'Action', keywords: 'refresh reload sync overview', run: () => loadOverview() },
      { label: 'Export JSON Snapshot', group: 'Action', keywords: 'export snapshot download json', run: () => $('#btn-snapshot')?.click() },
      { label: 'Run Dry-Run Orchestrator', group: 'Action', keywords: 'orchestrate dry run simulate', run: async () => {
        const current = beginRequest('dryRun');
        try {
          const res = await fetchJson('/cmd/orchestrate?dry_run=true', { method: 'POST' });
          if (!current()) return;
          toast(`Dry-run completed: ${res.run_id || 'ok'}`);
          await loadOverview();
        } catch (err) { if (current()) toast(`Dry-run blocked: ${err.message}`); }
      } },
    ];
    for (const v of atlasViews()) {
      items.push({ label: v.label, group: 'Brain Viewer', keywords: `atlas ${v.id || ''} ${v.description || ''}`, run: () => { state.workspace = 'atlas'; state.vizId = v.id; state.vizForce = ''; render(); } });
    }
    for (const r of (state.overview?.research_ops?.simulations || []).slice(0, 20)) {
      items.push({ label: r.title, group: 'Report', keywords: `report sim ${r.path || ''}`, run: () => openArtifactPreview(r.path) });
    }
    return items;
  }

  let paletteClosedAt = 0;

  function closePalette() {
    const dlg = $('#palette-dialog');
    const inp = $('#palette-input');
    if (inp) {
      inp.blur();
      inp.value = '';
    }
    paletteClosedAt = Date.now();
    if (dlg?.open) dlg.close();
  }

  function renderPaletteList() {
    const query = ($('#palette-input')?.value || '').trim().toLowerCase();
    const list = paletteItems().filter((item) => !query || `${item.label} ${item.group} ${item.keywords || ''}`.toLowerCase().includes(query));
    if (state.paletteIndex >= list.length) state.paletteIndex = 0;
    const container = $('#palette-list');
    if (!container) return list;
    container.innerHTML = list.length
      ? list.map((item, i) => `
        <button class="palette-item ${i === state.paletteIndex ? 'active' : ''}" type="button" role="option" data-pal-idx="${i}">
          <span class="p-label">${esc(item.label)}</span>
          <span class="pill" style="font-size:10px">${esc(item.group)}</span>
        </button>`).join('')
      : '<div class="empty-state">No matching commands.</div>';
    $$('[data-pal-idx]', container).forEach((btn) => btn.addEventListener('click', () => {
      const idx = parseInt(btn.dataset.palIdx, 10);
      closePalette();
      list[idx]?.run();
    }));
    return list;
  }

  function openPalette() {
    if (Date.now() - paletteClosedAt < 180) return;
    const dlg = $('#palette-dialog');
    if (!dlg) return;
    state.paletteIndex = 0;
    if (!dlg.open) dlg.showModal();
    const inp = $('#palette-input');
    if (inp) { inp.value = ''; inp.focus(); }
    renderPaletteList();
  }

  function bindGraphNodes() {
    $$('[data-node-id]').forEach((node) => {
      const select = () => {
        state.selectedNodeId = node.dataset.nodeId;
        render();
      };
      node.addEventListener('click', select);
      node.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          select();
        }
      });
    });
  }

  // ── Global Shell Controls ────────────────────────────────────────────────────

  applyTheme(localStorage.getItem(STORAGE_THEME) || 'dark');
  applyDensity(localStorage.getItem(STORAGE_DENSITY) || 'comfortable');

  $$('[data-workspace]').forEach((btn) => btn.addEventListener('click', () => {
    state.workspace = btn.dataset.workspace;
    $('#cc-shell').classList.remove('drawer-open');
    render();
  }));

  // Live postMessage sync updates embedded viewers without reloading; keep theme persisted.
  function switchTheme(theme) {
    applyTheme(theme);
  }
  $('#theme-dark')?.addEventListener('click', () => switchTheme('dark'));
  $('#theme-light')?.addEventListener('click', () => switchTheme('light'));

  $('#btn-palette')?.addEventListener('click', openPalette);
  $('#palette-input')?.addEventListener('input', () => { state.paletteIndex = 0; renderPaletteList(); });
  $('#palette-input')?.addEventListener('keydown', (e) => {
    const list = renderPaletteList();
    if (!list.length) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      state.paletteIndex = (state.paletteIndex + 1) % list.length;
      renderPaletteList();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      state.paletteIndex = (state.paletteIndex - 1 + list.length) % list.length;
      renderPaletteList();
    } else if (e.key === 'Enter') {
      e.preventDefault();
      e.stopPropagation();
      const chosen = list[state.paletteIndex];
      closePalette();
      chosen?.run();
    }
  });
  window.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      openPalette();
    }
  });

  window.addEventListener('hashchange', () => {
    if (applyHash()) render();
  });
  $('#density-compact')?.addEventListener('click', () => applyDensity('compact'));
  $('#density-comfortable')?.addEventListener('click', () => applyDensity('comfortable'));

  $('#btn-focus')?.addEventListener('click', () => {
    $('#cc-shell').classList.toggle('focus-mode');
  });

  $('#btn-menu')?.addEventListener('click', () => {
    $('#cc-shell').classList.toggle('drawer-open');
  });

  $('#btn-refresh')?.addEventListener('click', () => {
    toast('Refreshing live backend state…');
    loadOverview();
  });

  $('#btn-snapshot')?.addEventListener('click', () => {
    if (!state.overview) return;
    const blob = new Blob([JSON.stringify(state.overview, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `nts_command_centre_snapshot_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast('Exported overview snapshot JSON');
  });

  function openBackendDialog() {
    $('#backend-url-input').value = state.baseUrl;
    $('#api-key-input').value = authHeaders()['X-Awareness-Key'] || '';
    $('#backend-dialog').showModal();
  }

  $('#backend-url-input')?.addEventListener('input', () => { $('#api-key-input').value = ''; });

  $('#btn-backend-url')?.addEventListener('click', openBackendDialog);
  $('#btn-backend-open')?.addEventListener('click', openBackendDialog);

  $('#backend-reset')?.addEventListener('click', () => {
    resetBackendState();
    state.baseUrl = '';
    try { localStorage.removeItem(STORAGE_BASE_URL); } catch { /* ignore */ }
    sessionStorage.removeItem(SESSION_API_KEY);
    sessionStorage.removeItem(SESSION_KEY_ORIGIN);
    syncAtlasLink();
    render();
    $('#backend-dialog').close();
    toast('Switched to same-origin backend');
    loadOverview();
  });

  $('#backend-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    let raw;
    try { raw = normalizeBackendUrl($('#backend-url-input').value); }
    catch (err) { toast(`Invalid URL: ${err.message}`); return; }
    const key = ($('#api-key-input').value || '').trim();
    const previousKey = sessionStorage.getItem(SESSION_API_KEY) || '';
    const previousOrigin = sessionStorage.getItem(SESSION_KEY_ORIGIN) || '';
    const nextOrigin = key ? backendOrigin(raw) : '';
    if (raw !== state.baseUrl || key !== previousKey || nextOrigin !== previousOrigin) resetBackendState();
    state.baseUrl = raw;
    syncAtlasLink();
    try { localStorage.setItem(STORAGE_BASE_URL, raw); } catch { /* ignore */ }
    if (key) {
      sessionStorage.setItem(SESSION_API_KEY, key);
      sessionStorage.setItem(SESSION_KEY_ORIGIN, nextOrigin);
    } else {
      sessionStorage.removeItem(SESSION_API_KEY);
      sessionStorage.removeItem(SESSION_KEY_ORIGIN);
    }
    render();
    $('#backend-dialog').close();
    toast('Saved backend connection');
    loadOverview();
  });

  $$('[data-close-dialog]').forEach((btn) => btn.addEventListener('click', () => {
    const dlg = document.getElementById(btn.dataset.closeDialog);
    if (dlg) dlg.close();
  }));

  syncAtlasLink();
  applyHash();
  loadOverview();
})();

