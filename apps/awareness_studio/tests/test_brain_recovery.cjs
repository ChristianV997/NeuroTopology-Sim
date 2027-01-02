// Synthetic lifecycle checks: these do not validate physical GPU recovery.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const html = fs.readFileSync(path.join(__dirname, '../src/awareness_studio/web/static/brain_anatomy.html'), 'utf8');
const lifecycle = html.slice(html.indexOf('let contextLost = false;'), html.indexOf("controls.addEventListener('change'"));
const loading = html.slice(html.indexOf('async function load() {'), html.indexOf('load().catch('));
assert.ok(lifecycle.includes('webglcontextrestored'));
assert.ok(loading.includes('draco.dispose()'));

test('loss suspends rendering and restoration requests redraw without duplicate listeners', () => {
  const handlers = new Map(), status = { hidden: true, textContent: '' };
  let renders = 0, resizes = 0, frame;
  const renderer = { domElement: { addEventListener(type, fn) {
    assert.equal(handlers.has(type), false); handlers.set(type, fn);
  } }, render() { renders++; }, setAnimationLoop(fn) { frame = fn; } };
  const ctx = vm.createContext({ renderer, status, document: { documentElement: { dataset: {} } }, fail(message) {
    status.hidden = false; status.textContent = message;
  }, resize() { resizes++; }, scene: {}, camera: {} });
  vm.runInContext('let dirty = true;\n' + lifecycle, ctx);
  const start = html.indexOf('renderer.setAnimationLoop(() => {');
  vm.runInContext(html.slice(start, html.indexOf('</script>', start)), ctx);
  frame(); assert.equal(renders, 1);
  for (let i = 0; i < 2; i++) {
    let prevented = false;
    handlers.get('webglcontextlost')({ preventDefault() { prevented = true; } });
    assert.equal(prevented, true);
    vm.runInContext('dirty = true', ctx);
    frame(); assert.equal(renders, i + 1);
    handlers.get('webglcontextrestored')();
    assert.equal(status.hidden, true);
    frame(); assert.equal(renders, i + 2);
  }
  assert.equal(resizes, 2);
  assert.equal(handlers.size, 2);
});

for (const failure of ['manifest', 'model', 'unnamed']) {
  test('loader disposes once on ' + failure + ' failure', async () => {
    let disposed = 0, settled = false;
    const ctx = vm.createContext({
      parts: [], document: { documentElement: { classList: { contains: () => false } } },
      DRACOLoader: class { setDecoderPath() { return this; } setDecoderConfig() { return this; } dispose() {
        assert.equal(settled, true); disposed++;
      } },
      GLTFLoader: class { setDRACOLoader() { return this; } async loadAsync() {
        await Promise.resolve(); settled = true;
        if (failure === 'model') throw Error('model failure');
        return { scene: { traverse() {} } };
      } },
      fetch: async () => ({ ok: failure !== 'manifest', status: 404, json: async () => ({ categories: {} }) }),
      DRACO: 'fixture', MODEL: 'fixture', MANIFEST: 'fixture'
    });
    const load = vm.runInContext(loading + '; load', ctx);
    await assert.rejects(load(), /manifest 404|model failure|no named structures/);
    assert.equal(disposed, 1);
  });
}
