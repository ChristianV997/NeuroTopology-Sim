(function (globalScope) {
  "use strict";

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
    let unbindTooltips = function () {};

    function render(rawPayloads) {
      const model = contracts.adaptReadOnlyContracts(rawPayloads);
      container.innerHTML = charts.renderSuiteHtml(model);
      unbindTooltips();
      unbindTooltips = bindTooltips(container);
      return model;
    }

    async function loadReadOnly(baseUrl, fetchImpl) {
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
        if (!resp || !resp.ok) {
          return render({ dataMode: "unavailable" });
        }
        const overview = await resp.json();
        return render({ overview: overview });
      } catch (_err) {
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
        if (controller) {
          controller.abort();
          controller = null;
        }
        unbindTooltips();
        container.innerHTML = "";
      },
    };
  }

  const api = { mountScientificVizSuite: mountScientificVizSuite };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSSciVizMount = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
