"""Shield, the cartoon mascot: SVG parts -> poses -> an animated, seekable SVG.

templates/mascot/ holds one body and swappable parts (eyes, mouth, arms,
props), all drawn in the same 300x330 box. storyboard.yaml names the
poses as combinations of parts, so every pose shares the identical body
and the character stays consistent.

A layout gives a track -- [(seconds, pose), ...] -- and the times it pops
in. compose() returns one <svg> with every pose of the track stacked; CSS
keyframes generated here show the right pose at each moment, tilt the
head on every change, squash-and-stretch on a pop, bob while idle and
blink every few seconds. Everything is a CSS animation, so render.py can
pause and seek it like the rest of the card: same track, same frames.
"""

from __future__ import annotations

import re
from functools import lru_cache

from markupsafe import Markup

from common import TEMPLATES_DIR

PARTS_DIR = TEMPLATES_DIR / "mascot"
_INNER = re.compile(r"<svg[^>]*>(.*)</svg>", re.S)


@lru_cache(maxsize=None)
def part(path: str) -> str:
    """Inner markup of templates/mascot/<path>.svg (the shared <g>)."""
    text = (PARTS_DIR / f"{path}.svg").read_text(encoding="utf-8")
    match = _INNER.search(text)
    if not match:
        raise ValueError(f"{path}.svg has no <svg> element")
    # Comments are for the artist, not the page.
    return re.sub(r"<!--.*?-->", "", match.group(1), flags=re.S).strip()


def pose_parts(cfg: dict, pose: str) -> list[str]:
    """Part paths of a pose, in drawing order (props under the arms, so a
    hand grips them)."""
    p = cfg["poses"][pose]
    return [f"eyes/{p['eyes']}", f"mouth/{p['mouth']}",
            *([f"props/{p['prop']}"] if p.get("prop") else []), f"arms/{p['arms']}"]


def _pct(t: float, duration: float) -> str:
    return f"{round(100 * min(max(t, 0.0), duration) / duration, 4)}%"


def _keyframes(name: str, stops: list[tuple[float, str]], duration: float) -> str:
    body = " ".join(f"{_pct(t, duration)} {{ {css} }}" for t, css in stops)
    return f"@keyframes {name} {{ {body} }}"


def compose(cfg: dict, track: list[tuple[float, str]], pops: list[float],
            duration: float, uid: str = "m") -> Markup:
    """One animated mascot as inline SVG + its own <style>.

    track: (start second, pose) pairs in time order; a pose holds until the
    next entry. pops: seconds at which it squashes and stretches. uid keeps
    keyframe names unique when one page holds two mascots.
    """
    motion = cfg["motion"]
    starts = [t for t, _ in track]
    styles, poses = [], []

    for i, (start, pose) in enumerate(track):
        end = starts[i + 1] if i + 1 < len(starts) else duration
        # Discrete show/hide: step-end holds each stop's value until the next.
        stops = [(0.0, f"opacity: {1 if start == 0 else 0}")]
        if start > 0:
            stops.append((start, "opacity: 1"))
        if end < duration:
            stops.append((end, "opacity: 0"))
        stops.append((duration, f"opacity: {1 if end >= duration else 0}"))
        styles.append(_keyframes(f"{uid}-show-{i}", stops, duration))

        eyes, *rest = pose_parts(cfg, pose)
        blinks = cfg["poses"][pose]["eyes"] in cfg["blinkable"]
        if blinks:
            eyes_markup = (f'<g class="m-blink-open">{part(eyes)}</g>'
                           f'<g class="m-blink-shut">{part("eyes/closed")}</g>')
        else:
            eyes_markup = part(eyes)
        poses.append(
            f'<g class="m-pose" data-pose="{pose}" style="animation: {uid}-show-{i} '
            f'{duration}s step-end both">{eyes_markup}{"".join(part(p) for p in rest)}</g>')

    # A 6-degree tilt and back on every pose change.
    tilt = [(0.0, "transform: rotate(0deg)")]
    for start in starts[1:]:
        tilt += [(start, "transform: rotate(0deg)"),
                 (start + motion["tilt_dur"] * 0.4, f"transform: rotate(-{motion['tilt_deg']}deg)"),
                 (start + motion["tilt_dur"], "transform: rotate(0deg)")]
    tilt.append((duration, "transform: rotate(0deg)"))
    styles.append(_keyframes(f"{uid}-tilt", tilt, duration))

    # Squash and stretch, anchored at the feet.
    d = motion["pop_dur"]
    pop = [(0.0, "transform: scale(1, 1)")]
    for t in pops:
        pop += [(t, "transform: scale(1, 1)"), (t + d * 0.3, "transform: scale(1.12, 0.86)"),
                (t + d * 0.65, "transform: scale(0.95, 1.07)"), (t + d, "transform: scale(1, 1)")]
    pop.append((duration, "transform: scale(1, 1)"))
    styles.append(_keyframes(f"{uid}-pop", pop, duration))

    # Blink: shut for blink_frames frames at the end of every period.
    shut = 100 - 100 * (motion["blink_frames"] / 24) / motion["blink_period"]
    styles.append(f"@keyframes {uid}-blink-open {{ 0% {{ opacity: 1 }} {shut:.4f}% {{ opacity: 0 }} "
                  f"100% {{ opacity: 0 }} }}")
    styles.append(f"@keyframes {uid}-blink-shut {{ 0% {{ opacity: 0 }} {shut:.4f}% {{ opacity: 1 }} "
                  f"100% {{ opacity: 1 }} }}")
    styles.append(f"@keyframes {uid}-bob {{ 0%, 100% {{ transform: translateY(0) }} "
                  f"50% {{ transform: translateY(-{motion['bob_px']}px) }} }}")

    blink = f"{motion['blink_period']}s step-end infinite"
    styles.append(
        f".{uid} .m-blink-open {{ animation: {uid}-blink-open {blink}; }} "
        f".{uid} .m-blink-shut {{ animation: {uid}-blink-shut {blink}; }} "
        f".{uid} .m-bob {{ animation: {uid}-bob {motion['bob_period']}s ease-in-out infinite; }} "
        f".{uid} .m-tilt {{ animation: {uid}-tilt {duration}s linear both; }} "
        f".{uid} .m-pop {{ animation: {uid}-pop {duration}s linear both; }}")

    return Markup(
        f'<style>{" ".join(styles)}</style>'
        f'<svg class="mascot-art {uid}" viewBox="{cfg["viewbox"]}" overflow="visible" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<g class="m-bob"><g class="m-tilt"><g class="m-pop">'
        f'{part("body")}{"".join(poses)}</g></g></g></svg>')


def still(cfg: dict, pose: str, uid: str) -> Markup:
    """A single pose with no motion (the contact sheet)."""
    eyes, *rest = pose_parts(cfg, pose)
    return Markup(
        f'<svg class="mascot-art {uid}" viewBox="{cfg["viewbox"]}" overflow="visible" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'{part("body")}<g class="m-pose" data-pose="{pose}">'
        f'{part(eyes)}{"".join(part(p) for p in rest)}</g></svg>')


def track_of(layout_cfg: dict, events: dict) -> tuple[list[tuple[float, str]], list[float]]:
    """A layout's [[event, pose], ...] and pop events, resolved to seconds."""
    track = [(float(events[event]), pose) for event, pose in layout_cfg["mascot"]]
    return track, [float(events[e]) for e in layout_cfg.get("pop", [])]
