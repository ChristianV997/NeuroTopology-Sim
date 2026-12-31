/* Perspective-projected conceptual workflow graph; no anatomical data. */
'use strict';
window.NTSSpatialViewport = (() => {
  const nodes = [
    { id: 'prepare', label: 'Prepare', point: [-1.65, .15, .35] },
    { id: 'compare', label: 'Compare', point: [0, .65, -.65] },
    { id: 'review', label: 'Review', point: [1.65, -.2, .3] }
  ];
  function mount(container, { onSelect } = {}) {
    if (!container || !container.ownerDocument) throw new TypeError('Container required');
    const doc = container.ownerDocument, win = doc.defaultView;
    const canvas = doc.createElement('canvas');
    canvas.tabIndex = 0;
    canvas.style.touchAction = 'pan-y';
    canvas.setAttribute('aria-label', 'Conceptual workflow graph. Arrow keys orbit, plus and minus zoom, Home resets, Enter selects the next node.');
    container.append(canvas);
    let ctx = null;
    try { ctx = canvas.getContext('2d'); } catch (_) { /* fallback below */ }
    let fallback;
    if (!ctx) {
      canvas.hidden = true;
      fallback = doc.createElement('p');
      fallback.textContent = 'Spatial view unavailable. Use the workflow controls to select a node.';
      container.append(fallback);
    }
    const initial = () => ({ yaw: -.25, pitch: .18, zoom: 1 });
    let camera = initial(), selected = null, width = 0, height = 0, projected = [];
    let drag = null, destroyed = false, mode = 'workflow', geometry = null;
    const cleanups = [];
    const listen = (target, name, fn, options) => {
      target.addEventListener(name, fn, options);
      cleanups.push(() => target.removeEventListener(name, fn, options));
    };
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    function project([x, y, z]) {
      const a = x * Math.cos(camera.yaw) + z * Math.sin(camera.yaw);
      const b = -x * Math.sin(camera.yaw) + z * Math.cos(camera.yaw);
      const c = y * Math.cos(camera.pitch) - b * Math.sin(camera.pitch);
      const depth = y * Math.sin(camera.pitch) + b * Math.cos(camera.pitch);
      const scale = Math.min(width / 6.1, height / 3.5) * camera.zoom * 5 / (5 + depth);
      return [width / 2 + a * scale, height / 2 - c * scale, depth];
    }
    function line(a, b, color, weight = 1) {
      const p = project(a), q = project(b);
      ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]);
      ctx.strokeStyle = color; ctx.lineWidth = weight; ctx.stroke();
    }
    function draw() {
      if (!ctx || destroyed || !width || !height) return;
      ctx.clearRect(0, 0, width, height);
      if (mode === 'connectome' && geometry) {
        // A consistent dark instrument field keeps the cyan/amber traces
        // legible in both host themes.
        ctx.fillStyle = '#0b1824';
        ctx.fillRect(0, 0, width, height);
        // Static projected instrument guides, separate from the synthetic mesh.
        for (let i = -6; i <= 6; i++) {
          const n = i * .45;
          line([n, -1.16, -2.7], [n, -1.16, 2.7], 'rgba(65,122,151,.28)');
          line([-2.7, -1.16, n], [2.7, -1.16, n], 'rgba(65,122,151,.28)');
        }
        function ring(radius, y, color) {
          ctx.beginPath();
          for (let i = 0; i <= 96; i++) {
            const t = i * Math.PI * 2 / 96;
            const p = project([radius * Math.cos(t), y, radius * Math.sin(t)]);
            if (i) ctx.lineTo(p[0], p[1]); else ctx.moveTo(p[0], p[1]);
          }
          ctx.strokeStyle = color; ctx.lineWidth = 1; ctx.stroke();
        }
        ring(2.45, -1.1, 'rgba(95,185,215,.55)');
        ring(2.58, -1.1, 'rgba(95,185,215,.22)');
        const projectedPoints = geometry.points.map(project);
        function meshLines(pairs, color, thickness, bucket) {
          ctx.beginPath();
          for (const [a, b] of pairs) {
            const p = projectedPoints[a], q = projectedPoints[b];
            if (!p || !q) continue;
            if (bucket !== undefined && clamp(Math.floor(((p[2] + q[2]) / 2 + 2.5) * 1.2), 0, 5) !== bucket) continue;
            ctx.moveTo(p[0], p[1]); ctx.lineTo(q[0], q[1]);
          }
          ctx.strokeStyle = color; ctx.lineWidth = thickness; ctx.stroke();
        }
        // Paint distant wires first, increasing contrast toward the camera.
        for (let bucket = 5; bucket >= 0; bucket--) {
          const opacity = .29 + (5 - bucket) * .125;
          meshLines(geometry.edges, 'rgba(73,195,231,' + opacity + ')', .6 + (5 - bucket) * .09, bucket);
        }
        meshLines(geometry.links, '#ffbd69', 1.15);
        projected = [];
        return;
      }
      for (let i = -6; i <= 6; i++) {
        const n = i * .45;
        line([n, -.75, -2.7], [n, -.75, 2.7], '#344b60');
        line([-2.7, -.75, n], [2.7, -.75, n], '#344b60');
      }
      line(nodes[0].point, nodes[1].point, '#6194b4', 2);
      line(nodes[1].point, nodes[2].point, '#6194b4', 2);
      projected = nodes.map(node => ({ node, p: project(node.point) }));
      [...projected].sort((a, b) => b.p[2] - a.p[2]).forEach(({ node, p }) => {
        const [x, y] = p, current = selected === node.id;
        ctx.beginPath(); ctx.arc(x, y, current ? 14 : 11, 0, Math.PI * 2);
        ctx.strokeStyle = current ? '#ffbd69' : '#62c5e5'; ctx.lineWidth = 2; ctx.stroke();
        ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2);
        ctx.fillStyle = current ? '#ffbd69' : '#62c5e5'; ctx.fill();
        ctx.font = '600 13px system-ui, sans-serif';
        const w = ctx.measureText(node.label).width + 14;
        const lx = clamp(x - w / 2, 2, Math.max(2, width - w - 2));
        const ly = clamp(y + 18, 2, Math.max(2, height - 23));
        ctx.fillStyle = '#142535'; ctx.fillRect(lx, ly, w, 21);
        ctx.fillStyle = '#e0eaf5'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(node.label, lx + w / 2, ly + 10.5);
      });
    }
    function select(id) {
      if (destroyed || !nodes.some(n => n.id === id)) return false;
      selected = id; draw(); return true;
    }
    function userSelect(id) {
      if (mode !== 'workflow') return;
      const changed = selected !== id;
      if (select(id) && changed && typeof onSelect === 'function') onSelect(id);
    }
    function resize() {
      if (!ctx || destroyed) return;
      const rect = container.getBoundingClientRect();
      width = rect.width; height = rect.height;
      if (!width || !height) return;
      const dpr = Math.min(win.devicePixelRatio || 1, 2);
      canvas.style.width = '100%'; canvas.style.height = '100%'; canvas.style.display = 'block';
      canvas.width = Math.round(width * dpr); canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); draw();
    }
    function zoomBy(factor) {
      if (destroyed || !Number.isFinite(factor) || factor <= 0) return false;
      camera.zoom = clamp(camera.zoom * factor, .55, 2.1); draw(); return true;
    }
    function reset() {
      if (destroyed) return false;
      camera = initial(); draw(); return true;
    }
    function setMode(next) {
      if (destroyed || !ctx || !['workflow', 'connectome'].includes(next)) return false;
      if (next === 'connectome' && !geometry) {
        try {
          const candidate = win.NTSSpatialConnectome?.geometry();
          if (!candidate || !Array.isArray(candidate.points) || !Array.isArray(candidate.edges)
              || !Array.isArray(candidate.links)) return false;
          geometry = candidate;
        } catch (_) { return false; }
      }
      mode = next;
      canvas.setAttribute('aria-label', mode === 'connectome'
        ? 'Synthetic decorative mesh. Arrow keys orbit, plus and minus zoom, Home resets.'
        : 'Conceptual workflow graph. Arrow keys orbit, plus and minus zoom, Home resets, Enter selects the next node.');
      reset();
      return true;
    }
    if (ctx) {
      listen(canvas, 'pointerdown', e => {
        if (e.button !== 0) return;
        drag = { id: e.pointerId, x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY };
        if (canvas.setPointerCapture) canvas.setPointerCapture(e.pointerId);
      });
      listen(canvas, 'pointermove', e => {
        if (!drag || drag.id !== e.pointerId) return;
        camera.yaw += (e.clientX - drag.x) * .008;
        camera.pitch = clamp(camera.pitch + (e.clientY - drag.y) * .008, -1.35, 1.35);
        drag.x = e.clientX; drag.y = e.clientY; draw();
      });
      const end = e => {
        if (!drag || drag.id !== e.pointerId) return;
        if (e.type === 'pointerup' && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 5) {
          const rect = canvas.getBoundingClientRect();
          const hit = projected.find(({ p }) => Math.hypot(p[0] - (e.clientX - rect.left), p[1] - (e.clientY - rect.top)) < 20);
          if (hit) userSelect(hit.node.id);
        }
        drag = null;
      };
      for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) listen(canvas, event, end);
      listen(canvas, 'wheel', e => {
        if (doc.activeElement !== canvas || !e.deltaY) return;
        const next = clamp(camera.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1), .55, 2.1);
        if (next === camera.zoom) return;
        e.preventDefault(); camera.zoom = next; draw();
      }, { passive: false });
      listen(canvas, 'keydown', e => {
        if (e.key === 'Enter' && mode !== 'workflow') return;
        const actions = {
          ArrowLeft: () => { camera.yaw -= .15; }, ArrowRight: () => { camera.yaw += .15; },
          ArrowUp: () => { camera.pitch = clamp(camera.pitch - .15, -1.35, 1.35); },
          ArrowDown: () => { camera.pitch = clamp(camera.pitch + .15, -1.35, 1.35); },
          '+': () => zoomBy(1.15), '=': () => zoomBy(1.15), '-': () => zoomBy(1 / 1.15),
          Home: reset, Enter: () => userSelect(nodes[(nodes.findIndex(n => n.id === selected) + 1) % nodes.length].id)
        };
        if (Object.hasOwn(actions, e.key)) { e.preventDefault(); actions[e.key](); draw(); }
      });
    }
    const observer = win.ResizeObserver ? new win.ResizeObserver(resize) : null;
    if (observer) observer.observe(container);
    else listen(win, 'resize', resize);
    resize();
    function setTouchOrbit(enabled) {
      if (destroyed || !ctx) return false;
      canvas.style.touchAction = enabled ? 'none' : 'pan-y'; return true;
    }
    return { available: Boolean(ctx), select, reset, zoomBy, setMode, setTouchOrbit, destroy() {
      if (destroyed) return;
      destroyed = true;
      if (observer) observer.disconnect();
      cleanups.forEach(fn => fn());
      canvas.remove();
      if (fallback) fallback.remove();
    } };
  }
  return { mount };
})();
