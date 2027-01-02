/* Optional immersive viewer for conceptual scene geometry. No data acquisition. */
'use strict';
window.NTSSpatialXR = (() => {
  function sceneGeometry(mode) {
    if (mode === 'connectome') {
      if (!window.NTSSpatialConnectome) throw new Error('Synthetic geometry unavailable');
      const g = window.NTSSpatialConnectome.geometry();
      return { points: g.points, edges: [...g.edges, ...g.links] };
    }
    return { points: [[-1.65, .15, .35], [0, .65, -.65], [1.65, -.2, .3]], edges: [[0, 1], [1, 2]] };
  }

  async function supported() {
    if (!window.isSecureContext || !navigator.xr) return false;
    try { return await navigator.xr.isSessionSupported('immersive-vr'); } catch (_) { return false; }
  }

  // Invoke directly from a user gesture. No session is created by capability checks.
  function start({ mode = 'workflow', onEnd = () => {}, onError = () => {} } = {}) {
    if (!window.isSecureContext || !navigator.xr) return Promise.reject(new Error('WebXR requires a supported secure context'));
    const requested = navigator.xr.requestSession('immersive-vr', { optionalFeatures: ['local-floor'] });
    return requested.then(async session => {
      let gl, program, buffers = [], shaders = [], ended = false;
      const finish = () => {
        if (ended) return;
        ended = true;
        if (gl) {
          buffers.forEach(b => gl.deleteBuffer(b));
          shaders.forEach(s => gl.deleteShader(s));
          if (program) gl.deleteProgram(program);
        }
        onEnd();
      };
      session.addEventListener('end', finish, { once: true });
      try {
        const canvas = document.createElement('canvas');
        gl = canvas.getContext('webgl', { xrCompatible: true, alpha: false });
        if (!gl) throw new Error('WebGL unavailable');
        if (gl.makeXRCompatible) await gl.makeXRCompatible();
        if (ended) throw new Error('Session ended during initialization');
        const shader = (type, source) => {
          const s = gl.createShader(type);
          if (!s) throw new Error('Shader allocation failed');
          shaders.push(s);
          gl.shaderSource(s, source); gl.compileShader(s);
          if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
            const detail = gl.getShaderInfoLog(s); throw new Error(detail || 'Shader compilation failed');
          }
          return s;
        };
        const vs = shader(gl.VERTEX_SHADER, 'attribute vec3 p; uniform mat4 projection; uniform mat4 view; void main(){gl_Position=projection*view*vec4(p+vec3(0.,1.4,-4.),1.); gl_PointSize=7.;}');
        const fs = shader(gl.FRAGMENT_SHADER, 'precision mediump float; uniform vec4 color; void main(){gl_FragColor=color;}');
        program = gl.createProgram();
        gl.attachShader(program, vs); gl.attachShader(program, fs); gl.linkProgram(program);
        gl.deleteShader(vs); gl.deleteShader(fs); shaders = [];
        if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error('Shader link failed');
        const g = sceneGeometry(mode);
        const points = new Float32Array(g.points.flat());
        const lines = new Float32Array(g.edges.flatMap(([a, b]) => [...g.points[a], ...g.points[b]]));
        const buffer = data => {
          const b = gl.createBuffer(); buffers.push(b);
          gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); return b;
        };
        const pb = buffer(points), lb = buffer(lines);
        const pos = gl.getAttribLocation(program, 'p');
        const proj = gl.getUniformLocation(program, 'projection'), view = gl.getUniformLocation(program, 'view');
        const color = gl.getUniformLocation(program, 'color');
        const layer = new XRWebGLLayer(session, gl);
        session.updateRenderState({ baseLayer: layer });
        const space = await session.requestReferenceSpace('local');
        if (ended) throw new Error('Session ended during initialization');
        const render = (_time, frame) => {
          if (ended) return;
          try {
            session.requestAnimationFrame(render);
            const pose = frame.getViewerPose(space);
            if (!pose) return;
            gl.bindFramebuffer(gl.FRAMEBUFFER, layer.framebuffer);
            gl.clearColor(.035, .065, .095, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
            gl.enable(gl.DEPTH_TEST); gl.useProgram(program); gl.enableVertexAttribArray(pos);
            for (const eye of pose.views) {
              const vp = layer.getViewport(eye);
              gl.viewport(vp.x, vp.y, vp.width, vp.height);
              gl.uniformMatrix4fv(proj, false, eye.projectionMatrix);
              gl.uniformMatrix4fv(view, false, eye.transform.inverse.matrix);
              gl.bindBuffer(gl.ARRAY_BUFFER, lb); gl.vertexAttribPointer(pos, 3, gl.FLOAT, false, 0, 0);
              gl.uniform4f(color, .25, .72, .85, 1); gl.drawArrays(gl.LINES, 0, lines.length / 3);
              gl.bindBuffer(gl.ARRAY_BUFFER, pb); gl.vertexAttribPointer(pos, 3, gl.FLOAT, false, 0, 0);
              gl.uniform4f(color, 1, .72, .36, 1); gl.drawArrays(gl.POINTS, 0, points.length / 3);
            }
          } catch (err) { onError(err); session.end().catch(() => finish()); }
        };
        session.requestAnimationFrame(render);
        return { end: () => session.end() };
      } catch (err) {
        if (!ended) {
          try { await session.end(); } catch (_) { finish(); }
        }
        throw err;
      }
    });
  }
  return { supported, start };
})();
