"""Every front-end page loads in a real browser and shows data.

Skipped unless Playwright is installed, so the offline test suite is unchanged.

    pip install -e ".[web,dev,browser]"
    python -m playwright install chromium
    pytest tests/pages -v

All data shown to the pages is made up (see sample_data.py). Optional settings:
    NTS_PAGE_LIBS   a node_modules folder to serve the chart and 3D libraries from,
                    for machines that cannot reach the public CDNs
    NTS_PAGE_SHOTS  a folder to save one screenshot per page in
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from . import sample_data  # noqa: E402

STATIC = Path(__file__).resolve().parents[2] / "src" / "awareness_studio" / "web" / "static"
TIMEOUT_MS = 45_000

# Pages with their own address. Any other page is opened from /static/.
ROUTES = {
    "3d_cortex_viewer.html": "/cortex",
    "command_center.html": "/command-center",
    "fmri_connectome.html": "/fmri-connectome",
    "holo_atlas.html": "/holo-atlas",
    "index.html": "/",
    "mapper_graph.html": "/mapper-graph",
    "unified_atlas.html": "/atlas",
    "volume_viewer.html": "/volumetric",
    "vortex_field.html": "/vortex-field",
}


# ── What "shows data" means for each page ────────────────────────────────────

def _see(page, selector: str, pattern: str) -> None:
    expect(page.locator(selector).first).to_contain_text(re.compile(pattern), timeout=TIMEOUT_MS)


def _no_error_box(page, selector: str) -> None:
    assert page.locator(selector).count() == 0, page.locator(selector).first.inner_text()


def _drawn(page, selector: str) -> None:
    """A 2D canvas has something painted on it."""
    page.wait_for_function(
        """(selector) => {
            const canvas = document.querySelector(selector);
            if (!canvas) return false;
            const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
            for (let i = 3; i < pixels.length; i += 4) if (pixels[i]) return true;
            return false;
        }""",
        arg=selector,
        timeout=TIMEOUT_MS,
    )


def check_index(page):
    _see(page, "#simulations .report-row", r"\S")
    _see(page, "#metrics .metric", r"\d")


def check_command_center(page):
    _see(page, "#backend-pill", "ARTIFACT-BACKED|BACKEND ONLINE")
    _see(page, "#cc-root h2", r"\S")
    _no_error_box(page, "#cc-root .notice--err")


def check_atlas(page):
    expect(page.locator("#ua-stats")).to_contain_text("total subjects", ignore_case=True, timeout=TIMEOUT_MS)
    expect(page.locator("#ua-stats")).not_to_contain_text("data unavailable", timeout=TIMEOUT_MS)
    frame = page.frame_locator("#panel-vortex iframe")
    expect(frame.locator("#vf-subject option")).to_have_count(1 + len(sample_data.SUBJECTS), timeout=TIMEOUT_MS)


def check_holo_atlas(page):
    _see(page, "#ha-readout", "condition=")
    _see(page, "#ha-waveform-title", sample_data.SUBJECTS[0])
    slider = page.locator("#ha-wave-position")
    if slider.count():  # the scrolling signal viewer: 8 s of made-up signal, 4 s on screen
        expect(slider).to_have_attribute("max", "4.0", timeout=TIMEOUT_MS)
        slider.fill("3.5")
        _see(page, "#ha-wave-time", r"3\.5.7\.5 s of 8\.0 s")
    _drawn(page, "#ha-waveform-chart")
    _no_error_box(page, ".ha-error")


def check_vortex_field(page):
    expect(page.locator("#vf-subject option")).to_have_count(1 + len(sample_data.SUBJECTS), timeout=TIMEOUT_MS)
    _see(page, "#vf-qabs-live", r"\d")
    _no_error_box(page, ".vf-error")


def check_mapper_graph(page):
    _see(page, "#mg-graph-stats", "4 nodes")
    expect(page.locator("#mg-graph canvas")).to_be_visible(timeout=TIMEOUT_MS)
    _no_error_box(page, ".mg-error")


def check_fmri_connectome(page):
    _see(page, "#fc-graph-stats", "1 / 1 subjects")
    _see(page, "#fc-stats-table", "betti1")
    expect(page.locator("#fc-graph canvas")).to_be_visible(timeout=TIMEOUT_MS)
    _no_error_box(page, ".fc-error")


def check_volumetric(page):
    _see(page, "#vv-status", "loaded .* 3 real acquired timepoints")


def check_cortex(page):
    _see(page, "#status", "6 empirical telemetry frames")
    _see(page, "#metrics", "awake")
    expect(page.locator("#persistence-plot .plot-container")).to_be_visible(timeout=TIMEOUT_MS)


def check_chatgpt_command_center(page):
    _see(page, "#app", "Level T telemetry")
    _see(page, "#app .row", "awake")


def check_rhythm_lessons(page):
    _drawn(page, "#l1-canvas")
    _see(page, "#l2-readout", r"Agreement right now: \d")
    page.locator("#l4-leak").fill("0.9")
    _see(page, "#l4-readout", r"sensors: 0\.[7-9]")


def check_anything_else(page):
    """A page without its own check must at least put text on the screen."""
    page.wait_for_function("() => document.body.innerText.trim().length > 40", timeout=TIMEOUT_MS)


CHECKS = {
    "3d_cortex_viewer.html": check_cortex,
    "chatgpt_command_center.html": check_chatgpt_command_center,
    "command_center.html": check_command_center,
    "fmri_connectome.html": check_fmri_connectome,
    "holo_atlas.html": check_holo_atlas,
    "index.html": check_index,
    "mapper_graph.html": check_mapper_graph,
    "rhythm_lessons.html": check_rhythm_lessons,
    "unified_atlas.html": check_atlas,
    "volume_viewer.html": check_volumetric,
    "vortex_field.html": check_vortex_field,
}

# The ChatGPT card is handed its data by the host instead of fetching it.
CHATGPT_HOST = {
    "toolOutput": {
        "dataset": "ds005620",
        "status": "available",
        "data_quality": {"subject_count": 1, "window_count": 6, "warning_window_count": 0},
        "state_summaries": [{"task_label": "awake", "q_net_mean": 0.001, "f_dress_mean": 0.002}],
    }
}


# ── Browser ──────────────────────────────────────────────────────────────────

def _local_library(url: str, libs: Path) -> Path | None:
    """The file in `libs` that stands in for a CDN address, at the same version."""
    match = re.match(r"https://cdn\.jsdelivr\.net/npm/((?:@[^/]+/)?[^@/]+)@([^/]+)/(.+)", url)
    if match:
        name, version, rest = match.groups()
    else:
        match = re.match(r"https://cdn\.plot\.ly/plotly-(\d[\d.]*)\.min\.js", url)
        if not match:
            return None
        name, version, rest = "plotly.js-dist-min", match.group(1), "plotly.min.js"
    package = json.loads((libs / name / "package.json").read_text(encoding="utf-8"))
    assert package["version"] == version, f"{url}: the local copy of {name} is {package['version']}"
    return libs / name / rest


def open_and_check(browser, base_url: str, name: str) -> None:
    """Open one page, run its check, and fail on anything that went wrong on the way."""
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    problems: list[str] = []
    try:
        libs = os.getenv("NTS_PAGE_LIBS")
        if libs:
            def serve(route):
                path = _local_library(route.request.url, Path(libs))
                if path is None or not path.is_file():
                    route.abort()
                    return
                route.fulfill(path=str(path), content_type="text/javascript",
                              headers={"Access-Control-Allow-Origin": "*"})

            context.route(re.compile(r"^https://cdn\."), serve)
        if name == "chatgpt_command_center.html":
            context.add_init_script(f"window.openai = {json.dumps(CHATGPT_HOST)};")
        page = context.new_page()
        page.on("pageerror", lambda error: problems.append(f"script error: {error}"))
        page.on("response", lambda response: response.status >= 400 and not response.url.endswith("/favicon.ico")
                and problems.append(f"{response.status} {response.url}"))
        page.on("requestfailed", lambda request: request.failure != "net::ERR_ABORTED"
                and problems.append(f"did not load: {request.url} ({request.failure})"))

        page.goto(base_url + ROUTES.get(name, f"/static/{name}"), wait_until="load", timeout=TIMEOUT_MS)
        try:
            CHECKS.get(name, check_anything_else)(page)
        except Exception as error:
            raise AssertionError("\n".join([f"{name}: {error}", *problems])) from error
        finally:
            shots = os.getenv("NTS_PAGE_SHOTS")
            if shots:
                Path(shots).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(shots) / f"{Path(name).stem}.png"), timeout=TIMEOUT_MS)
        assert not problems, f"{name}:\n" + "\n".join(problems)
    finally:
        context.close()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    """The real web app on a local port, reading only made-up data."""
    pytest.importorskip("fastapi")
    uvicorn = pytest.importorskip("uvicorn")
    from awareness_studio.integrations import neurotopology_results
    from awareness_studio.web.app import app

    data = tmp_path_factory.mktemp("page-data")
    sample_data.write_cohort(data / "pitnn_cohort")
    sample_data.write_connectomes(data / "ds005917", data / "ds006644_labeled")
    sample_data.write_volume(data / "ds000245")
    sample_data.write_level_t(data / "ds005620")

    patch = pytest.MonkeyPatch()
    patch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(data / "pitnn_cohort"))
    patch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(data / "ds005620"))
    adapter = neurotopology_results._adapter()
    assert adapter is not None, "run these from a full repository checkout"
    patch.setattr(adapter, "DEFAULT_DS005917_ROOT", data / "ds005917")
    patch.setattr(adapter, "DEFAULT_DS006644_LABELED_ROOT", data / "ds006644_labeled")
    patch.setattr(adapter, "DEFAULT_DS000245_ROOT", data / "ds000245")

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        assert thread.is_alive() and time.monotonic() < deadline, "the web app did not start"
        time.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(timeout=30)
        patch.undo()


def launch(playwright):
    # Software WebGL, so the 3D pages draw on machines with no graphics card.
    return playwright.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])


@pytest.fixture(scope="module")
def browser(site):
    with sync_playwright() as playwright:
        chromium = launch(playwright)
        yield chromium
        chromium.close()


@pytest.mark.parametrize("name", sorted(path.name for path in STATIC.glob("*.html")))
def test_page_loads_and_shows_data(site, browser, name):
    open_and_check(browser, site, name)
