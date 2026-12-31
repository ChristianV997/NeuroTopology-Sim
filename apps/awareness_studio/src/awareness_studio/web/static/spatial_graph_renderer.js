/* Bounded Canvas 2D perspective renderer for the spatial research dependency graph.
 * Minimalist dark spaceship aesthetic with graceful HTML fallback when Canvas 2D is unavailable.
 */
'use strict';

(function (globalScope) {
  function _edgeColor(type, highlighted) {
    if (highlighted) return '#f6c453';
    switch (type) {
      case 'workflow_flow':
        return 'rgba(95, 209, 232, 0.72)';
      case 'evidence_support':
        return 'rgba(116, 224, 173, 0.72)';
      case 'evidence_gate':
        return 'rgba(246, 178, 91, 0.78)';
      case 'compute_dependency':
      default:
        return 'rgba(130, 175, 214, 0.62)';
    }
  }

  function _nodeColor(node, selected) {
    if (selected) return '#f6c453';
    if (node.evidenceTier === 'gate') return '#f29f4b';
    if (node.kind === 'cluster') return '#5fd1e8';
    if (node.kind === 'leaf') return '#74e0ad';
    return '#8dc7f5';
  }

  function _distToSegment(px, py, ax, ay, bx, by) {
    const dx = bx - ax;
    const dy = by - ay;
    const len2 = dx * dx + dy * dy;
    if (len2 === 0) return Math.hypot(px - ax, py - ay);
    const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2));
    return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
  }

  function mount(container, callbacks = {}) {
    if (!container || !container.ownerDocument) {
      throw new TypeError('Container element required');
    }
    const doc = container.ownerDocument;
    const win = doc.defaultView;
    const canvas = doc.createElement('canvas');
    canvas.className = 'nts-sge-canvas';
    canvas.tabIndex = 0;
    canvas.setAttribute(
      'aria-label',
      '3D research dependency graph. Drag or use arrow keys to orbit, plus or minus to zoom, Home to reset, 1 2 3 to switch layout modes, click or Enter to inspect.'
    );
    container.append(canvas);

    let ctx = null;
    try { ctx = canvas.getContext('2d'); } catch (_) { ctx = null; }

    let fallbackEl = null;
    if (!ctx) {
      canvas.hidden = true;
      fallbackEl = doc.createElement('div');
      fallbackEl.className = 'nts-sge-fallback';
      fallbackEl.setAttribute('role', 'region');
      fallbackEl.setAttribute('aria-label', 'Accessible graph fallback list');
      container.append(fallbackEl);
    }

    const initialCamera = () => ({ yaw: -0.28, pitch: 0.24, zoom: 1.0 });
    let camera = initialCamera();
    let scene = { nodes: [], edges: [], clusters: [], semanticLevel: 'stage', budget: { maxLabels: 48 } };
    let selectedNodeId = null;
    let selectedEdgeId = null;
    let width = 640;
    let height = 380;
    let projectedNodes = [];
    let projectedEdges = [];
    let drag = null;
    let destroyed = false;

    const cleanups = [];
    function listen(target, type, fn, options) {
      if (!target || typeof target.addEventListener !== 'function') return;
      target.addEventListener(type, fn, options);
      cleanups.push(() => target.removeEventListener(type, fn, options));
    }

    function clamp(v, a, b) {
      return Math.max(a, Math.min(b, v));
    }

    function project(point) {
      const [x, y, z] = point;
      const cy = Math.cos(camera.yaw), sy = Math.sin(camera.yaw);
      const cp = Math.cos(camera.pitch), sp = Math.sin(camera.pitch);
      const a = x * cy + z * sy;
      const b = -x * sy + z * cy;
      const c = y * cp - b * sp;
      const depth = y * sp + b * cp;
      const denom = Math.max(1.2, 6.2 + depth);
      const scale = Math.min(width / 7.2, height / 4.2) * camera.zoom * (5.2 / denom);
      return [width / 2 + a * scale, height / 2 - c * scale, depth];
    }

    function renderFallback() {
      if (!fallbackEl) return;
      const children = [];
      const note = doc.createElement('p');
      note.className = 'nts-sge-fallback-note';
      note.textContent = '3D canvas unavailable — showing accessible structured graph fallback.';
      children.push(note);

      const nodeList = doc.createElement('div');
      nodeList.className = 'nts-sge-fallback-group';
      const nHead = doc.createElement('h4');
      nHead.textContent = 'Visible nodes (' + scene.nodes.length + ')';
      nodeList.append(nHead);
      for (const n of scene.nodes) {
        const btn = doc.createElement('button');
        btn.type = 'button';
        btn.className = 'nts-sge-fallback-item' + (n.id === selectedNodeId ? ' is-selected' : '');
        btn.textContent = '[' + n.stage + '] ' + n.label + (n.childCount ? ' (' + n.childCount + ' sub)' : '');
        btn.addEventListener('click', () => callbacks.onSelectNode && callbacks.onSelectNode(n.id));
        nodeList.append(btn);
      }
      children.push(nodeList);

      const edgeList = doc.createElement('div');
      edgeList.className = 'nts-sge-fallback-group';
      const eHead = doc.createElement('h4');
      eHead.textContent = 'Visible edges (' + scene.edges.length + ')';
      edgeList.append(eHead);
      for (const e of scene.edges) {
        const btn = doc.createElement('button');
        btn.type = 'button';
        btn.className = 'nts-sge-fallback-item' + (e.id === selectedEdgeId ? ' is-selected' : '');
        btn.textContent = e.source + ' -> ' + e.target + ' (' + e.type + ')';
        btn.addEventListener('click', () => callbacks.onSelectEdge && callbacks.onSelectEdge(e.id));
        edgeList.append(btn);
      }
      children.push(edgeList);

      if (typeof fallbackEl.replaceChildren === 'function') {
        fallbackEl.replaceChildren(...children);
      } else {
        while (fallbackEl.firstChild) fallbackEl.removeChild(fallbackEl.firstChild);
        for (const c of children) fallbackEl.append(c);
      }
    }

    function draw() {
      if (destroyed) return;
      if (!ctx) {
        renderFallback();
        return;
      }
      if (!width || !height) return;

      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = '#0b1824';
      ctx.fillRect(0, 0, width, height);

      // Minimalist deck reference grid.
      ctx.strokeStyle = 'rgba(72, 132, 166, 0.2)';
      ctx.lineWidth = 1;
      for (let i = -4; i <= 4; i += 1) {
        const g = i * 0.9;
        const p1 = project([g, -1.2, -3.6]);
        const p2 = project([g, -1.2, 3.6]);
        ctx.beginPath(); ctx.moveTo(p1[0], p1[1]); ctx.lineTo(p2[0], p2[1]); ctx.stroke();
        const p3 = project([-3.6, -1.2, g]);
        const p4 = project([3.6, -1.2, g]);
        ctx.beginPath(); ctx.moveTo(p3[0], p3[1]); ctx.lineTo(p4[0], p4[1]); ctx.stroke();
      }

      // Spatial cluster halos.
      for (const c of scene.clusters || []) {
        const center = project(c.center);
        const r = clamp(c.radius * 32 * camera.zoom, 18, 130);
        ctx.beginPath();
        ctx.ellipse(center[0], center[1], r, r * 0.56, 0, 0, Math.PI * 2);
        ctx.strokeStyle = 'rgba(95, 209, 232, 0.22)';
        ctx.lineWidth = 1;
        ctx.stroke();
      }

      const posMap = new Map();
      projectedNodes = scene.nodes.map(n => {
        const p = project(n.position);
        posMap.set(n.id, p);
        return { node: n, x: p[0], y: p[1], depth: p[2] };
      });

      projectedEdges = [];
      for (const e of scene.edges) {
        const a = posMap.get(e.source);
        const b = posMap.get(e.target);
        if (!a || !b) continue;
        const isHi = e.id === selectedEdgeId || e.source === selectedNodeId || e.target === selectedNodeId;
        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(b[0], b[1]);
        ctx.strokeStyle = _edgeColor(e.type, isHi);
        ctx.lineWidth = isHi ? 2.4 : 1.25;
        ctx.stroke();
        projectedEdges.push({ edge: e, ax: a[0], ay: a[1], bx: b[0], by: b[1] });
      }

      // Depth-sorted painter's order (far to near).
      const ordered = [...projectedNodes].sort((a, b) => b.depth - a.depth);
      const maxLabels = (scene.budget && scene.budget.maxLabels) || 48;
      let labelsDrawn = 0;

      for (const item of ordered) {
        const { node, x, y } = item;
        const isSelected = node.id === selectedNodeId;
        const radius = node.kind === 'cluster' ? 11 : (node.kind === 'leaf' ? 6 : 8.5);
        ctx.beginPath();
        ctx.arc(x, y, isSelected ? radius + 3 : radius, 0, Math.PI * 2);
        ctx.fillStyle = _nodeColor(node, isSelected);
        ctx.fill();
        if (isSelected || node.expanded) {
          ctx.strokeStyle = isSelected ? '#fff2c2' : '#5fd1e8';
          ctx.lineWidth = isSelected ? 2.2 : 1.4;
          ctx.stroke();
        }
        const shouldLabel = isSelected
          || scene.semanticLevel === 'detail'
          || node.kind === 'cluster'
          || (scene.semanticLevel === 'stage' && node.kind === 'module');
        if (shouldLabel && labelsDrawn < maxLabels) {
          ctx.font = node.kind === 'cluster' ? '600 12px system-ui, sans-serif' : '11px system-ui, sans-serif';
          ctx.fillStyle = isSelected ? '#fff2c2' : '#d6eaf5';
          ctx.fillText(node.label, x + radius + 5, y + 4);
          labelsDrawn += 1;
        }
      }
    }

    function resize() {
      const rect = container.getBoundingClientRect ? container.getBoundingClientRect() : { width: 640, height: 380 };
      width = Math.max(240, Math.round(rect.width || 640));
      height = Math.max(220, Math.round(rect.height || 380));
      const dpr = win && win.devicePixelRatio ? clamp(win.devicePixelRatio, 1, 2) : 1;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = width + 'px';
      canvas.style.height = height + 'px';
      if (ctx && typeof ctx.setTransform === 'function') ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      draw();
    }

    function hitTest(px, py) {
      let bestNode = null;
      let bestNodeDist = 18;
      for (const item of projectedNodes) {
        const d = Math.hypot(px - item.x, py - item.y);
        if (d < bestNodeDist) {
          bestNodeDist = d;
          bestNode = item.node;
        }
      }
      if (bestNode) return { kind: 'node', id: bestNode.id };
      let bestEdge = null;
      let bestEdgeDist = 9;
      for (const item of projectedEdges) {
        const d = _distToSegment(px, py, item.ax, item.ay, item.bx, item.by);
        if (d < bestEdgeDist) {
          bestEdgeDist = d;
          bestEdge = item.edge;
        }
      }
      if (bestEdge) return { kind: 'edge', id: bestEdge.id };
      return null;
    }

    listen(canvas, 'pointerdown', ev => {
      drag = { x: ev.clientX, y: ev.clientY, yaw: camera.yaw, pitch: camera.pitch, moved: false };
    });
    listen(canvas, 'pointermove', ev => {
      if (!drag) return;
      const dx = ev.clientX - drag.x;
      const dy = ev.clientY - drag.y;
      if (Math.hypot(dx, dy) > 4) drag.moved = true;
      camera.yaw = drag.yaw + dx * 0.008;
      camera.pitch = clamp(drag.pitch + dy * 0.007, -1.1, 1.1);
      draw();
    });
    listen(canvas, 'pointerup', ev => {
      if (!drag) return;
      const wasClick = !drag.moved;
      drag = null;
      if (!wasClick) return;
      const rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : { left: 0, top: 0 };
      const hit = hitTest(ev.clientX - rect.left, ev.clientY - rect.top);
      if (hit && hit.kind === 'node' && callbacks.onSelectNode) callbacks.onSelectNode(hit.id);
      if (hit && hit.kind === 'edge' && callbacks.onSelectEdge) callbacks.onSelectEdge(hit.id);
    });
    listen(canvas, 'dblclick', ev => {
      const rect = canvas.getBoundingClientRect ? canvas.getBoundingClientRect() : { left: 0, top: 0 };
      const hit = hitTest(ev.clientX - rect.left, ev.clientY - rect.top);
      if (hit && hit.kind === 'node' && callbacks.onToggleExpand) callbacks.onToggleExpand(hit.id);
    });
    listen(canvas, 'wheel', ev => {
      if (typeof ev.preventDefault === 'function') ev.preventDefault();
      const factor = ev.deltaY < 0 ? 1.12 : 1 / 1.12;
      camera.zoom = clamp(camera.zoom * factor, 0.55, 2.8);
      if (callbacks.onZoomChange) callbacks.onZoomChange(camera.zoom);
      draw();
    }, { passive: false });
    listen(canvas, 'keydown', ev => {
      switch (ev.key) {
        case 'ArrowLeft': camera.yaw -= 0.12; draw(); break;
        case 'ArrowRight': camera.yaw += 0.12; draw(); break;
        case 'ArrowUp': camera.pitch = clamp(camera.pitch - 0.1, -1.1, 1.1); draw(); break;
        case 'ArrowDown': camera.pitch = clamp(camera.pitch + 0.1, -1.1, 1.1); draw(); break;
        case '+':
        case '=':
          camera.zoom = clamp(camera.zoom * 1.18, 0.55, 2.8);
          if (callbacks.onZoomChange) callbacks.onZoomChange(camera.zoom);
          draw();
          break;
        case '-':
          camera.zoom = clamp(camera.zoom / 1.18, 0.55, 2.8);
          if (callbacks.onZoomChange) callbacks.onZoomChange(camera.zoom);
          draw();
          break;
        case 'Home':
          camera = initialCamera();
          if (callbacks.onZoomChange) callbacks.onZoomChange(camera.zoom);
          draw();
          break;
        case '1':
          if (callbacks.onModeShortcut) callbacks.onModeShortcut('workflow');
          break;
        case '2':
          if (callbacks.onModeShortcut) callbacks.onModeShortcut('evidence');
          break;
        case '3':
          if (callbacks.onModeShortcut) callbacks.onModeShortcut('computational');
          break;
        case 'Enter':
        case ' ': {
          if (typeof ev.preventDefault === 'function') ev.preventDefault();
          if (scene.nodes.length === 0) break;
          const idx = scene.nodes.findIndex(n => n.id === selectedNodeId);
          const next = scene.nodes[(idx + 1) % scene.nodes.length];
          if (callbacks.onSelectNode) callbacks.onSelectNode(next.id);
          break;
        }
        default:
          break;
      }
    });

    if (win) listen(win, 'resize', resize);
    resize();

    return {
      available: Boolean(ctx),
      update(nextScene, state = {}) {
        scene = nextScene || scene;
        selectedNodeId = state.selectedNodeId ?? null;
        selectedEdgeId = state.selectedEdgeId ?? null;
        draw();
      },
      setZoom(zoom) {
        camera.zoom = clamp(typeof zoom === 'number' && Number.isFinite(zoom) ? zoom : 1, 0.55, 2.8);
        draw();
        return camera.zoom;
      },
      zoomBy(factor) {
        return this.setZoom(camera.zoom * (typeof factor === 'number' ? factor : 1));
      },
      getZoom() {
        return camera.zoom;
      },
      reset() {
        camera = initialCamera();
        draw();
        return camera.zoom;
      },
      destroy() {
        destroyed = true;
        for (const fn of cleanups) fn();
        if (canvas.parentNode) canvas.parentNode.removeChild(canvas);
        if (fallbackEl && fallbackEl.parentNode) fallbackEl.parentNode.removeChild(fallbackEl);
      },
    };
  }

  const api = Object.freeze({ mount });

  if (globalScope && typeof globalScope === 'object') {
    globalScope.NTSSpatialGraphRenderer = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
