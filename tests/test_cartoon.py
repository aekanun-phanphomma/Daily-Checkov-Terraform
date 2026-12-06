"""The cartoon theme (docs/redesign/PLAN.md): tokens, fonts, mascot, layouts."""

import json
import re
from pathlib import Path

import pytest

import icons
from cartoon import build, code_rows, highlight, split_accent, Typist
from mascot import PARTS_DIR, compose, part, pose_parts, still
from render import (_OVERFLOW, DURATION, FONTS_DIR, HEIGHT, STILL_AT, THEMES, WIDTH,
                    FontFallback, font_faces, load_fonts, render_html)

FIXTURE = Path(__file__).parent / "fixtures" / "s3"
DIAGRAM = json.loads((FIXTURE / "diagram.json").read_text())
CONTENT = json.loads((FIXTURE / "content.json").read_text())
RULE = {"id": "CKV_AWS_53", "cloud": "aws", "resource": "aws_s3_bucket_public_access_block",
        "topic": "public-exposure"}
CARTOON = THEMES["cartoon"]
LAYOUTS = sorted(CARTOON["layouts"])


def html_for(layout="spot", series=7, **spec):
    return render_html({**DIAGRAM, "layout": layout, **spec}, RULE, theme="cartoon",
                       series=series, content=CONTENT)


@pytest.fixture(autouse=True)
def no_vendor_icons(tmp_path, monkeypatch):
    monkeypatch.setattr(icons, "VENDOR_DIR", tmp_path)


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_page(browser, html: str):
    page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
    page.set_content(html, wait_until="load")
    load_fonts(page)
    return page


# ---- phase 1: tokens and fonts ---------------------------------------------

def test_every_type_role_uses_an_embedded_font():
    embedded = {(f["family"], f["weight"]) for f in CARTOON["fonts"]}
    for role, shorthand in CARTOON["type"].items():
        m = re.match(r'(\d+) \S+ "([^"]+)"$', shorthand)
        assert m, f"type.{role} is not 'weight size/line \"Family\"': {shorthand}"
        assert (m.group(2), int(m.group(1))) in embedded, f"type.{role} has no @font-face"
    for f in CARTOON["fonts"]:
        assert (FONTS_DIR / f["file"]).exists(), f["file"]


def test_fonts_are_embedded_not_linked():
    html = html_for()
    assert html.count("data:font/woff2;base64,") == len(CARTOON["fonts"])
    assert ".woff2)" not in html          # no relative url() that set_content cannot resolve


def test_every_font_face_loads_and_is_used(browser):
    page = open_page(browser, html_for())     # load_fonts raises FontFallback on a failed face
    used = page.evaluate("""() => ['h1', '.sub', '.badge', '.cta', '.src', '.codewin pre', '.bubble']
      .map(sel => { const s = getComputedStyle(document.querySelector(sel));
        return [sel, s.fontFamily, document.fonts.check(s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily)]; })""")
    for sel, family, available in used:
        assert available, f"{sel} renders {family} with a fallback font"
    assert {u[1].strip('"') for u in used} == {"Fredoka", "Nunito", "JetBrains Mono"}
    page.close()


def test_a_broken_font_is_an_error_not_a_fallback(browser):
    good = font_faces("cartoon")[0]["uri"]
    page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
    page.set_content(html_for().replace(good, "data:font/woff2;base64,AAAA", 1))
    with pytest.raises(FontFallback, match="Fredoka 600"):
        load_fonts(page)
    page.close()


def test_tokens_reach_the_page_unescaped():
    # Autoescape once turned "Fredoka" into &#34;Fredoka&#34; and dropped the font.
    assert '--type-headline: 700 86px/1.02 "Fredoka"' in html_for()


# ---- phase 2: mascot -------------------------------------------------------

MASCOT = CARTOON["mascot"]


def test_every_pose_is_built_from_existing_parts_on_one_body():
    body = part("body")
    for name in MASCOT["poses"]:
        for path in pose_parts(MASCOT, name):
            assert (PARTS_DIR / f"{path}.svg").exists(), (name, path)
        svg = str(still(MASCOT, name, "t"))
        # The identical body outline in every pose, exactly once.
        assert svg.count(body) == 1, name


def test_layouts_only_use_defined_poses_and_events():
    for name, cfg in CARTOON["layouts"].items():
        for event, pose in cfg["mascot"]:
            assert pose in MASCOT["poses"], (name, pose)
            assert event in CARTOON["events"], (name, event)
        for event in cfg.get("pop", []):
            assert event in CARTOON["events"], (name, event)


def test_part_files_carry_classes_not_colours():
    for svg in PARTS_DIR.rglob("*.svg"):
        text = svg.read_text(encoding="utf-8")
        assert not re.search(r'(fill|stroke)="#', text), f"{svg.name}: colour belongs in tokens"


def test_mascot_track_shows_one_pose_at_a_time_and_blinks_for_two_frames():
    track = [(0.0, "worried"), (4.4, "shocked"), (8.4, "relieved")]
    svg = str(compose(MASCOT, track, [1.2], DURATION, uid="m"))
    assert svg.count('class="m-pose"') == 3
    assert "m-show-0" in svg and "m-show-2" in svg and "step-end" in svg
    shut = 100 - 100 * (MASCOT["motion"]["blink_frames"] / 24) / MASCOT["motion"]["blink_period"]
    assert f"{shut:.4f}%" in svg
    # Happy eyes do not blink (already closed arcs); worried/shocked do.
    assert svg.count('class="m-blink-open"') == 2


# ---- phase 3/4: spot layout ------------------------------------------------

def test_code_rows_find_the_bad_line_and_retype_only_its_value():
    code = code_rows(CONTENT["bad_tf"], DIAGRAM["code_diff"], 10, 52, Typist(5.4, CARTOON["motion"]))
    bad = [r for r in code["rows"] if r["kind"] == "bad"]
    assert [r["n"] for r in bad] == [7, 9]
    assert bad[0]["old"].striptags() == "false" and bad[0]["new"].striptags() == "true"
    assert bad[0]["start"] < bad[1]["start"]           # typed one after the other
    assert "block_public_acls" in bad[0]["keep"].striptags()


def test_code_window_is_centred_on_the_bad_line_when_the_file_is_long():
    tf = "\n".join(f'  a{i} = "x"' for i in range(30)) + '\n  a30 = "bad"\n'
    code = code_rows(tf, ['- a30 = "bad"', '+ a30 = "good"'], 10, 52, Typist(5.4, CARTOON["motion"]))
    kinds = [r["kind"] for r in code["rows"]]
    assert kinds[0] == "elide" and kinds.count("bad") == 1 and len(kinds) <= 12


def test_highlight_escapes_model_text():
    out = str(highlight('name = "<script>"  # x'))
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert '<span class="a">name</span>' in out and '<span class="c">' in out


def test_headline_accent_is_split_out_and_escaped():
    assert split_accent("Port 22 is open to everyone.", "everyone.") == \
        {"before": "Port 22 is open to ", "accent": "everyone.", "after": ""}
    assert split_accent("Port 22 is open", "closed")["accent"] == ""
    html = html_for(headline="Open <b>to</b> all", headline_accent="all")
    assert "&lt;b&gt;to&lt;/b&gt;" in html and '<span class="accent">all</span>' in html


def test_series_badge():
    assert "Checkov Daily #07" in html_for(series=7)
    assert "Checkov Daily<" in html_for(series=None)


def test_spot_timeline_follows_the_storyboard():
    ev = CARTOON["events"]
    order = ["hook", "point", "spot", "strike", "fix", "verdict", "flip", "relief", "outro"]
    assert [ev[k] for k in order] == sorted(ev[k] for k in order)
    assert ev["outro"] < STILL_AT < DURATION == 14.0


def test_a_third_headline_line_is_an_overflow(browser):
    page = open_page(browser, html_for(
        headline="One flag left off lets every anonymous client read every object in it"))
    page.evaluate("t => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t; })",
                  STILL_AT * 1000)
    assert "more than 2 lines" in page.evaluate(_OVERFLOW % (HEIGHT, WIDTH))
    page.close()


# ---- phase 7: every layout -------------------------------------------------

@pytest.mark.parametrize("layout", LAYOUTS)
def test_layout_fits_the_canvas_at_the_still(browser, layout):
    page = open_page(browser, html_for(layout))
    page.evaluate("t => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t; })",
                  STILL_AT * 1000)
    assert page.evaluate(_OVERFLOW % (HEIGHT, WIDTH)) == ""
    page.close()


@pytest.mark.parametrize("layout", LAYOUTS)
def test_layout_draws_only_verified_code(layout):
    s = build({**DIAGRAM, "layout": layout}, RULE, CONTENT, CARTOON, DURATION)
    bad, good = CONTENT["bad_tf"], CONTENT["good_tf"]
    for rows in (s.get("code", {}).get("rows", []), s.get("diff", {}).get("rows", [])):
        for r in rows:
            for key in ("keep", "old", "html"):
                text = str(r[key].striptags()) if r.get(key) and hasattr(r[key], "striptags") else ""
                if text and r.get("kind") != "elide":
                    assert " ".join(text.split()) in " ".join((bad + good).split()), (layout, text)


def test_every_text_box_carries_data_fit():
    for layout in LAYOUTS:
        html = html_for(layout)
        for cls in ("badge", "cta", "src", "sub"):
            assert re.search(rf'class="[^"]*\b{cls}\b[^"]*"[^>]*data-fit', html), (layout, cls)
        assert re.search(r"<h1 data-fit", html)


def test_layout_accents_differ_across_the_week():
    accents = [cfg["accent"] for cfg in CARTOON["layouts"].values()]
    assert len(set(accents)) >= 4
    for a in accents:
        assert a in CARTOON["palette"]


def test_every_format_maps_to_a_layout_with_a_prompt():
    from generate import FORMATS, prompt
    assert set(CARTOON["layout_of_format"]) == set(FORMATS)
    for layout in CARTOON["layout_of_format"].values():
        assert layout in CARTOON["layouts"]
        assert prompt(f"layouts/{layout}").startswith(f'Layout "{layout}"')
