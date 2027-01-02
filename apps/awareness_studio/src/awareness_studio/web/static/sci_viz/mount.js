(function (globalScope) {
  "use strict";

  const EVENT_ATLAS_SELECTION = "nts:atlas-selection";
  const EVENT_INSPECTOR_STATE = "nts:sci-viz-inspector-state";

  function resolveContracts() {
    if (globalScope && globalScope.NTSSciVizContracts) {
      return globalScope.NTSSciVizContracts;
    }
    if (typeof require === "function") {
      return require("./contracts.js");
    }
    throw new Error("NTSSciVizContracts is not loaded");
  }

  function resolveCharts() {
    if (globalScope && globalScope.NTSSciVizCharts) {
      return globalScope.NTSSciVizCharts;
    }
    if (typeof require === "function") {
      return require("./charts.js");
    }
    throw new Error("NTSSciVizCharts is not loaded");
  }

  function resolveAtlasAdapters() {
    if (globalScope && globalScope.NTSAtlasAdapters) {
      return globalScope.NTSAtlasAdapters;
    }
    if (typeof require === "function") {
      return require("./atlas_adapters.js");
    }
    throw new Error("NTSAtlasAdapters is not loaded");
  }

  function resolveAtlasInspector() {
    if (globalScope && globalScope.NTSAtlasInspector) {
      return globalScope.NTSAtlasInspector;
    }
    if (typeof require === "function") {
      return require("./inspector.js");
    }
    throw new Error("NTSAtlasInspector is not loaded");
  }

  function ensureTooltipEl() {
    if (typeof document === "undefined") {
      return null;
    }
    let tip = document.getElementById("nts-sci-viz-tooltip");
    if (!tip) {
      tip = document.createElement("div");
      tip.id = "nts-sci-viz-tooltip";
      tip.className = "sv-tooltip";
      tip.setAttribute("role", "tooltip");
      tip.hidden = true;
      document.body.appendChild(tip);
    }
    return tip;
  }

  function bindTooltips(container) {
    const tip = ensureTooltipEl();
    if (!tip || !container) {
      return function () {};
    }
    function show(target, clientX, clientY) {
      const text = target && target.getAttribute ? target.getAttribute("data-tooltip") : null;
      if (!text) {
        return;
      }
      tip.textContent = text;
      tip.hidden = false;
      const rect = target.getBoundingClientRect();
      const x = typeof clientX === "number" ? clientX + 12 : rect.left + 8;
      const y = typeof clientY === "number" ? clientY + 12 : rect.bottom + 8;
      tip.style.left = Math.min(x, window.innerWidth - 336) + "px";
      tip.style.top = Math.min(y, window.innerHeight - 96) + "px";
    }
    function hide() {
      tip.hidden = true;
    }
    const onPointerOver = function (e) {
      const el = e.target && e.target.closest ? e.target.closest("[data-tooltip]") : null;
      if (el) show(el, e.clientX, e.clientY);
    };
    const onPointerOut = function (e) {
      if (e.target && e.target.closest && e.target.closest("[data-tooltip]")) hide();
    };
    const onFocusIn = function (e) {
      const el = e.target && e.target.closest ? e.target.closest("[data-tooltip]") : null;
      if (el) show(el);
    };
    const onKeyDown = function (e) {
      if (e.key === "Escape") hide();
    };

    container.addEventListener("pointerover", onPointerOver);
    container.addEventListener("pointerout", onPointerOut);
    container.addEventListener("focusin", onFocusIn);
    container.addEventListener("focusout", hide);
    container.addEventListener("keydown", onKeyDown);

    return function unbind() {
      container.removeEventListener("pointerover", onPointerOver);
      container.removeEventListener("pointerout", onPointerOut);
      container.removeEventListener("focusin", onFocusIn);
      container.removeEventListener("focusout", hide);
      container.removeEventListener("keydown", onKeyDown);
      hide();
    };
  }

  function mountScientificVizSuite(container, options) {
    if (!container) {
      throw new Error("container element is required");
    }
    const opts = options || {};
    const contracts = resolveContracts();
    const charts = resolveCharts();
    let controller = null;
    let generation = 0;
    let destroyed = false;
    let unbindTooltips = function () {};

    function render(rawPayloads) {
      const model = contracts.adaptReadOnlyContracts(rawPayloads);
      container.innerHTML = charts.renderSuiteHtml(model);
      unbindTooltips();
      unbindTooltips = bindTooltips(container);
      return model;
    }

    async function loadReadOnly(baseUrl, fetchImpl) {
      if (destroyed) return null;
      const seq = ++generation;
      if (controller) {
        controller.abort();
      }
      controller = typeof AbortController === "function" ? new AbortController() : null;
      const doFetch = fetchImpl || (typeof fetch === "function" ? fetch.bind(globalScope) : null);
      if (!doFetch) {
        return render({ dataMode: "unavailable" });
      }
      const prefix = typeof baseUrl === "string" ? baseUrl.replace(/\/+$/, "") : "";
      try {
        const resp = await doFetch(prefix + "/command-center/overview", {
          method: "GET",
          credentials: "same-origin",
          headers: { Accept: "application/json" },
          signal: controller ? controller.signal : undefined,
        });
        if (destroyed || seq !== generation) return null;
        if (!resp || !resp.ok) {
          return render({ dataMode: "unavailable" });
        }
        const overview = await resp.json();
        if (destroyed || seq !== generation) return null;
        return render({ overview: overview });
      } catch (_err) {
        if (destroyed || seq !== generation) return null;
        return render({ dataMode: "unavailable" });
      }
    }

    if (opts.data) {
      render(opts.data);
    } else if (opts.mode === "fixture") {
      render(contracts.SYNTHETIC_FIXTURES);
    } else if (opts.mode === "read_only_fetch") {
      render({ dataMode: "unavailable" });
      void loadReadOnly(opts.baseUrl || "", opts.fetchImpl);
    } else {
      render({ dataMode: "unavailable" });
    }

    return {
      update: render,
      refreshReadOnly: function () {
        return loadReadOnly(opts.baseUrl || "", opts.fetchImpl);
      },
      destroy: function () {
        destroyed = true;
        generation += 1;
        if (controller) {
          controller.abort();
          controller = null;
        }
        unbindTooltips();
        container.innerHTML = "";
      },
    };
  }

  function dispatchCustomEvent(target, name, detail) {
    if (!target || typeof target.dispatchEvent !== "function") {
      return;
    }
    if (typeof CustomEvent === "function") {
      target.dispatchEvent(new CustomEvent(name, { detail: detail }));
    }
  }

  function mountAtlasInspector(container, options) {
    if (!container) {
      throw new Error("container element is required");
    }
    const opts = options || {};
    const adapters = resolveAtlasAdapters();
    const inspector = resolveAtlasInspector();
    const eventTarget = opts.eventTarget || (typeof window !== "undefined" ? window : null);
    const listenPostMessage = opts.listenPostMessage === true;
    const allowedOrigin = typeof opts.allowedOrigin === "string"
      ? opts.allowedOrigin
      : (typeof location !== "undefined" && location.origin ? location.origin : "");
    const onSelectionChange = typeof opts.onSelectionChange === "function" ? opts.onSelectionChange : null;

    let unbindTooltips = function () {};
    let currentModel = null;
    let lastRequestId = null;
    let droppedStaleCount = 0;
    let compareFilter = "all";
    let destroyed = false;

    function extractRequestId(raw) {
      if (!raw || typeof raw !== "object") return null;
      if (typeof raw.requestId === "number" && Number.isSafeInteger(raw.requestId)) {
        return raw.requestId;
      }
      if (raw.state && typeof raw.state.requestId === "number" && Number.isSafeInteger(raw.state.requestId)) {
        return raw.state.requestId;
      }
      return null;
    }

    function paint() {
      container.innerHTML = inspector.renderAtlasInspectorHtml(currentModel, { compareFilter: compareFilter });
      unbindTooltips();
      unbindTooltips = bindTooltips(container);
    }

    function render(rawPayload) {
      if (destroyed) return currentModel;
      const incomingReqId = extractRequestId(rawPayload);
      if (rawPayload !== null && lastRequestId !== null && incomingReqId === null) {
        droppedStaleCount += 1;
        if (typeof opts.onStaleDropped === "function") {
          opts.onStaleDropped(rawPayload, lastRequestId);
        }
        return currentModel;
      }
      if (incomingReqId !== null && lastRequestId !== null && incomingReqId < lastRequestId) {
        droppedStaleCount += 1;
        if (typeof opts.onStaleDropped === "function") {
          opts.onStaleDropped(rawPayload, lastRequestId);
        }
        return currentModel;
      }
      if (incomingReqId !== null) {
        lastRequestId = incomingReqId;
      }
      compareFilter = "all";
      const model = adapters.adaptAtlasSelectionEvent(rawPayload);
      currentModel = model;
      paint();
      if (onSelectionChange) {
        onSelectionChange(model);
      }
      dispatchCustomEvent(eventTarget, EVENT_INSPECTOR_STATE, model);
      return model;
    }

    function onCompareClick(e) {
      const btn = e && e.target && e.target.closest ? e.target.closest("[data-sv-compare-filter]") : null;
      if (!btn || !currentModel) return;
      const next = btn.getAttribute("data-sv-compare-filter") || "all";
      if (next === compareFilter) return;
      compareFilter = next;
      paint();
      if (typeof container.querySelectorAll === "function") {
        const replacement = Array.from(container.querySelectorAll("[data-sv-compare-filter]"))
          .find(function (el) { return el.getAttribute("data-sv-compare-filter") === next; });
        if (replacement && typeof replacement.focus === "function") {
          replacement.focus();
        }
      }
    }

    function onAtlasSelectionEvent(e) {
      const detail = e && e.detail !== undefined ? e.detail : null;
      render(detail);
    }

    function onPostMessage(e) {
      if (!e || !allowedOrigin || e.origin !== allowedOrigin) {
        return;
      }
      if (!e.data || e.data.namespace !== adapters.ATLAS_NAMESPACE) {
        return;
      }
      render(e.data);
    }

    if (typeof container.addEventListener === "function") {
      container.addEventListener("click", onCompareClick);
    }
    if (eventTarget && typeof eventTarget.addEventListener === "function") {
      eventTarget.addEventListener(EVENT_ATLAS_SELECTION, onAtlasSelectionEvent);
    }
    if (listenPostMessage && eventTarget && typeof eventTarget.addEventListener === "function") {
      eventTarget.addEventListener("message", onPostMessage);
    }

    if (opts.initialSelection) {
      render(opts.initialSelection);
    } else if (opts.mode === "fixture") {
      render(adapters.ATLAS_SYNTHETIC_FIXTURES.eeg);
    } else {
      render({ view: "anatomy", dataMode: "unavailable" });
    }

    return {
      setSelection: render,
      clearSelection: function (clearOpts) {
        const reqId = clearOpts && typeof clearOpts.requestId === "number" && Number.isSafeInteger(clearOpts.requestId)
          ? clearOpts.requestId
          : null;
        if (reqId !== null && (lastRequestId === null || reqId > lastRequestId)) {
          lastRequestId = reqId;
        }
        compareFilter = "all";
        return render(null);
      },
      update: render,
      getModel: function () { return currentModel; },
      getDroppedStaleCount: function () { return droppedStaleCount; },
      destroy: function () {
        destroyed = true;
        if (typeof container.removeEventListener === "function") {
          container.removeEventListener("click", onCompareClick);
        }
        if (eventTarget && typeof eventTarget.removeEventListener === "function") {
          eventTarget.removeEventListener(EVENT_ATLAS_SELECTION, onAtlasSelectionEvent);
          if (listenPostMessage) {
            eventTarget.removeEventListener("message", onPostMessage);
          }
        }
        unbindTooltips();
        currentModel = null;
        container.innerHTML = "";
      },
    };
  }

  const api = {
    EVENT_ATLAS_SELECTION: EVENT_ATLAS_SELECTION,
    EVENT_INSPECTOR_STATE: EVENT_INSPECTOR_STATE,
    mountScientificVizSuite: mountScientificVizSuite,
    mountAtlasInspector: mountAtlasInspector,
  };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSSciVizMount = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
