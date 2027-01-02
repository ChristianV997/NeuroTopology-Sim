import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_a11y_preferences.js', import.meta.url), 'utf8');

function loadMod() {
  const window = {};
  vm.runInNewContext(source, { window });
  return window.NTSSpatialA11yPrefs;
}

function makeMql(initialMatches = false, legacy = false) {
  let handler = null;
  const mql = {
    matches: initialMatches,
    removed: false,
    trigger(next) {
      this.matches = next;
      if (handler) handler({ matches: next });
    },
  };
  if (legacy) {
    mql.addListener = (fn) => { handler = fn; };
    mql.removeListener = (fn) => { if (handler === fn) { handler = null; mql.removed = true; } };
  } else {
    mql.addEventListener = (name, fn) => { if (name === 'change') handler = fn; };
    mql.removeEventListener = (name, fn) => { if (name === 'change' && handler === fn) { handler = null; mql.removed = true; } };
  }
  return mql;
}

function makeElement(tag = 'div', opts = {}) {
  const listeners = new Map();
  const attrs = {};
  return {
    tagName: tag.toUpperCase(),
    style: {},
    disabled: Boolean(opts.disabled),
    hidden: Boolean(opts.hidden),
    isConnected: opts.isConnected !== false,
    focused: 0,
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    addEventListener(k, fn) {
      const list = listeners.get(k) || [];
      list.push(fn);
      listeners.set(k, list);
    },
    removeEventListener(k, fn) {
      const list = (listeners.get(k) || []).filter((item) => item !== fn);
      if (list.length) listeners.set(k, list);
      else listeners.delete(k);
    },
    dispatch(k, event = {}) {
      for (const fn of (listeners.get(k) || [])) fn(event);
    },
    focus() { this.focused += 1; if (opts.onFocus) opts.onFocus(this); },
    setPointerCapture() {},
    listenerCount() {
      let total = 0;
      for (const list of listeners.values()) total += list.length;
      return total;
    },
    attrs,
  };
}

test('preferences controller tracks media queries, overrides, legacy listeners, and cleanup', () => {
  const mod = loadMod();
  const mqls = {
    '(prefers-reduced-motion: reduce)': makeMql(true, false),
    '(prefers-contrast: more)': makeMql(false, true),
    '(forced-colors: active)': makeMql(false, false),
    '(pointer: coarse)': makeMql(true, false),
  };
  const win = { matchMedia: (q) => mqls[q] };
  const rootEl = makeElement('section');
  const seen = [];
  const ctrl = mod.createPreferencesController(rootEl, { win, onChange: (s) => seen.push(s) });

  assert.deepEqual({ ...ctrl.getState() }, {
    reducedMotion: true,
    highContrast: false,
    forcedColors: false,
    touchMode: true,
  });
  assert.equal(rootEl.getAttribute('data-a11y-reduced-motion'), 'true');
  assert.equal(rootEl.getAttribute('data-a11y-touch-mode'), 'true');

  // Legacy addListener change updates state.
  mqls['(prefers-contrast: more)'].trigger(true);
  assert.equal(ctrl.getState().highContrast, true);
  assert.equal(rootEl.getAttribute('data-a11y-high-contrast'), 'true');

  // Explicit override wins over media change until cleared.
  assert.equal(ctrl.setOverride('reducedMotion', false), true);
  assert.equal(ctrl.getState().reducedMotion, false);
  mqls['(prefers-reduced-motion: reduce)'].trigger(true);
  assert.equal(ctrl.getState().reducedMotion, false);
  assert.equal(ctrl.clearOverride('reducedMotion'), true);
  assert.equal(ctrl.getState().reducedMotion, true);

  assert.equal(ctrl.setOverride('unknownKey', true), false);
  assert.ok(seen.length >= 4);

  // Document-like roots lacking setAttribute cleanly mirror attributes onto documentElement (#705 compatibility).
  const docEl = makeElement('html');
  const docCtrl = mod.createPreferencesController({ documentElement: docEl }, { initial: { reducedMotion: true } });
  assert.equal(docEl.getAttribute('data-a11y-reduced-motion'), 'true');
  docCtrl.setOverride('highContrast', true);
  assert.equal(docEl.getAttribute('data-a11y-high-contrast'), 'true');
  docCtrl.destroy();

  ctrl.destroy();
  for (const mql of Object.values(mqls)) assert.equal(mql.removed, true);
});

test('focus manager saves, restores with fallback on detached nodes, and traps Tab/Escape', () => {
  const mod = loadMod();
  const doc = { activeElement: null };
  const setActive = (el) => { doc.activeElement = el; };
  const opener = makeElement('button', { onFocus: setActive });
  const fallback = makeElement('button', { onFocus: setActive });
  const first = makeElement('button', { onFocus: setActive });
  const last = makeElement('button', { onFocus: setActive });
  const disabled = makeElement('button', { disabled: true, onFocus: setActive });
  const container = makeElement('div');
  container.querySelectorAll = () => [first, disabled, last];

  const fm = mod.createFocusManager({ doc });
  doc.activeElement = opener;
  fm.saveFocus(fallback);
  opener.isConnected = false;
  assert.equal(fm.restoreFocus(), true);
  assert.equal(doc.activeElement, fallback);

  let escaped = 0;
  const release = fm.trapFocus(container, { onEscape: () => { escaped += 1; } });

  doc.activeElement = last;
  const tabFwd = { key: 'Tab', shiftKey: false, prevented: false, preventDefault() { this.prevented = true; } };
  container.dispatch('keydown', tabFwd);
  assert.equal(tabFwd.prevented, true);
  assert.equal(doc.activeElement, first);

  doc.activeElement = first;
  const tabBack = { key: 'Tab', shiftKey: true, prevented: false, preventDefault() { this.prevented = true; } };
  container.dispatch('keydown', tabBack);
  assert.equal(tabBack.prevented, true);
  assert.equal(doc.activeElement, last);

  const esc = { key: 'Escape', prevented: false, preventDefault() { this.prevented = true; } };
  container.dispatch('keydown', esc);
  assert.equal(esc.prevented, true);
  assert.equal(escaped, 1);

  release();
  assert.equal(container.listenerCount(), 0);
});

test('touch controls handle pinch-zoom damping, touch pan, mouse ignore, and pointercancel', () => {
  const mod = loadMod();
  const surface = makeElement('canvas');
  const zooms = [];
  const pans = [];
  let reduced = false;
  let ends = 0;
  const touch = mod.attachTouchControls(surface, {
    onZoom: (f) => zooms.push(f),
    onPan: (dx, dy) => pans.push([dx, dy]),
    isReducedMotion: () => reduced,
    onGestureEnd: () => { ends += 1; },
  });

  assert.equal(surface.style.touchAction, 'none');

  // Mouse pointer and native form/link/iframe controls are ignored so native interaction stays untouched.
  surface.dispatch('pointerdown', { pointerId: 1, pointerType: 'mouse', clientX: 10, clientY: 10 });
  surface.dispatch('pointerdown', { pointerId: 8, pointerType: 'touch', clientX: 10, clientY: 10, target: { tagName: 'INPUT' } });
  surface.dispatch('pointerdown', { pointerId: 9, pointerType: 'touch', clientX: 10, clientY: 10, target: { tagName: 'IFRAME' } });
  surface.dispatch('pointerdown', { pointerId: 10, pointerType: 'touch', clientX: 10, clientY: 10, target: { tagName: 'SELECT' } });
  assert.equal(touch.getActivePointerCount(), 0);

  // Single touch pan.
  surface.dispatch('pointerdown', { pointerId: 2, pointerType: 'touch', clientX: 10, clientY: 20 });
  surface.dispatch('pointermove', { pointerId: 2, clientX: 20, clientY: 26 });
  assert.deepEqual(pans, [[10, 6]]);

  // Two-pointer pinch zoom (normal then reduced motion damping).
  surface.dispatch('pointerdown', { pointerId: 3, pointerType: 'touch', clientX: 120, clientY: 26 });
  const pinchEv = { pointerId: 3, clientX: 170, clientY: 26, prevented: false, preventDefault() { this.prevented = true; } };
  surface.dispatch('pointermove', pinchEv);
  assert.equal(pinchEv.prevented, true);
  assert.equal(zooms.length, 1);
  assert.ok(zooms[0] > 1.2);

  reduced = true;
  surface.dispatch('pointermove', { pointerId: 3, clientX: 220, clientY: 26, preventDefault() {} });
  assert.equal(zooms.length, 2);
  assert.ok(zooms[1] < 1.25 && zooms[1] > 1);

  // pointercancel + lostpointercapture clear all active pointers cleanly.
  surface.dispatch('pointercancel', { pointerId: 2 });
  surface.dispatch('lostpointercapture', { pointerId: 3 });
  assert.equal(touch.getActivePointerCount(), 0);
  assert.equal(ends, 1);

  touch.destroy();
  assert.equal(surface.listenerCount(), 0);

  // Window blur and document visibilitychange clear stale touch pointers cleanly.
  const fakeWin = makeElement('window');
  const fakeDoc = makeElement('document');
  fakeDoc.hidden = false;
  const surface2 = makeElement('canvas');
  let blurEnds = 0;
  const touch2 = mod.attachTouchControls(surface2, {
    win: fakeWin,
    doc: fakeDoc,
    onGestureEnd: () => { blurEnds += 1; },
  });
  surface2.dispatch('pointerdown', { pointerId: 21, pointerType: 'touch', clientX: 1, clientY: 1 });
  assert.equal(touch2.getActivePointerCount(), 1);
  fakeWin.dispatch('blur', {});
  assert.equal(touch2.getActivePointerCount(), 0);
  assert.equal(blurEnds, 1);

  surface2.dispatch('pointerdown', { pointerId: 22, pointerType: 'touch', clientX: 2, clientY: 2 });
  fakeDoc.hidden = true;
  fakeDoc.dispatch('visibilitychange', {});
  assert.equal(touch2.getActivePointerCount(), 0);
  assert.equal(blurEnds, 2);

  touch2.destroy();
  assert.equal(fakeWin.listenerCount(), 0);
  assert.equal(fakeDoc.listenerCount(), 0);

  // Small-screen container with preservePageScroll allows vertical touch scrolling without blocking page scroll.
  const scrollPanel = makeElement('section');
  const scrollPans = [];
  const scrollTouch = mod.attachTouchControls(scrollPanel, {
    preservePageScroll: true,
    onPan: (dx, dy) => scrollPans.push([dx, dy]),
  });
  assert.equal(scrollPanel.style.touchAction, 'pan-y pinch-zoom');
  scrollPanel.dispatch('pointerdown', { pointerId: 31, pointerType: 'touch', clientX: 50, clientY: 100 });
  const vEv = { pointerId: 31, clientX: 52, clientY: 160, prevented: false, preventDefault() { this.prevented = true; } };
  scrollPanel.dispatch('pointermove', vEv);
  assert.equal(vEv.prevented, false);
  assert.deepEqual(scrollPans, []);
  scrollTouch.destroy();

  // Hidden modal container never traps Tab key.
  const trapDoc = { activeElement: null };
  const hiddenContainer = makeElement('div', { hidden: true });
  const trapFm = mod.createFocusManager({ doc: trapDoc });
  const unTrap = trapFm.trapFocus(hiddenContainer, {});
  const tabEv = { key: 'Tab', prevented: false, preventDefault() { this.prevented = true; } };
  hiddenContainer.dispatch('keydown', tabEv);
  assert.equal(tabEv.prevented, false);
  unTrap();
});
