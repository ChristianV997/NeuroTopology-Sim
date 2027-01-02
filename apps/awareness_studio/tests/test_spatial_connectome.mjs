import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { runInNewContext } from 'node:vm';

const source = readFileSync(new URL('../src/awareness_studio/web/static/spatial_connectome.js', import.meta.url), 'utf8');

function loadGeometry() {
  const window = {};
  const rejectExternal = () => { throw new Error('External access is forbidden'); };
  runInNewContext(source, { window, fetch: rejectExternal, XMLHttpRequest: rejectExternal, WebSocket: rejectExternal });
  return window.NTSSpatialConnectome.geometry;
}

// Copy across the VM boundary into local arrays for strict comparisons.
const plain = value => JSON.parse(JSON.stringify(value));

test('synthetic geometry is deterministic and returns independent arrays', () => {
  const geometry = loadGeometry();
  const first = geometry();
  const expected = plain(first);
  assert.deepEqual(plain(geometry()), expected);
  assert.deepEqual(plain(loadGeometry()()), expected);
  first.points[0][0] = 100;
  assert.deepEqual(plain(geometry()), expected);
});

test('points are finite, bounded and bilaterally mirrored', () => {
  const { points } = plain(loadGeometry()());
  assert.ok(points.length > 0 && points.length % 2 === 0);
  const half = points.length / 2;
  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    assert.equal(p.length, 3);
    assert.ok(p.every(Number.isFinite));
    assert.ok(Math.abs(p[0]) <= 2.3 && Math.abs(p[1]) <= 1.1 && Math.abs(p[2]) <= 1.5);
    assert.ok(i < half ? p[0] < 0 : p[0] > 0);
    if (i < half) {
      const q = points[i + half];
      assert.equal(p[0], -q[0]);
      assert.equal(p[1], q[1]);
      assert.equal(p[2], q[2]);
    }
  }
});

test('mesh edges and decorative links have valid distinct endpoints', () => {
  const { points, edges, links } = plain(loadGeometry()());
  const half = points.length / 2;
  assert.ok(edges.length > 0 && links.length > 0);
  const seen = new Set();
  for (const [kind, pairs] of [['edge', edges], ['link', links]]) {
    for (const pair of pairs) {
      assert.equal(pair.length, 2);
      const [a, b] = pair;
      assert.ok(Number.isInteger(a) && Number.isInteger(b));
      assert.ok(a >= 0 && b >= 0 && a < points.length && b < points.length && a !== b);
      assert.equal(a < half, kind === 'edge' ? b < half : !(b < half));
      const key = [Math.min(a, b), Math.max(a, b)].join(':');
      assert.ok(!seen.has(key), `duplicate pair ${key}`);
      seen.add(key);
    }
  }
});

