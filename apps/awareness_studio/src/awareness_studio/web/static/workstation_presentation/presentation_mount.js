(function (globalScope) {
  "use strict";

  const EVENT_VIEW = "nts:workstation-view";
  const EVENT_CAMERA = "nts:workstation-camera";
  const EVENT_OVERLAY = "nts:workstation-overlay";
  const EVENT_CLEAR = "nts:workstation-clear";

  function resolveModel() {
    if (globalScope && globalScope.NTSWorkstationPresentationModel) {
      return globalScope.NTSWorkstationPresentationModel;
    }
    if (typeof require === "function") return require("./presentation_model.js");
    throw new Error("NTSWorkstationPresentationModel is not loaded");
  }

  function resolveView() {
    if (globalScope && globalScope.NTSWorkstationPresentationView) {
      return globalScope.NTSWorkstationPresentationView;
    }
    if (typeof require === "function") return require("./presentation_view.js");
    throw new Error("NTSWorkstationPresentationView is not loaded");
  }

  function emit(target, name, detail) {
    if (!target || typeof target.dispatchEvent !== "function") return;
    if (typeof CustomEvent === "function") {
      target.dispatchEvent(new CustomEvent(name, { detail: detail }));
    }
  }

  function readHostReducedMotion(opts) {
    if (opts.a11yPreferences && typeof opts.a11yPreferences.getState === "function") {
      return opts.a11yPreferences.getState().reducedMotion === true;
    }
    if (typeof opts.reducedMotion === "boolean") {
      return opts.reducedMotion;
    }
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      return window.matchMedia("(prefers-reduced-motion: reduce)").matches === true;
    }
    return false;
  }

  function mountWorkstationPresentation(container, options) {
    if (!container) {
      throw new Error("container element is required");
    }
    const opts = options || {};
    const model = resolveModel();
    const view = resolveView();
    const eventTarget = opts.eventTarget || (typeof window !== "undefined" ? window : null);
    const fixtures = opts.fixturesByView || null;

    let destroyed = false;
    let rawState = opts.initialState
      ? Object.assign({}, opts.initialState)
      : (opts.mode === "fixture" ? Object.assign({}, model.SYNTHETIC_FIXTURES.connectome) : { view: "anatomy", dataMode: "unavailable" });
    rawState.reducedMotion = readHostReducedMotion(opts);
    let currentState = model.normalizePresentationState(rawState);

    function paint(focusSelector) {
      if (destroyed) return;
      container.innerHTML = view.renderWorkstationHtml(currentState);
      if (focusSelector && typeof container.querySelector === "function") {
        const el = container.querySelector(focusSelector);
        if (el && typeof el.focus === "function") el.focus();
      }
    }

    function applyState(nextRaw, focusSelector) {
      if (destroyed) return currentState;
      rawState = Object.assign({}, nextRaw || {}, { reducedMotion: readHostReducedMotion(opts) });
      currentState = model.normalizePresentationState(rawState);
      paint(focusSelector);
      return currentState;
    }

    function setView(nextViewId, focusSelector) {
      if (destroyed || !Object.prototype.hasOwnProperty.call(model.VIEWS, nextViewId)) {
        return currentState;
      }
      const nextFixture = fixtures && fixtures[nextViewId]
        ? Object.assign({}, fixtures[nextViewId])
        : { view: nextViewId, dataMode: "unavailable" };
      const next = applyState(nextFixture, focusSelector);
      if (typeof opts.onViewChange === "function") opts.onViewChange(next);
      emit(eventTarget, EVENT_VIEW, { view: next.view });
      return next;
    }

    function setSelection(sel) {
      return applyState(Object.assign({}, rawState, { selectedEntity: sel }));
    }

    function clearSelection() {
      const next = applyState(Object.assign({}, rawState, { selectedEntity: null }), '[data-wp-view="' + currentState.view + '"]');
      if (typeof opts.onClearSelection === "function") opts.onClearSelection(next);
      emit(eventTarget, EVENT_CLEAR, { view: next.view });
      return next;
    }

    function onClick(e) {
      if (destroyed || !e || !e.target || typeof e.target.closest !== "function") return;
      const viewBtn = e.target.closest("[data-wp-view]");
      if (viewBtn) {
        const id = viewBtn.getAttribute("data-wp-view");
        setView(id, '[data-wp-view="' + id + '"]');
        return;
      }
      const camBtn = e.target.closest("[data-wp-camera]");
      if (camBtn && !camBtn.disabled) {
        const preset = camBtn.getAttribute("data-wp-camera");
        const next = applyState(
          Object.assign({}, rawState, { activeCameraPreset: preset }),
          '[data-wp-camera="' + preset + '"]'
        );
        if (typeof opts.onCameraPreset === "function") opts.onCameraPreset(preset, next);
        emit(eventTarget, EVENT_CAMERA, { view: next.view, preset: preset });
        return;
      }
      if (e.target.closest("[data-wp-clear]")) {
        clearSelection();
      }
    }

    function onChange(e) {
      if (destroyed || !e || !e.target || typeof e.target.getAttribute !== "function") return;
      const ovId = e.target.getAttribute("data-wp-overlay");
      if (!ovId) return;
      const set = new Set(currentState.activeOverlays);
      if (e.target.checked) set.add(ovId);
      else set.delete(ovId);
      const nextOverlays = Array.from(set);
      const next = applyState(
        Object.assign({}, rawState, { activeOverlays: nextOverlays }),
        '[data-wp-overlay="' + ovId + '"]'
      );
      if (typeof opts.onOverlayToggle === "function") opts.onOverlayToggle(ovId, e.target.checked, next);
      emit(eventTarget, EVENT_OVERLAY, { view: next.view, overlay: ovId, enabled: Boolean(e.target.checked) });
    }

    if (typeof container.addEventListener === "function") {
      container.addEventListener("click", onClick);
      container.addEventListener("change", onChange);
    }

    paint();

    return {
      setState: applyState,
      setView: setView,
      setSelection: setSelection,
      clearSelection: clearSelection,
      getState: function () { return currentState; },
      destroy: function () {
        destroyed = true;
        if (typeof container.removeEventListener === "function") {
          container.removeEventListener("click", onClick);
          container.removeEventListener("change", onChange);
        }
        container.innerHTML = "";
      },
    };
  }

  const api = {
    EVENT_VIEW: EVENT_VIEW,
    EVENT_CAMERA: EVENT_CAMERA,
    EVENT_OVERLAY: EVENT_OVERLAY,
    EVENT_CLEAR: EVENT_CLEAR,
    mountWorkstationPresentation: mountWorkstationPresentation,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (globalScope) {
    globalScope.NTSWorkstationPresentationMount = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
