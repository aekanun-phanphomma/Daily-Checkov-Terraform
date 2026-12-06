"""The cartoon theme (docs/redesign/PLAN.md): tokens, fonts, shared frame."""

import json
import re
from pathlib import Path

import pytest

import icons
from render import (_OVERFLOW, FONTS_DIR, HEIGHT, THEMES, WIDTH, FontFallback, font_faces,
                    load_fonts, render_html, split_accent)

DIAGRAM = json.loads((Path(__file__).parent / "fixtures" / "s3" / "diagram.json").read_text())
RULE = {"id": "CKV_AWS_53", "cloud": "aws", "resource": "aws_s3_bucket_public_access_block",
        "topic": "public-exposure"}
CARTOON = THEMES["cartoon"]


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
    return page


def test_every_type_role_uses_an_embedded_font():
    embedded = {(f["family"], f["weight"]) for f in CARTOON["fonts"]}
    for role, shorthand in CARTOON["type"].items():
        m = re.match(r'(\d+) \S+ "([^"]+)"$', shorthand)
        assert m, f"type.{role} is not 'weight size/line \"Family\"': {shorthand}"
        assert (m.group(2), int(m.group(1))) in embedded, f"type.{role} has no @font-face"
    for f in CARTOON["fonts"]:
        assert (FONTS_DIR / f["file"]).exists(), f["file"]


def test_fonts_are_embedded_not_linked():
    html = render_html(DIAGRAM, RULE, theme="cartoon", series=7)
    assert html.count("data:font/woff2;base64,") == len(CARTOON["fonts"])
    assert ".woff2)" not in html          # no relative url() that set_content cannot resolve


def test_every_font_face_loads_and_is_used(browser):
    page = open_page(browser, render_html(DIAGRAM, RULE, theme="cartoon", series=7))
    load_fonts(page)                      # raises FontFallback on any failed face
    used = page.evaluate("""() => ['h1', '.sub', '.badge', '.cta', '.src'].map(sel => {
        const s = getComputedStyle(document.querySelector(sel));
        return [sel, s.fontFamily, s.fontWeight,
                document.fonts.check(s.fontWeight + ' ' + s.fontSize + ' ' + s.fontFamily)];
    })""")
    for sel, family, weight, available in used:
        assert available, f"{sel} renders {weight} {family} with a fallback font"
    assert {u[1].strip('"') for u in used} == {"Fredoka", "Nunito"}
    page.close()


def test_a_broken_font_is_an_error_not_a_fallback(browser):
    html = render_html(DIAGRAM, RULE, theme="cartoon")
    good = font_faces("cartoon")[0]["uri"]
    page = open_page(browser, html.replace(good, "data:font/woff2;base64,AAAA", 1))
    with pytest.raises(FontFallback, match="Fredoka 600"):
        load_fonts(page)
    page.close()


def test_frame_fits_and_a_third_headline_line_is_an_overflow(browser):
    page = open_page(browser, render_html(DIAGRAM, RULE, theme="cartoon", series=7))
    load_fonts(page)
    assert page.evaluate(_OVERFLOW % (HEIGHT, WIDTH)) == ""
    page.close()
    long = {**DIAGRAM, "headline": "One flag left off lets every anonymous client read every object"}
    page = open_page(browser, render_html(long, RULE, theme="cartoon"))
    load_fonts(page)
    assert "more than 2 lines" in page.evaluate(_OVERFLOW % (HEIGHT, WIDTH))
    page.close()


def test_headline_accent_is_split_out_and_escaped():
    assert split_accent("Port 22 is open to everyone.", "everyone.") == \
        {"before": "Port 22 is open to ", "accent": "everyone.", "after": ""}
    # An accent that is not in the headline colours nothing (G-gate rejects it later).
    assert split_accent("Port 22 is open", "closed")["accent"] == ""
    html = render_html({**DIAGRAM, "headline": "Open <b>to</b> all", "headline_accent": "all"},
                       RULE, theme="cartoon")
    assert "&lt;b&gt;to&lt;/b&gt;" in html and '<span class="accent">all</span>' in html


def test_series_badge():
    assert "Checkov Daily #07" in render_html(DIAGRAM, RULE, theme="cartoon", series=7)
    assert "Checkov Daily<" in render_html(DIAGRAM, RULE, theme="cartoon")
