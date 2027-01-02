# Local renderer dependencies

The unified atlas uses the unmodified Three.js 0.166.1 ES module, OrbitControls,
GLTFLoader, DRACOLoader and BufferGeometryUtils from the published npm package.
Three.js is MIT licensed (see `three-0.166.1/LICENSE`).

The unmodified glTF Draco JavaScript decoder is from the same package's
`examples/jsm/libs/draco/gltf/draco_decoder.js`. Its upstream license and
third-party notices are in `draco-gltf-0.166.1/LICENSE.txt`. The decoder is
loaded locally in JavaScript mode; no CDN or WASM download is required.

Source: https://github.com/mrdoob/three.js/tree/r166/examples/jsm/libs/draco
and https://github.com/google/draco/blob/1.5.7/LICENSE .
These dependencies provide display functionality only. They do not establish
registration or scientific validity.

SHA-256 of the copied decoder:
`8625489da79a805f4f2a7d511c3e52d8b4085608a9d2a4d5f4f9de5db0aea04f`.
