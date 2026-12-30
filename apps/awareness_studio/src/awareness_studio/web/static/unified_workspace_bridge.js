(function (globalScope) {
  "use strict";

  const STANDING = "HOLD / CONDITIONAL";
  const SCIENTIFIC_PASS = false;
  const ASANKHATA_FIREWALL_INTACT = true;
  const DIAGNOSTIC_FLOAT_ONLY = true;
  const DEFAULT_MAX_POLL_CYCLES = 20;
  const DEFAULT_POLL_INTERVAL_MS = 15000;

  const SOURCE_STATES = Object.freeze({
    ARTIFACT_BACKED: "ARTIFACT_BACKED",
    FIXTURE: "FIXTURE",
    UNAVAILABLE: "UNAVAILABLE",
    UNKNOWN: "UNKNOWN",
  });

  const UNAVAILABLE_MODES = new Set(["unavailable", "offline", "error", "none"]);
  const FIXTURE_MODES = new Set(["mock", "synthetic", "fixture", "synthetic_only", "demo"]);

  const READ_ONLY_ENDPOINTS = Object.freeze({
    ready: "/ready",
    overview: "/command-center/overview",
    workbench: "/command-center/workbench/synthetic",
    registry: "/command-center/registry",
    graph: "/research-ops/graph",
    tools: "/tools/list",
  });

  function isPlainObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function classifySourceState(endpointResults) {
    const readyRes = endpointResults && endpointResults.ready ? endpointResults.ready : { ok: false };
    const overviewRes = endpointResults && endpointResults.overview ? endpointResults.overview : { ok: false };
    if (!readyRes.ok || !overviewRes.ok) {
      return SOURCE_STATES.UNAVAILABLE;
    }
    const readyData = readyRes.data;
    const overviewData = overviewRes.data;
    if (!isPlainObject(readyData) || readyData.ready !== true || !isPlainObject(overviewData)) {
      return SOURCE_STATES.UNAVAILABLE;
    }
    const rawMode = overviewData.data_mode;
    const mode = typeof rawMode === "string" ? rawMode.trim().toLowerCase() : "";

    if (UNAVAILABLE_MODES.has(mode)) {
      return SOURCE_STATES.UNAVAILABLE;
    }
    if (
      FIXTURE_MODES.has(mode) ||
      overviewData.synthetic_only === true ||
      overviewData.fixture === true ||
      overviewData.is_synthetic === true
    ) {
      return SOURCE_STATES.FIXTURE;
    }
    if (mode === "artifact_backed") {
      // Static/saved backend artifacts only — never implies live EEG streaming.
      return SOURCE_STATES.ARTIFACT_BACKED;
    }
    // Missing, empty, non-string, or unrecognized data_mode must fail closed to UNKNOWN.
    return SOURCE_STATES.UNKNOWN;
  }

  function formatCount(value) {
    return typeof value === "number" && Number.isFinite(value) ? String(value) : "—";
  }

  function extractRealCounts(endpointResults) {
    const overview =
      endpointResults && endpointResults.overview && endpointResults.overview.ok && isPlainObject(endpointResults.overview.data)
        ? endpointResults.overview.data
        : null;
    const tools =
      endpointResults && endpointResults.tools && endpointResults.tools.ok && isPlainObject(endpointResults.tools.data)
        ? endpointResults.tools.data
        : null;
    const graph =
      endpointResults && endpointResults.graph && endpointResults.graph.ok && isPlainObject(endpointResults.graph.data)
        ? endpointResults.graph.data
        : null;

    const toolList = tools && Array.isArray(tools.tools) ? tools.tools.length : null;
    const graphNodes =
      graph && Array.isArray(graph.nodes)
        ? graph.nodes.length
        : graph && isPlainObject(graph.counts) && typeof graph.counts.nodes === "number"
          ? graph.counts.nodes
          : null;
    const overviewRuns =
      overview && Array.isArray(overview.recent_runs)
        ? overview.recent_runs.length
        : overview && typeof overview.run_count === "number"
          ? overview.run_count
          : null;

    return {
      tools: formatCount(toolList),
      graphNodes: formatCount(graphNodes),
      runs: formatCount(overviewRuns),
    };
  }

  function createWorkspaceBridge(options) {
    const opts = options || {};
    const fetchImpl = opts.fetchImpl || (typeof fetch === "function" ? fetch.bind(globalScope) : null);
    const baseUrl = typeof opts.baseUrl === "string" ? opts.baseUrl.replace(/\/+$/, "") : "";
    const maxCycles =
      typeof opts.maxCycles === "number" && Number.isInteger(opts.maxCycles) && opts.maxCycles > 0
        ? opts.maxCycles
        : DEFAULT_MAX_POLL_CYCLES;
    const pollIntervalMs =
      typeof opts.pollIntervalMs === "number" && Number.isFinite(opts.pollIntervalMs) && opts.pollIntervalMs >= 100
        ? opts.pollIntervalMs
        : DEFAULT_POLL_INTERVAL_MS;
    const setIntervalImpl = opts.setIntervalImpl || (typeof setInterval === "function" ? setInterval : null);
    const clearIntervalImpl = opts.clearIntervalImpl || (typeof clearInterval === "function" ? clearInterval : null);
    const isHidden =
      typeof opts.isHidden === "function"
        ? opts.isHidden
        : function () {
            return typeof document !== "undefined" && document.hidden === true;
          };
    const onStateChange = typeof opts.onStateChange === "function" ? opts.onStateChange : null;

    let activeController = null;
    let timerId = null;
    let cycleCount = 0;
    let polling = false;
    let lastState = {
      standing: STANDING,
      scientific_pass: SCIENTIFIC_PASS,
      asankhata_firewall_intact: ASANKHATA_FIREWALL_INTACT,
      diagnostic_float_only: DIAGNOSTIC_FLOAT_ONLY,
      sourceState: SOURCE_STATES.UNAVAILABLE,
      cycleCount: 0,
      maxCycles: maxCycles,
      polling: false,
      abortedCount: 0,
      endpoints: {},
      counts: { tools: "—", graphNodes: "—", runs: "—" },
      errors: {},
      updatedAt: null,
    };

    function emitState(next) {
      lastState = next;
      if (onStateChange) {
        onStateChange(next);
      }
      return next;
    }

    async function fetchOne(key, path, signal) {
      if (!fetchImpl) {
        return { ok: false, status: 0, error: "fetch_unavailable", data: null };
      }
      const url = baseUrl ? baseUrl + path : path;
      try {
        const resp = await fetchImpl(url, {
          method: "GET",
          credentials: "same-origin",
          headers: { Accept: "application/json" },
          signal: signal,
        });
        if (!resp || !resp.ok) {
          return {
            ok: false,
            status: resp ? resp.status : 0,
            error: resp ? "http_" + String(resp.status) : "no_response",
            data: null,
          };
        }
        let data;
        try {
          data = await resp.json();
        } catch (_parseErr) {
          return { ok: false, status: resp.status, error: "malformed_json", data: null };
        }
        if (!isPlainObject(data)) {
          return { ok: false, status: resp.status, error: "malformed_json", data: null };
        }
        return { ok: true, status: resp.status, error: null, data: data };
      } catch (err) {
        if (err && err.name === "AbortError") {
          return { ok: false, status: 0, aborted: true, error: "aborted", data: null };
        }
        return {
          ok: false,
          status: 0,
          error: err && err.message ? String(err.message) : "network_error",
          data: null,
        };
      }
    }

    async function refresh() {
      if (activeController) {
        activeController.abort();
        lastState = Object.assign({}, lastState, { abortedCount: lastState.abortedCount + 1 });
      }
      const controller = new AbortController();
      activeController = controller;

      const entries = Object.entries(READ_ONLY_ENDPOINTS);
      const settled = await Promise.all(
        entries.map(async function (pair) {
          const res = await fetchOne(pair[0], pair[1], controller.signal);
          return [pair[0], res];
        })
      );

      if (controller.signal.aborted || activeController !== controller) {
        return Object.assign({}, lastState, {
          abortedCount: lastState.abortedCount,
          lastRefreshAborted: true,
        });
      }
      activeController = null;

      const endpointResults = {};
      const errors = {};
      for (let i = 0; i < settled.length; i += 1) {
        const key = settled[i][0];
        const res = settled[i][1];
        endpointResults[key] = res;
        if (!res.ok && res.error) {
          errors[key] = res.error;
        }
      }

      const sourceState = classifySourceState(endpointResults);
      const counts = extractRealCounts(endpointResults);
      return emitState({
        standing: STANDING,
        scientific_pass: SCIENTIFIC_PASS,
        asankhata_firewall_intact: ASANKHATA_FIREWALL_INTACT,
        diagnostic_float_only: DIAGNOSTIC_FLOAT_ONLY,
        sourceState: sourceState,
        cycleCount: cycleCount,
        maxCycles: maxCycles,
        polling: polling,
        abortedCount: lastState.abortedCount,
        endpoints: endpointResults,
        counts: counts,
        errors: errors,
        updatedAt: new Date().toISOString(),
      });
    }

    function stop() {
      polling = false;
      if (timerId !== null && clearIntervalImpl) {
        clearIntervalImpl(timerId);
      }
      timerId = null;
      if (activeController) {
        activeController.abort();
        activeController = null;
        lastState = Object.assign({}, lastState, { abortedCount: lastState.abortedCount + 1 });
      }
      return emitState(Object.assign({}, lastState, { polling: false }));
    }

    async function runPollTick() {
      if (!polling || isHidden()) {
        return null;
      }
      if (cycleCount >= maxCycles) {
        stop();
        return null;
      }
      cycleCount += 1;
      const state = await refresh();
      if (cycleCount >= maxCycles && polling) {
        stop();
      }
      return state;
    }

    function startPolling() {
      if (polling) {
        return lastState;
      }
      if (cycleCount >= maxCycles) {
        cycleCount = 0;
      }
      polling = true;
      emitState(Object.assign({}, lastState, { polling: true }));
      if (setIntervalImpl) {
        timerId = setIntervalImpl(function () {
          void runPollTick();
        }, pollIntervalMs);
      }
      void runPollTick();
      return lastState;
    }

    return {
      endpoints: READ_ONLY_ENDPOINTS,
      refresh: refresh,
      startPolling: startPolling,
      stop: stop,
      runPollTick: runPollTick,
      getState: function () {
        return lastState;
      },
    };
  }

  function mountDomBridgeBar(bridge) {
    if (typeof document === "undefined" || !document.body) {
      return null;
    }
    if (document.getElementById("nts-live-bridge-bar")) {
      return document.getElementById("nts-live-bridge-bar");
    }

    const bar = document.createElement("div");
    bar.id = "nts-live-bridge-bar";
    bar.setAttribute("role", "status");
    bar.setAttribute("aria-live", "polite");
    bar.style.cssText = [
      "display:flex",
      "flex-wrap:wrap",
      "align-items:center",
      "justify-content:space-between",
      "gap:8px 16px",
      "padding:8px 16px",
      "border-bottom:1px solid rgba(148,163,184,0.22)",
      "background:rgba(12,14,22,0.92)",
      "color:#e2e8f0",
      "font-family:ui-monospace,SFMono-Regular,Menlo,monospace",
      "font-size:11px",
      "letter-spacing:0.02em",
      "z-index:40",
    ].join(";");

    const left = document.createElement("div");
    left.style.cssText = "display:flex;align-items:center;gap:10px;flex-wrap:wrap;";

    const badge = document.createElement("span");
    badge.id = "nts-bridge-state-badge";
    badge.textContent = SOURCE_STATES.UNAVAILABLE;
    badge.style.cssText = "padding:2px 8px;border-radius:999px;font-weight:700;background:#475569;color:#f8fafc;";

    const guardrails = document.createElement("span");
    guardrails.textContent = STANDING + " · scientific_pass=false · DIAGNOSTIC_FLOAT_ONLY";

    const counts = document.createElement("span");
    counts.id = "nts-bridge-counts";
    counts.textContent = "runs: — · graph: — · tools: —";

    left.appendChild(badge);
    left.appendChild(guardrails);
    left.appendChild(counts);

    const right = document.createElement("div");
    right.style.cssText = "display:flex;align-items:center;gap:8px;flex-wrap:wrap;";

    const cycleLabel = document.createElement("span");
    cycleLabel.id = "nts-bridge-cycles";
    cycleLabel.textContent = "poll 0/" + String(DEFAULT_MAX_POLL_CYCLES);

    const refreshBtn = document.createElement("button");
    refreshBtn.type = "button";
    refreshBtn.id = "nts-bridge-refresh";
    refreshBtn.textContent = "Refresh";
    refreshBtn.style.cssText = "padding:3px 10px;border-radius:6px;border:1px solid rgba(183,196,255,0.35);background:transparent;color:#e2e8f0;cursor:pointer;";

    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.id = "nts-bridge-toggle-poll";
    toggleBtn.textContent = "Stop Polling";
    toggleBtn.style.cssText = "padding:3px 10px;border-radius:6px;border:1px solid rgba(148,163,184,0.35);background:transparent;color:#e2e8f0;cursor:pointer;";

    right.appendChild(cycleLabel);
    right.appendChild(refreshBtn);
    right.appendChild(toggleBtn);
    bar.appendChild(left);
    bar.appendChild(right);

    const mainEl = document.querySelector("main");
    if (mainEl && mainEl.parentNode) {
      mainEl.insertBefore(bar, mainEl.firstChild);
    } else {
      document.body.insertBefore(bar, document.body.firstChild);
    }

    refreshBtn.addEventListener("click", function () {
      void bridge.refresh();
    });
    toggleBtn.addEventListener("click", function () {
      if (bridge.getState().polling) {
        bridge.stop();
      } else {
        bridge.startPolling();
      }
    });
    return bar;
  }

  function updateDomBridgeBar(state) {
    if (typeof document === "undefined") {
      return;
    }
    const badge = document.getElementById("nts-bridge-state-badge");
    const counts = document.getElementById("nts-bridge-counts");
    const cycles = document.getElementById("nts-bridge-cycles");
    const toggleBtn = document.getElementById("nts-bridge-toggle-poll");
    if (badge) {
      badge.textContent = state.sourceState;
      const colorMap = {
        ARTIFACT_BACKED: "#0f766e",
        FIXTURE: "#b45309",
        UNAVAILABLE: "#475569",
        UNKNOWN: "#7c3aed",
      };
      badge.style.background = colorMap[state.sourceState] || "#475569";
    }
    if (counts) {
      counts.textContent =
        "runs: " + state.counts.runs +
        " · graph: " + state.counts.graphNodes +
        " · tools: " + state.counts.tools;
    }
    if (cycles) {
      cycles.textContent = "poll " + String(state.cycleCount) + "/" + String(state.maxCycles);
    }
    if (toggleBtn) {
      toggleBtn.textContent = state.polling ? "Stop Polling" : "Resume Polling";
    }
  }

  const api = {
    STANDING: STANDING,
    SCIENTIFIC_PASS: SCIENTIFIC_PASS,
    ASANKHATA_FIREWALL_INTACT: ASANKHATA_FIREWALL_INTACT,
    DIAGNOSTIC_FLOAT_ONLY: DIAGNOSTIC_FLOAT_ONLY,
    SOURCE_STATES: SOURCE_STATES,
    DEFAULT_MAX_POLL_CYCLES: DEFAULT_MAX_POLL_CYCLES,
    DEFAULT_POLL_INTERVAL_MS: DEFAULT_POLL_INTERVAL_MS,
    READ_ONLY_ENDPOINTS: READ_ONLY_ENDPOINTS,
    classifySourceState: classifySourceState,
    extractRealCounts: extractRealCounts,
    createWorkspaceBridge: createWorkspaceBridge,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSUnifiedWorkspaceBridge = api;
  }

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    const boot = function () {
      const bridge = createWorkspaceBridge({
        onStateChange: updateDomBridgeBar,
      });
      globalScope.__ntsWorkspaceBridge = bridge;
      mountDomBridgeBar(bridge);
      updateDomBridgeBar(bridge.getState());
      const cleanup = function () {
        bridge.stop();
      };
      window.addEventListener("beforeunload", cleanup);
      window.addEventListener("pagehide", cleanup);
      bridge.startPolling();
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot, { once: true });
    } else {
      boot();
    }
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
