import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const require = createRequire(import.meta.url);
const bridgeApi = require("../src/awareness_studio/web/static/unified_workspace_bridge.js");

function jsonResp(payload, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() {
      return payload;
    },
  };
}

test("LIVE state reports real backend counts without fabricated numbers", async () => {
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => {
      if (url === "/ready") return jsonResp({ ready: true });
      if (url === "/command-center/overview") return jsonResp({ data_mode: "artifact_backed", recent_runs: [{}, {}] });
      if (url === "/research-ops/graph") return jsonResp({ nodes: [{}, {}, {}] });
      if (url === "/tools/list") return jsonResp({ tools: [{}] });
      return jsonResp({});
    },
  });
  const state = await bridge.refresh();
  assert.equal(state.sourceState, "LIVE");
  assert.equal(state.standing, "HOLD / CONDITIONAL");
  assert.equal(state.scientific_pass, false);
  assert.equal(state.asankhata_firewall_intact, true);
  assert.equal(state.diagnostic_float_only, true);
  assert.deepEqual(state.counts, { runs: "2", graphNodes: "3", tools: "1" });
});

test("FIXTURE state activates on synthetic or mock overview mode", async () => {
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => {
      if (url === "/ready") return jsonResp({ ready: true });
      if (url === "/command-center/overview") return jsonResp({ data_mode: "synthetic" });
      return jsonResp({});
    },
  });
  const state = await bridge.refresh();
  assert.equal(state.sourceState, "FIXTURE");
  assert.deepEqual(state.counts, { runs: "—", graphNodes: "—", tools: "—" });
});

test("UNAVAILABLE state handles 503 and network errors gracefully", async () => {
  const bridge503 = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => (url === "/ready" ? jsonResp({ ready: false }, 503) : jsonResp({})),
  });
  const s1 = await bridge503.refresh();
  assert.equal(s1.sourceState, "UNAVAILABLE");
  assert.equal(s1.errors.ready, "http_503");

  const bridgeErr = bridgeApi.createWorkspaceBridge({
    fetchImpl: async () => {
      throw new TypeError("offline");
    },
  });
  const s2 = await bridgeErr.refresh();
  assert.equal(s2.sourceState, "UNAVAILABLE");
  assert.equal(s2.errors.ready, "offline");
  assert.deepEqual(s2.counts, { runs: "—", graphNodes: "—", tools: "—" });
});

test("AbortController cancels superseded refresh and stop()", async () => {
  let abortedSignals = 0;
  const pendingResolvers = [];
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (_url, init) =>
      new Promise((resolve, reject) => {
        init.signal.addEventListener("abort", () => {
          abortedSignals += 1;
          const err = new Error("aborted");
          err.name = "AbortError";
          reject(err);
        });
        pendingResolvers.push(() => resolve(jsonResp({ ready: true })));
      }),
  });
  const p1 = bridge.refresh();
  const p2 = bridge.refresh();
  const s1 = await p1;
  assert.equal(s1.lastRefreshAborted, true);
  assert.ok(abortedSignals >= 1);
  bridge.stop();
  await p2;
  assert.equal(bridge.getState().polling, false);
});

test("bounded polling stops automatically at maxCycles", async () => {
  let cleared = false;
  let tickCount = 0;
  const bridge = bridgeApi.createWorkspaceBridge({
    maxCycles: 3,
    pollIntervalMs: 1000,
    setIntervalImpl: () => 42,
    clearIntervalImpl: (id) => {
      if (id === 42) cleared = true;
    },
    isHidden: () => false,
    fetchImpl: async (url) => {
      if (url === "/ready") {
        tickCount += 1;
        return jsonResp({ ready: true });
      }
      return jsonResp({});
    },
  });
  bridge.startPolling();
  // Drain the initial tick invoked by startPolling
  await new Promise((r) => setTimeout(r, 10));
  await bridge.runPollTick();
  await bridge.runPollTick();
  const afterMax = await bridge.runPollTick();
  assert.equal(afterMax, null);
  assert.equal(tickCount, 3);
  assert.equal(bridge.getState().cycleCount, 3);
  assert.equal(bridge.getState().polling, false);
  assert.equal(cleared, true);
});
