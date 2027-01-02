import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_keyboard_nav.js', import.meta.url), 'utf8');

function makeNode(tag = 'div') {
  const listeners = new Map();
  const attrs = {};
  return {
    tagName: tag.toUpperCase(),
    className: '',
    id: '',
    hidden: false,
    textContent: '',
    children: [],
    focused: 0,
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    append(...els) { this.children.push(...els); },
    addEventListener(k, fn) { listeners.set(k, fn); },
    removeEventListener(k, fn) { if (listeners.get(k) === fn) listeners.delete(k); },
    dispatch(k, ev = {}) { listeners.get(k)?.(ev); },
    focus() { this.focused += 1; },
    remove() { this.removed = true; },
    listeners,
    attrs,
  };
}

function loadMod() {
  const window = {};
  vm.runInNewContext(source, { window });
  return window.NTSSpatialKeyboardNav;
}

test('keyboard nav maps shortcuts, protects inputs/modifiers, and yields to canvas/listbox', () => {
  const mod = loadMod();
  const scope = makeNode('section');
  const calls = [];
  let mode = 'workflow';
  let selected = 'prepare';
  let reduced = false;
  const stages = [
    { id: 'prepare', index: '01', label: 'Prepare' },
    { id: 'compare', index: '02', label: 'Compare' },
    { id: 'review', index: '03', label: 'Review' },
  ];
  const viewport = {
    reset: () => calls.push('reset'),
    zoomBy: (f) => calls.push(['zoom', Number(f.toFixed(3))]),
    orbitBy: (y, p) => calls.push(['orbit', Number(y.toFixed(3)), Number(p.toFixed(3))]),
  };

  const kb = mod.attachKeyboardNav(scope, {
    viewport,
    stages,
    getMode: () => mode,
    setMode: (m) => { mode = m; calls.push(['mode', m]); },
    getSelectedStage: () => selected,
    selectStage: (id) => { selected = id; calls.push(['select', id]); },
    isReducedMotion: () => reduced,
    onToggleHelp: () => calls.push('help'),
    onRequestXR: () => calls.push('xr'),
    onFocusStageList: () => calls.push('focusList'),
  });

  const send = (ev) => {
    const event = { prevented: false, preventDefault() { this.prevented = true; }, ...ev };
    return { handled: kb.handleKeydown(event), prevented: event.prevented };
  };

  // Ignored when typing, inside iframes/native roles, composing, defaultPrevented, or using modifier combos.
  assert.equal(send({ key: '1', target: { tagName: 'INPUT' } }).handled, false);
  assert.equal(send({ key: '2', target: { isContentEditable: true } }).handled, false);
  assert.equal(send({ key: '3', target: { tagName: 'IFRAME' } }).handled, false);
  assert.equal(send({ key: '1', target: { getAttribute: (k) => (k === 'role' ? 'slider' : null) } }).handled, false);
  assert.equal(send({ key: '2', target: { getAttribute: (k) => (k === 'role' ? 'searchbox' : null) } }).handled, false);
  assert.equal(send({ key: '1', defaultPrevented: true }).handled, false);
  assert.equal(send({ key: '2', isComposing: true }).handled, false);
  assert.equal(send({ key: 'm', ctrlKey: true }).handled, false);
  assert.equal(send({ key: 'v', metaKey: true }).handled, false);
  assert.equal(send({ key: 'l', altKey: true }).handled, false);
  assert.equal(send({ key: '1', target: { tagName: 'SUMMARY' } }).handled, false);
  assert.equal(
    send({ key: '2', target: { tagName: 'DIV' }, composedPath: () => [{ tagName: 'INPUT' }, { tagName: 'DIV' }] }).handled,
    false
  );

  // Canvas & listbox keep native arrow/Home handling.
  assert.equal(send({ key: 'ArrowRight', target: { tagName: 'CANVAS' } }).handled, false);
  assert.equal(send({ key: 'Home', target: { tagName: 'CANVAS' } }).handled, false);
  assert.equal(send({ key: 'ArrowDown', target: { getAttribute: () => 'listbox' } }).handled, false);

  // Direct stage, cycling, mode, orbit, zoom, reset, help, listbox, XR.
  assert.equal(send({ key: '3' }).handled, true);
  assert.equal(selected, 'review');
  assert.equal(send({ key: ']' }).handled, true);
  assert.equal(selected, 'prepare');
  assert.equal(send({ key: '[' }).handled, true);
  assert.equal(selected, 'review');
  assert.equal(send({ key: 'm' }).handled, true);
  assert.equal(mode, 'connectome');
  assert.equal(send({ key: 'ArrowRight' }).handled, true);
  reduced = true;
  assert.equal(send({ key: 'ArrowLeft' }).handled, true);
  assert.equal(send({ key: '+' }).handled, true);
  assert.equal(send({ key: '0' }).handled, true);
  assert.equal(send({ key: '?' }).handled, true);
  assert.equal(send({ key: 'l' }).handled, true);
  assert.equal(send({ key: 'v' }).handled, true);

  assert.deepEqual(calls, [
    ['select', 'review'],
    ['select', 'prepare'],
    ['select', 'review'],
    ['mode', 'connectome'],
    ['orbit', 0.15, 0],
    ['orbit', -0.06, 0],
    ['zoom', 1.08],
    'reset',
    'help',
    'focusList',
    'xr',
  ]);

  kb.destroy();
  assert.equal(scope.listeners.size, 0);
});

test('shortcut dialog manages open/close, focus trap, Escape, and cleanup', () => {
  const mod = loadMod();
  const doc = { createElement: (tag) => makeNode(tag) };
  const host = makeNode('div');
  const log = [];
  let onEsc = null;
  const focusManager = {
    saveFocus: () => log.push('save'),
    restoreFocus: () => log.push('restore'),
    trapFocus: (_el, { onEscape }) => { onEsc = onEscape; log.push('trap'); return () => log.push('release'); },
  };
  const dlg = mod.createShortcutDialog(host, { doc, focusManager });
  assert.equal(dlg.isOpen(), false);
  assert.equal(host.children[0].hidden, true);
  assert.equal(host.children[0].children[0].getAttribute('role'), 'dialog');
  assert.equal(host.children[0].children[0].getAttribute('aria-modal'), 'true');

  assert.equal(dlg.open(), true);
  assert.equal(dlg.isOpen(), true);
  assert.equal(host.children[0].hidden, false);
  onEsc();
  assert.equal(dlg.isOpen(), false);
  assert.equal(host.children[0].hidden, true);
  assert.deepEqual(log, ['save', 'trap', 'release', 'restore']);

  dlg.destroy();
  assert.equal(host.children[0].removed, true);
});

test('bindIframeKeyBridge validates same-origin, preserves native inputs, and cleans up across reloads', () => {
  const mod = loadMod();
  const frame = makeNode('iframe');
  const frameDoc = makeNode('document');
  frame.contentWindow = { location: { origin: 'http://127.0.0.1:8000' }, document: frameDoc };

  const forwarded = [];
  const bridge = mod.bindIframeKeyBridge(frame, {
    expectedOrigin: 'http://127.0.0.1:8000',
    onKey: (ev) => { forwarded.push(ev.key); return true; },
  });
  assert.equal(bridge.isBound(), true);

  frameDoc.dispatch('keydown', { key: '2', target: { tagName: 'CANVAS' } });
  frameDoc.dispatch('keydown', { key: '1', target: { tagName: 'INPUT' } });
  frameDoc.dispatch('keydown', { key: 'r', target: { tagName: 'CANVAS' } }); // outside ^[1-5\[\]?]$
  frameDoc.dispatch('keydown', { key: '?', target: { tagName: 'DIV' } });
  assert.deepEqual(forwarded, ['2', '?']);

  // Opaque/cross-origin reload unbinds cleanly.
  frame.contentWindow = { location: { origin: 'null' }, document: makeNode('document') };
  frame.dispatch('load', {});
  assert.equal(bridge.isBound(), false);
  assert.equal(frameDoc.listeners.size, 0);

  bridge.destroy();
  assert.equal(frame.listeners.size, 0);
});
