/* Synthetic decorative geometry only. No anatomical or measured data. */
(function (root) {
  "use strict";
  function geometry() {
    const points = [], edges = [], links = [];
    let seed = 81723;
    function random() {
      seed = (1664525 * seed + 1013904223) >>> 0;
      return seed / 4294967296;
    }
    const rows = 23, cols = 44;
    for (let side = 0; side < 2; side++) {
      const sign = side ? 1 : -1, offset = points.length;
      for (let r = 0; r < rows; r++) {
        const lat = -Math.PI / 2 + (r + 1) * Math.PI / (rows + 1);
        for (let c = 0; c < cols; c++) {
          const lon = 2 * Math.PI * c / cols;
          const fold = 1 + 0.064 * Math.sin(9 * lon + 3 * Math.sin(3 * lat))
            * Math.cos(7 * lat) + 0.035 * Math.cos(15 * lon - 5 * lat);
          const u = Math.cos(lat) * Math.cos(lon);
          const x = sign * (0.035 + 0.955 * (1 + u) * fold);
          const y = 0.96 * Math.cos(lat) * Math.sin(lon) * fold;
          const z = 1.36 * Math.sin(lat) * fold;
          points.push([x, y, z]);
          const i = offset + r * cols + c;
          edges.push([i, offset + r * cols + (c + 1) % cols]);
          if (r > 0) edges.push([i - cols, i]);
        }
      }
    }
    // Sparse decorative long-range links, with reproducible endpoint selection.
    const hemisphere = rows * cols;
    const used = new Set();
    for (let k = 0; k < 48; k++) {
      const a = Math.floor(random() * hemisphere);
      const b = hemisphere + Math.floor(random() * hemisphere);
      const key = a + ":" + b;
      if (!used.has(key)) { used.add(key); links.push([a, b]); }
    }
    return { points, edges, links };
  }
  root.NTSSpatialConnectome = Object.freeze({ geometry });
})(typeof window !== "undefined" ? window : globalThis);
