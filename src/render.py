"""diagram.json -> HTML story -> animated MP4 + static PNG (1200x1500).

    python src/render.py --dir out/today      # re-render an existing bundle

generate.py calls render_card() as the last gate (G8), so a spec whose
labels do not fit the canvas goes back to the model as a repair instead of
failing the whole run after every other gate has passed.

Why not a text-to-image model: they misspell labels, point arrows the wrong
way and invent icons, and nothing can verify the result. Here the model
only writes a small JSON spec, G7 checks it against the verified code, and
the pixels come from a fixed template -- the same spec always renders the
same image, and the image can never say something the code does not.

The video is one 14-second story on one stage -- the attack gets through,
the fix lands on the gate, the same attack bursts on it -- rather than two
panels side by side, so the change happens where the viewer is already
looking. Official AWS/Azure icons come from catalog/icons.yaml via
icons.py; anything without one falls back to the neutral line icons.

Why the video is frame-stepped instead of screen-recorded: Playwright's
recorder captures wall-clock time, so a slow CI runner drops frames and
every run differs. Here every CSS animation is paused and seeked to exactly
N / FPS seconds before frame N is captured. A slow machine takes longer to
render; it never renders a different video. Frames are piped straight into
ffmpeg (bundled by imageio-ffmpeg, so local and CI use the same binary).
"""

from __future__ import annotations

import argparse
import base64
import os
import re
import subprocess
from importlib.metadata import version
from functools import lru_cache
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from common import REPO_ROOT, TEMPLATES_DIR, log, read_json, setup_logging
from icons import for_rule

# Every timing, colour and kit lives in templates/storyboard.yaml; this file
# only derives what the template needs from it.
STORYBOARD = yaml.safe_load((TEMPLATES_DIR / "storyboard.yaml").read_text(encoding="utf-8"))
_CANVAS = STORYBOARD["canvas"]
WIDTH, HEIGHT = _CANVAS["width"], _CANVAS["height"]
FPS = _CANVAS["fps"]
DURATION = float(_CANVAS["duration"])
STILL_AT = float(_CANVAS["still_at"])
TIMELINE = STORYBOARD["events"]
KITS = STORYBOARD["kits"]
KIT_OF_TOPIC = STORYBOARD["kit_of_topic"]
THEMES = STORYBOARD["themes"]
FONTS_DIR = TEMPLATES_DIR / "fonts"


def focus_keyframes(board: dict = STORYBOARD) -> dict[str, list[tuple[float, float]]]:
    """Opacity of each region over the whole video, as (percent, opacity) stops.

    Each beat names the region in focus and the ones that support it; every
    other region rests, dimmed. At a beat change the opacity ramps from the
    old level to the new one, so the eye is led, never cut.
    """
    focus, duration = board["focus"], float(board["canvas"]["duration"])
    regions, levels, ramp = focus["regions"], focus["levels"], focus["ramp"]
    stops: dict[str, list[tuple[float, float]]] = {r: [] for r in regions}
    prev: dict[str, float] | None = None
    for beat in board["beats"]:
        level = {r: levels["rest"] for r in regions}
        for r in beat.get("support", []):
            level[r] = levels["support"]
        for r in regions if beat["focus"] == "all" else beat["focus"]:
            level[r] = levels["focus"]
        for r in regions:
            if prev is None:
                stops[r].append((0.0, level[r]))
            else:
                stops[r].append((beat["at"], prev[r]))
                stops[r].append((min(beat["at"] + ramp, duration), level[r]))
        prev = level
    pct = lambda t: round(100 * t / duration, 3)  # noqa: E731
    return {r: [(pct(t), o) for t, o in s] + [(100.0, s[-1][1])] for r, s in stops.items()}


def packet_schedule(board: dict = STORYBOARD) -> dict[str, list[float]]:
    """Start time of every packet. The flood stops before the fix beat so
    nothing moves on the dimmed stage while the code has the focus."""
    ev, gap = board["events"], board["packets"]
    end = float(board["canvas"]["duration"])
    fix_beat = next(b["at"] for b in board["beats"] if b["name"] == "fix")

    def span(start: float, stop: float, step: float) -> list[float]:
        return [round(start + i * step, 3) for i in range(int((stop - start) / step) + 1)]

    return {
        "flood": span(ev["attack"], fix_beat - 1.0, gap["flood"]),       # 1 s ride
        "stopped": span(ev["safe"], end - 1.2, gap["stopped"]),
        "allowed": span(ev["safe"] + 0.5, end - 1.4, gap["allowed"]),
    }


# Documentation-only ranges (RFC 5737): never someone's real address.
ATTACKER_IPS = ["203.0.113.24", "198.51.100.7", "203.0.113.87", "192.0.2.45", "198.51.100.140"]

ICONS = {"globe", "user", "server", "bucket", "database", "shield", "firewall", "key",
         "function", "container", "cluster", "identity", "queue", "lock", "app", "network"}
TYPE_ICON = {"internet": "globe", "user": "user", "service": "app",
             "resource": "server", "control": "shield"}
# Neutral fallback icons, inferred from a label and the rule's resource
# type. First match wins, so the more specific words come first ("key
# vault" before "vault", "sql" before "server").
RESOURCE_ICON = [
    (r"bucket|s3|blob|storage", "bucket"),
    (r"key ?vault|kms|crypto ?key|\bkey\b", "key"),
    (r"secret|password|credential", "lock"),
    (r"sql|database|\bdb\b|rds|aurora|cosmos|redshift|bigquery|dynamo|spanner|redis|cache", "database"),
    (r"security ?group|firewall|nsg|network ?security|nacl|acl rule", "firewall"),
    (r"lambda|function|cloud ?run|app ?service|web ?app", "function"),
    (r"eks|aks|gke|kubernetes|cluster", "cluster"),
    (r"ecr|registry|artifact|image|container", "container"),
    (r"iam|role|policy|identity|principal|service ?account", "identity"),
    (r"sqs|sns|queue|topic|pub ?sub|service ?bus|event ?hub", "queue"),
    (r"vpc|subnet|network|load ?balancer|\blb\b|listener|gateway|cloudfront|dns", "network"),
    (r"instance|vm\b|virtual ?machine|ec2|compute|server", "server"),
]


def infer_icon(text: str) -> str | None:
    text = text.lower().replace("_", " ")
    for pattern, icon in RESOURCE_ICON:
        if re.search(pattern, text):
            return icon
    return None


def pick_icon(node: dict, resource_type: str) -> str:
    """Neutral icon for a node that has no vendor icon."""
    if node.get("icon") in ICONS:
        return node["icon"]
    if node["type"] == "resource":
        return infer_icon(f"{node['label']} {resource_type}") or TYPE_ICON["resource"]
    return TYPE_ICON[node["type"]]


def build_story(spec: dict, rule: dict) -> dict:
    """Everything the template draws, derived from the verified spec.

    The gate's before/after text is the first -/+ code_diff pair, which G7
    has already matched against the code, so the picture can only show a
    value the Terraform really has.
    """
    minus = [line for line in spec["code_diff"] if line.startswith("-")]
    plus = [line for line in spec["code_diff"] if line.startswith("+")]
    attacker, target, ally = spec["attacker"], spec["target"], spec.get("ally")
    brand = for_rule(rule["cloud"], rule["resource"], ally and ally["label"])

    # The request log is illustrative traffic for exactly the edge drawn:
    # the attacker's requests ALLOWed, then the same requests DENYed at the
    # gate. A CIDR in the fix gives the allowed source a plausible address.
    cidr = next((m.group(1) for line in plus
                 if (m := re.search(r"(\d+\.\d+\.\d+)\.\d+/\d+", line))), None)
    ally_src = f"{cidr}.12" if cidr else (ally["label"] if ally else "")
    sources = ATTACKER_IPS if attacker["type"] == "internet" else [attacker["label"]] * 5
    # A long diff needs the room: the log shrinks, then goes, before the
    # card would overflow.
    n = STORYBOARD["log_rows"]
    rows = (n["short_diff"] if len(spec["code_diff"]) <= 4
            else n["long_diff_with_ally"] if ally else n["long_diff"])
    after = ([(0, False), (None, True), (1, False), (2, False), (None, True)] if ally
             else [(i, False) for i in range(5)])

    # Column as wide as the longest source: labels run up to 22 characters,
    # and a fixed width glued "Stolen access key" to the action after it.
    src_width = max(len(s) for s in [*sources, ally_src]) + 2

    def row(src: str) -> str:
        # The action is in the log's title bar; repeating it on every row
        # was the noisiest text on the card.
        return f"{src:<{src_width}}→ {target['label']}"

    return {
        **spec,
        "kit": KITS[KIT_OF_TOPIC.get(rule.get("topic", ""), "network")],
        "attacker": {**attacker, "icon": TYPE_ICON[attacker["type"]]},
        "target": {**target, "img": brand["target"],
                   "icon": pick_icon({"type": "resource", "label": target["label"]},
                                     rule["resource"])},
        "gate": {**spec["gate"], "img": brand["gate"],
                 # From the gate's own label only: the resource type names
                 # the target, so "Public access toggle" on a storage
                 # account would otherwise get the target's bucket icon.
                 "icon": infer_icon(spec["gate"]["label"]) or "lock",
                 "before": minus[0][2:], "after": plus[0][2:],
                 "width": max(len(minus[0]), len(plus[0])) - 2},
        "ally": ally and {**ally, "img": brand["ally"],
                          "icon": "network" if infer_icon(ally["label"]) == "network" else "user"},
        "minus": minus,
        "plus": plus,
        "code_width": max(len(line) for line in spec["code_diff"]),
        "log_before": [{"text": row(src)} for src in sources[:rows]],
        "log_after": [{"text": row(ally_src if allowed else sources[i]), "allowed": allowed}
                      for i, allowed in after[:rows]],
    }


def _env() -> Environment:
    return Environment(loader=FileSystemLoader(TEMPLATES_DIR),
                       autoescape=select_autoescape(["html"]))


def _common(rule: dict) -> dict:
    return {
        "check_id": rule["id"],
        "cloud": rule["cloud"],
        "resource": rule["resource"],
        "checkov_version": version("checkov"),
        "repo": "github.com/" + os.environ.get(
            "GITHUB_REPOSITORY", "aekanun-phanphomma/Daily-Checkov-Terraform"),
    }


@lru_cache(maxsize=None)
def _font_uri(file: str) -> str:
    return "data:font/woff2;base64," + base64.b64encode((FONTS_DIR / file).read_bytes()).decode()


def font_faces(theme: str) -> list[dict]:
    """The theme's fonts as data: URIs.

    render_media() loads the page with set_content(), which has no base URL,
    so a relative url() would never resolve. Embedding keeps the render
    deterministic and offline (CI never fetches a font).
    """
    return [{**f, "uri": _font_uri(f["file"])} for f in THEMES[theme].get("fonts", [])]


def split_accent(headline: str, accent: str | None) -> dict:
    """headline -> before/accent/after, so the template can colour the
    accent without the model writing markup (autoescape stays on)."""
    if accent and accent in headline:
        i = headline.index(accent)
        return {"before": headline[:i], "accent": accent, "after": headline[i + len(accent):]}
    return {"before": headline, "accent": "", "after": ""}


def build_cartoon(spec: dict, rule: dict) -> dict:
    """What every cartoon layout draws, from the verified spec.

    Until the new fields of PLAN.md section 8 exist, the old ones stand in:
    title for the headline, risk_callout for the sub line.
    """
    headline = spec.get("headline") or spec["title"]
    return {
        **spec,
        "layout": spec.get("layout") or "_base",
        "headline_parts": split_accent(headline, spec.get("headline_accent")),
        "sub": spec.get("sub") or spec.get("risk_callout", ""),
    }


def render_html(spec: dict, rule: dict, theme: str = "classic",
                series: int | None = None) -> str:
    if theme == "cartoon":
        s = build_cartoon(spec, rule)
        cfg = THEMES["cartoon"]
        return _env().get_template(f"{cfg['template_dir']}/{s['layout']}.html").render(
            s=s, theme=cfg, fonts=font_faces("cartoon"), canvas=_CANVAS,
            series=series, **_common(rule))
    return _env().get_template(THEMES["classic"]["template"]).render(
        s=build_story(spec, rule), t=TIMELINE,
        canvas=_CANVAS, palette=THEMES["classic"]["palette"],
        focus=focus_keyframes(), packets=packet_schedule(), **_common(rule))


class CanvasOverflow(RuntimeError):
    pass


def render_card(spec: dict, rule: dict, bundle: Path, video: bool = True,
                theme: str = "classic", series: int | None = None) -> Path:
    """Write card.html (debugging), card.png and, unless disabled, card.mp4."""
    html = render_html(spec, rule, theme, series)
    (bundle / "card.html").write_text(html, encoding="utf-8")
    render_media(html, bundle / "card.png", bundle / "card.mp4" if video else None)
    return bundle / "card.png"


_SEEK = "t => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t; })"
# The page growing past the canvas is one overflow; a label wider than its
# box is the other. The stage clips its contents, so without the second
# check a long label there would be cut off silently. Text that may wrap
# carries data-max-lines, and a line past that limit is an overflow too.
# Pages without a .stage (the cartoon theme) are bounded by the body.
_OVERFLOW = """(() => {
  if (document.body.scrollHeight > %d || document.body.scrollWidth > %d) return "page";
  const stage = (document.querySelector(".stage") || document.body).getBoundingClientRect();
  const text = el => el.textContent.trim().split(/\\s+/).join(" ");
  for (const el of document.querySelectorAll("[data-fit]")) {
    const box = el.getBoundingClientRect();
    if (el.scrollWidth > el.clientWidth + 1 || box.left < stage.left || box.right > stage.right)
      return "too wide: " + text(el);
    const lines = Number(el.dataset.maxLines || 0);
    if (lines && box.height > lines * parseFloat(getComputedStyle(el).lineHeight) + 1)
      return "more than " + lines + " lines: " + text(el);
  }
  return "";
})()"""
# Load every @font-face before the first screenshot, then report any that
# failed: a fallback font changes every measurement the overflow check makes
# and the whole look, so it is an error, never a silent substitution.
_FONTS = """async () => {
  await Promise.all([...document.fonts].map(f => f.load().catch(() => null)));
  await document.fonts.ready;
  return [...document.fonts].filter(f => f.status !== "loaded")
                            .map(f => f.family + " " + f.weight + ": " + f.status);
}"""


class FontFallback(RuntimeError):
    pass


def load_fonts(page) -> None:
    failed = page.evaluate(_FONTS)
    if failed:
        raise FontFallback("fonts did not load: " + ", ".join(failed))


def render_media(html: str, png: Path, mp4: Path | None) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.set_content(html, wait_until="load")
        load_fonts(page)
        page.evaluate(_SEEK, STILL_AT * 1000)
        # A label longer than its box would silently overflow or be clipped.
        # Fail instead, so G8 sends it back to the model as a repair.
        overflow = page.evaluate(_OVERFLOW % (HEIGHT, WIDTH))
        if overflow:
            raise CanvasOverflow(f"diagram content does not fit the 1200x1500 canvas "
                                 f"({overflow}); shorten labels, callouts or code_diff")
        clip = {"x": 0, "y": 0, "width": WIDTH, "height": HEIGHT}
        page.screenshot(path=str(png), clip=clip)
        if mp4:
            _encode(page, clip, mp4)
        browser.close()


def _encode(page, clip: dict, mp4: Path) -> None:
    import imageio_ffmpeg

    frames = int(DURATION * FPS)
    ffmpeg = subprocess.Popen(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
         "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
         # H.264 + yuv420p + faststart is the combination every feed player
         # (LinkedIn, Facebook, iOS Safari) accepts without re-encoding.
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "20",
         "-movflags", "+faststart", str(mp4)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for n in range(frames):
            page.evaluate(_SEEK, n * 1000 / FPS)
            ffmpeg.stdin.write(page.screenshot(clip=clip, type="png"))
        ffmpeg.stdin.close()
        if ffmpeg.wait(timeout=300) != 0:
            raise RuntimeError("ffmpeg failed: " + ffmpeg.stderr.read().decode()[-1000:])
    finally:
        if ffmpeg.poll() is None:
            ffmpeg.kill()


def main() -> None:
    setup_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", default="out/today")
    parser.add_argument("--no-video", action="store_true")
    parser.add_argument("--theme", choices=sorted(THEMES), default="classic")
    args = parser.parse_args()
    bundle = (REPO_ROOT / args.dir).resolve()
    meta = read_json(bundle / "meta.json")
    png = render_card(read_json(bundle / "diagram.json"), meta["rule"], bundle,
                      video=not args.no_video, theme=args.theme, series=meta.get("series"))
    log.info("rendered %s%s", png, "" if args.no_video else " + card.mp4")


if __name__ == "__main__":
    main()
