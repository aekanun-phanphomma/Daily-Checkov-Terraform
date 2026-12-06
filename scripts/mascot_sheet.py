"""Render every mascot pose to one contact-sheet PNG, for reviewing at a glance
that the poses read as one character.

    python scripts/mascot_sheet.py                 # -> docs/redesign/mascot-sheet.png
    python scripts/mascot_sheet.py --out sheet.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from mascot import still  # noqa: E402
from render import THEMES, _env, font_faces, load_fonts  # noqa: E402

COLUMNS, CELL, WIDTH = 4, 170, 1200


def sheet_html() -> str:
    theme = THEMES["cartoon"]
    cfg = theme["mascot"]
    poses = [{"name": name, "svg": still(cfg, name, f"sheet-{name}"),
              "parts": " / ".join(v for v in p.values())}
             for name, p in cfg["poses"].items()]
    return _env().get_template("cartoon/mascot_sheet.html").render(
        theme=theme, fonts=font_faces("cartoon"), poses=poses, accent=None,
        columns=COLUMNS, cell=CELL, width=WIDTH)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "docs" / "redesign" / "mascot-sheet.png"))
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": 800})
        page.set_content(sheet_html(), wait_until="load")
        load_fonts(page)
        page.screenshot(path=args.out, full_page=True)
        browser.close()
    print(args.out)


if __name__ == "__main__":
    main()
