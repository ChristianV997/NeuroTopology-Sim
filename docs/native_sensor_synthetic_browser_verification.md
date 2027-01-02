# Native sensor browser contract

This optional synthetic browser test exercises the mounted FastAPI application
with the workstation test adapter. The unmodified module must reject the
synthetic source. A separate CDP-only module response changes the declared
source and data mode to synthetic and checks that the returned metadata remains
synthetic, unauthenticated and scientifically unpromoted. The shim is never
written to the application or used by normal requests.

Run from the repository root with Node 22+, Chromium and a locally installed
Three.js 0.166.1 package. Set `NTS_E2E_REQUIRE_BROWSER=1`,
`NTS_E2E_BROWSER_BIN` to the browser executable, and `NTS_E2E_THREE_ROOT` to
the package directory. With the Awareness Studio test dependencies installed:

```sh
python -m pytest apps/awareness_studio/tests/integration/test_native_sensor_synthetic_browser.py -q
```

The test serves only loopback application responses and the pinned local Three
modules; other browser requests fail. It checks native EEG rendering, partial
and total missingness, topology rendering and rapid navigation. This is an
explicit test shim, not evidence that the unmodified production path accepts
synthetic provenance. It does not authenticate source data, assess physical
GPU performance or validate a scientific result. HOLD / CONDITIONAL;
`scientific_pass=false`, `asankhata_firewall_intact=true`,
`DIAGNOSTIC_FLOAT_ONLY`.
