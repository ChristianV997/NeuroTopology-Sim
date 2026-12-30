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

test("ARTIFACT_BACKED state reports real backend counts and never emits LIVE", async () => {
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => {
      if (url === "/ready") return jsonResp({ ready: true, static_assets_ready: true });
      if (url === "/command-center/overview") {
        return jsonResp({ data_mode: "artifact_backed", recent_runs: [{}, {}], scientific_pass: false });
      }
      if (url === "/research-ops/graph") return jsonResp({ nodes: [{}, {}, {}], counts: { nodes: 3 } });
      if (url === "/tools/list") return jsonResp({ tools: [{}], enabled: true, allowlist: [] });
      return jsonResp({});
    },
  });
  const state = await bridge.refresh();
  assert.equal(state.sourceState, "ARTIFACT_BACKED");
  assert.notEqual(state.sourceState, "LIVE");
  assert.equal(state.standing, "HOLD / CONDITIONAL");
  assert.equal(state.scientific_pass, false);
  assert.equal(state.asankhata_firewall_intact, true);
  assert.equal(state.diagnostic_float_only, true);
  assert.deepEqual(state.counts, { runs: "2", graphNodes: "3", tools: "1" });
});

test("HTTP 200 with data_mode='unavailable' classifies as UNAVAILABLE (never LIVE)", async () => {
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => {
      if (url === "/ready") return jsonResp({ ready: true });
      if (url === "/command-center/overview") {
        return jsonResp({ data_mode: "unavailable", recent_runs: [], scientific_pass: false });
      }
      return jsonResp({});
    },
  });
  const state = await bridge.refresh();
  assert.equal(state.sourceState, "UNAVAILABLE");
  assert.deepEqual(state.counts, { runs: "0", graphNodes: "—", tools: "—" });
});

test("HTTP 200 with unknown, missing, or non-string data_mode classifies as UNKNOWN", async () => {
  for (const overviewPayload of [
    { data_mode: "custom_unverified" },
    {},
    { data_mode: "" },
    { data_mode: 123 },
  ]) {
    const bridge = bridgeApi.createWorkspaceBridge({
      fetchImpl: async (url) => {
        if (url === "/ready") return jsonResp({ ready: true });
        if (url === "/command-center/overview") return jsonResp(overviewPayload);
        return jsonResp({});
      },
    });
    const state = await bridge.refresh();
    assert.equal(state.sourceState, "UNKNOWN", `payload=${JSON.stringify(overviewPayload)}`);
  }
});

test("FIXTURE state activates on synthetic, mock, or is_synthetic payloads", async () => {
  for (const overviewPayload of [
    { data_mode: "synthetic" },
    { data_mode: "mock" },
    { data_mode: "artifact_backed", is_synthetic: true },
  ]) {
    const bridge = bridgeApi.createWorkspaceBridge({
      fetchImpl: async (url) => {
        if (url === "/ready") return jsonResp({ ready: true });
        if (url === "/command-center/overview") return jsonResp(overviewPayload);
        return jsonResp({});
      },
    });
    const state = await bridge.refresh();
    assert.equal(state.sourceState, "FIXTURE");
  }
});

test("malformed JSON and non-object JSON roots fail closed as UNAVAILABLE", async () => {
  const bridgeSyntax = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => {
      if (url === "/ready") return jsonResp({ ready: true });
      if (url === "/command-center/overview") {
        return {
          ok: true,
          status: 200,
          async json() {
            throw new SyntaxError("Unexpected token <");
          },
        };
      }
      return jsonResp({});
    },
  });
  const sSyntax = await bridgeSyntax.refresh();
  assert.equal(sSyntax.sourceState, "UNAVAILABLE");
  assert.equal(sSyntax.errors.overview, "malformed_json");

  for (const badRoot of [null, [], "not-an-object", 42]) {
    const bridgeRoot = bridgeApi.createWorkspaceBridge({
      fetchImpl: async (url) => {
        if (url === "/ready") return jsonResp({ ready: true });
        if (url === "/command-center/overview") return jsonResp(badRoot);
        return jsonResp({});
      },
    });
    const sRoot = await bridgeRoot.refresh();
    assert.equal(sRoot.sourceState, "UNAVAILABLE");
    assert.equal(sRoot.errors.overview, "malformed_json");
  }
});

test("partial outages preserve valid counts and record per-endpoint errors", async () => {
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (url) => {
      if (url === "/ready") return jsonResp({ ready: true });
      if (url === "/command-center/overview") {
        return jsonResp({ data_mode: "artifact_backed", recent_runs: [{}] });
      }
      if (url === "/research-ops/graph") return jsonResp({}, 500);
      if (url === "/tools/list") throw new TypeError("network_down");
      return jsonResp({});
    },
  });
  const state = await bridge.refresh();
  assert.equal(state.sourceState, "ARTIFACT_BACKED");
  assert.deepEqual(state.counts, { runs: "1", graphNodes: "—", tools: "—" });
  assert.equal(state.errors.graph, "http_500");
  assert.equal(state.errors.tools, "network_down");
});

test("UNAVAILABLE state handles 503 and offline rejections gracefully", async () => {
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
  const bridge = bridgeApi.createWorkspaceBridge({
    fetchImpl: async (_url, init) =>
      new Promise((_resolve, reject) => {
        init.signal.addEventListener("abort", () => {
          abortedSignals += 1;
          const err = new Error("aborted");
          err.name = "AbortError";
          reject(err);
        });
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

test("bounded polling skips hidden tabs and stops automatically at maxCycles", async () => {
  let cleared = false;
  let tickCount = 0;
  let hidden = false;
  const bridge = bridgeApi.createWorkspaceBridge({
    maxCycles: 3,
    pollIntervalMs: 1000,
    setIntervalImpl: () => 42,
    clearIntervalImpl: (id) => {
      if (id === 42) cleared = true;
    },
    isHidden: () => hidden,
    fetchImpl: async (url) => {
      if (url === "/ready") {
        tickCount += 1;
        return jsonResp({ ready: true });
      }
      if (url === "/command-center/overview") {
        return jsonResp({ data_mode: "unavailable", recent_runs: [] });
      }
      return jsonResp({});
    },
  });
  bridge.startPolling();
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(tickCount, 1);

  // Hidden tab tick must not fire fetch or increment cycleCount
  hidden = true;
  const skipped = await bridge.runPollTick();
  assert.equal(skipped, null);
  assert.equal(tickCount, 1);
  assert.equal(bridge.getState().cycleCount, 1);

  // Visible again -> completes remaining 2 cycles and stops
  hidden = false;
  await bridge.runPollTick();
  await bridge.runPollTick();
  const afterMax = await bridge.runPollTick();
  assert.equal(afterMax, null);
  assert.equal(tickCount, 3);
  assert.equal(bridge.getState().cycleCount, 3);
  assert.equal(bridge.getState().polling, false);
  assert.equal(cleared, true);
});
