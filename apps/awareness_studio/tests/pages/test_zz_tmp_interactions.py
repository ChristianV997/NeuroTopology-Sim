"""TEMPORARY browser checks for the guided tours (#637) and Command Centre changes (#552).

Lives on a throwaway branch only and is not meant to be merged. Made-up data only.
Each check reports what it saw as a GitHub annotation.
"""
from __future__ import annotations

import contextlib
import json
import re

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect  # noqa: E402

from .test_pages_load import TIMEOUT_MS, browser, site  # noqa: E402,F401

WORKSPACES = ["overview", "atlas", "workbench", "agents", "graph"]


def _annotate(capsys, level: str, title: str, lines: list[str]) -> None:
    body = "\n".join(lines)[:3500].replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    with capsys.disabled():
        print(f"\n::{level} title={title}::{body}")


@contextlib.contextmanager
def checking(capsys, browser, title: str, viewport=(1280, 900)):
    context = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, accept_downloads=True)
    page = context.new_page()
    page.set_default_timeout(TIMEOUT_MS)
    problems: list[str] = []
    facts: list[str] = []
    page.on("pageerror", lambda e: problems.append(f"script error: {e}"))
    page.on("console", lambda m: m.type == "error" and problems.append(f"console error: {m.text}"))
    page.on("response", lambda r: r.status >= 400 and not r.url.endswith("/favicon.ico")
            and problems.append(f"{r.status} {r.url}"))
    try:
        yield page, facts
    except Exception as error:
        _annotate(capsys, "error", title, [str(error)[:1800], "--- seen before failing", *facts,
                                           "--- page problems", *problems])
        raise
    else:
        level = "error" if problems else "notice"
        _annotate(capsys, level, title, [*facts, f"page problems: {len(problems)}", *problems])
        assert not problems, problems
    finally:
        context.close()


def test_guided_tours(site, browser, capsys):
    with checking(capsys, browser, "637 guided tours") as (page, facts):
        page.goto(site + "/static/brain_anatomy.html")
        expect(page.locator("#status")).to_be_hidden(timeout=180_000)
        expect(page.locator("#tour-row")).to_be_visible()
        tours = page.evaluate("fetch('/static/anatomy/tours.json').then(r => r.json())")["tours"]
        offered = page.locator("#tour option").evaluate_all("o => o.map(x => x.value).filter(Boolean)")
        assert offered == [t["id"] for t in tours], offered
        card = page.locator("#card")
        canvas = page.locator("canvas").first
        for tour in tours:
            page.locator("#tour").select_option(tour["id"])
            previous = None
            changed = 0
            for index, step in enumerate(tour["steps"]):
                expect(card.locator("b")).to_have_text(step["title"])
                expect(card).to_contain_text(f"step {index + 1} of {len(tour['steps'])}")
                page.wait_for_timeout(700)
                picture = canvas.screenshot()
                if previous is not None and picture != previous:
                    changed += 1
                previous = picture
                if index < len(tour["steps"]) - 1:
                    card.get_by_role("button", name="Next").click()
            expect(card.get_by_role("button", name="Next")).to_be_disabled()
            card.get_by_role("button", name="Back").click()
            expect(card.locator("b")).to_have_text(tour["steps"][-2]["title"])
            card.get_by_role("button", name="End tour").click()
            expect(card).to_be_hidden()
            expect(page.locator("#tour")).to_have_value("")
            facts.append(f"{tour['id']}: {len(tour['steps'])} steps shown; picture changed on "
                         f"{changed} of {len(tour['steps']) - 1} moves; Back and End tour work")
        # Choosing another control during a tour ends it cleanly.
        page.locator("#tour").select_option(tours[0]["id"])
        page.locator("#reset").click()
        expect(card).to_be_hidden()
        expect(page.locator("#tour")).to_have_value("")
        facts.append("Reset during a tour ends it")


def test_tours_on_phone(site, browser, capsys):
    with checking(capsys, browser, "637 tours on a phone screen", viewport=(390, 844)) as (page, facts):
        page.goto(site + "/static/brain_anatomy.html")
        expect(page.locator("#status")).to_be_hidden(timeout=180_000)
        page.locator("#tour").select_option("memory")
        card = page.locator("#card")
        expect(card).to_be_visible()
        card.get_by_role("button", name="Next").click()
        expect(card).to_contain_text("step 2 of")
        width = page.evaluate("document.documentElement.scrollWidth")
        box = card.bounding_box()
        canvas = page.locator("canvas").first.bounding_box()
        facts.append(f"page width {width} of 390; tour card {box}; 3D view {canvas}")


def test_palette_and_links(site, browser, capsys):
    with checking(capsys, browser, "552 jump box and page links") as (page, facts):
        page.goto(site + "/command-center")
        expect(page.locator("#cc-root h2").first).to_be_visible()
        dialog = page.locator("#palette-dialog")
        page.keyboard.press("Control+k")
        expect(dialog).to_be_visible()
        page.locator("#palette-input").fill("workbench")
        page.keyboard.press("Enter")
        expect(dialog).to_be_hidden()
        expect(page).to_have_url(re.compile(r"#workbench$"))
        page.wait_for_timeout(600)
        expect(dialog).to_be_hidden()
        facts.append("Ctrl+K, type, Enter goes to the section and closes")
        page.locator("#btn-palette").click()
        expect(dialog).to_be_visible()
        page.locator("#palette-input").fill("zzzzzz")
        expect(page.locator("#palette-list")).to_contain_text("No matching commands")
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        presses = 1
        if dialog.is_visible():
            typed = page.locator("#palette-input").input_value()
            facts.append(f"after one Escape the box is still open; typed text left: {typed!r}")
            page.keyboard.press("Escape")
            presses = 2
        expect(dialog).to_be_hidden()
        facts.append(f"Jump button opens, no-match message shows; Escape presses needed with text typed: {presses}")
        page.wait_for_timeout(400)
        page.locator("#btn-palette").click()
        expect(dialog).to_be_visible()
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        facts.append("with nothing typed, one Escape closes it")
        for name in WORKSPACES:
            page.locator(f"button[data-workspace='{name}']").click()
            expect(page).to_have_url(re.compile(rf"#{name}(/[a-z0-9-]+)?$"))
        facts.append("all five sections set the address")
        for name in ["workbench", "agents", "graph"]:
            page.goto(site + f"/command-center#{name}")
            page.reload()
            expect(page.locator(f"button[data-workspace='{name}']")).to_have_class(re.compile("active"))
        facts.append("opening a section address directly lands on that section")


def test_theme_reaches_viewer(site, browser, capsys):
    with checking(capsys, browser, "552 theme switch in the brain viewer") as (page, facts):
        loads: list[str] = []
        page.on("request", lambda r: r.resource_type == "document" and "holo-atlas" in r.url and loads.append(r.url))
        page.goto(site + "/command-center#atlas/holo-atlas")
        inner = page.frame_locator(".atlas-frame").first.locator("html")
        expect(inner).to_have_attribute("data-theme", re.compile("dark|light"))
        page.wait_for_timeout(1500)
        before = len(loads)
        page.locator("#theme-light").click()
        expect(inner).to_have_attribute("data-theme", "light")
        page.locator("#theme-dark").click()
        expect(inner).to_have_attribute("data-theme", "dark")
        facts.append(f"viewer follows Dark/Ivory; viewer reloads caused by switching: {len(loads) - before}")


def test_signal_sandbox(site, browser, capsys):
    with checking(capsys, browser, "552 made-up signal play and download") as (page, facts):
        page.goto(site + "/command-center#workbench")
        box = page.locator("#synth-waveform-box")
        expect(box).to_be_visible()
        expect(page.locator("#cc-root")).to_contain_text(re.compile("synthetic", re.I))
        play = page.locator("#btn-synth-play")
        still = box.inner_html()
        play.click()
        page.wait_for_timeout(900)
        assert box.inner_html() != still, "Play did not move the signal"
        expect(play).to_have_text("Pause")
        play.click()
        paused = box.inner_html()
        page.wait_for_timeout(600)
        assert box.inner_html() == paused, "Pause did not stop the signal"
        facts.append("Play moves the signal and Pause stops it")
        with page.expect_download() as download:
            page.locator("#btn-synth-download").click()
        data = json.loads(open(download.value.path(), encoding="utf-8").read())
        flags = {k: v for k, v in data.items() if not isinstance(v, (dict, list))}
        facts.append(f"downloaded {download.value.suggested_filename}; top-level values {flags}")
        play.click()
        page.locator("button[data-workspace='overview']").click()
        page.wait_for_timeout(500)
        facts.append("leaving the section while playing raised nothing")


def test_agents_tools(site, browser, capsys):
    with checking(capsys, browser, "552 tools list and Airtable practice run") as (page, facts):
        page.goto(site + "/command-center#agents")
        with page.expect_response(re.compile(r"/tools/list")) as tools:
            page.locator("#btn-load-tools").click()
        facts.append(f"tools list answered {tools.value.status}")
        with page.expect_response(re.compile(r"/airtable/sync/runs")) as sync:
            page.locator("#btn-airtable-dry").click()
        assert "allow_write=false" in sync.value.url, sync.value.url
        body = sync.value.json()
        facts.append(f"Airtable practice run answered {sync.value.status}; dry_run={body.get('dry_run')}; "
                     f"keys={sorted(body)}")
        page.wait_for_timeout(500)
        facts.append("tiles: " + " | ".join(t.replace("\n", " ") for t in
                                            page.locator(".kpi-cell").all_inner_texts()[-4:]))


def test_concept_graph(site, browser, capsys):
    with checking(capsys, browser, "552 concept graph drag, zoom, reset") as (page, facts):
        page.goto(site + "/command-center#graph")
        svg = page.locator(".graph-stage svg")
        expect(svg).to_be_visible()
        page.wait_for_timeout(800)
        svg.scroll_into_view_if_needed()
        start = svg.get_attribute("viewBox")
        box = svg.bounding_box()
        page.mouse.move(box["x"] + 6, box["y"] + 6)
        page.mouse.wheel(0, -200)
        page.wait_for_timeout(300)
        zoomed = svg.get_attribute("viewBox")
        assert zoomed != start, "wheel did not zoom"
        page.mouse.down()
        page.mouse.move(box["x"] + 120, box["y"] + 90, steps=5)
        page.mouse.up()
        panned = svg.get_attribute("viewBox")
        assert panned != zoomed, "drag did not pan"
        page.locator("#zoom-reset").click()
        expect(page.locator(".graph-stage svg")).to_have_attribute("viewBox", start)
        facts.append(f"wheel zooms, drag pans, Reset restores; nodes {page.locator('.graph-node').count()}")
        before = page.locator("#cc-root").inner_text()
        page.locator(".graph-node").nth(1).click()
        page.wait_for_timeout(400)
        facts.append(f"clicking a node changes the page text: {page.locator('#cc-root').inner_text() != before}")


def test_command_centre_on_phone(site, browser, capsys):
    with checking(capsys, browser, "552 command centre on a phone screen", viewport=(390, 844)) as (page, facts):
        page.goto(site + "/command-center")
        expect(page.locator("#cc-root h2").first).to_be_visible()
        widths = {}
        for name in WORKSPACES:
            page.goto(site + f"/command-center#{name}")
            page.reload()
            page.wait_for_timeout(1200)
            widths[name] = page.evaluate("document.documentElement.scrollWidth")
        facts.append(f"page width by section (screen is 390): {widths}")
        page.locator("#btn-menu").click()
        expect(page.locator("button[data-workspace='graph']")).to_be_visible()
        facts.append("Menu button shows the sections")
