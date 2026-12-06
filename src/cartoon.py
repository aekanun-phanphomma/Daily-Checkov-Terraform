"""Verified bundle -> what a cartoon layout draws.

Everything shown as a fact comes from a verified field: code rows from
bad_tf / good_tf (after `terraform fmt`), the changed lines from the
G7-checked code_diff, the check id and resource from the catalog, and
text from the diagram spec only after the gates passed it. Highlighting
and HTML escaping happen here, so the templates never see raw model text
as markup.
"""

from __future__ import annotations

import re

from markupsafe import Markup, escape

from gates import normalize_code_line
from mascot import compose, track_of

# One pass over a line or fragment of HCL. Order matters: comments and
# strings first, so a "#" or "=" inside a string is not mistaken for code.
_TOKEN = re.compile(
    r'(?P<c>#.*$)'
    r'|(?P<s>"(?:[^"\\]|\\.)*")'
    r'|(?P<k>^\s*[a-z_][\w-]*(?=\s+(?:"|\{)))'
    r'|(?P<a>[A-Za-z_][\w-]*(?=\s*=(?!=)))')
# key = value [# comment], keeping fmt's alignment in the key part.
_ASSIGN = re.compile(r'^(?P<lead>\s*[A-Za-z_][\w-]*\s*=\s*)(?P<value>.*?)(?P<tail>\s*#.*)?$')


def highlight(text: str) -> Markup:
    out, pos = [], 0
    for m in _TOKEN.finditer(text):
        out.append(escape(text[pos:m.start()]))
        cls = m.lastgroup
        token = m.group(cls)
        lead = token[:len(token) - len(token.lstrip())] if cls == "k" else ""
        out.append(escape(lead) + Markup(f'<span class="{cls}">') + escape(token[len(lead):])
                   + Markup("</span>"))
        pos = m.end()
    out.append(escape(text[pos:]))
    return Markup("").join(out)


def _split(line: str) -> tuple[str, str]:
    """A bad line -> (kept prefix, the value that is wrong)."""
    m = _ASSIGN.match(line)
    if m:
        return m["lead"], m["value"]
    indent = line[:len(line) - len(line.lstrip())]
    return indent, line.strip()


def _key(line: str) -> str:
    m = _ASSIGN.match(line)
    return m["lead"].split("=")[0].strip() if m else ""


class Typist:
    """Start times for lines typed one after another from the fix beat."""

    def __init__(self, start: float, motion: dict):
        self.t, self.motion = start, motion

    def next(self, chars: int) -> float:
        start = self.t
        self.t += min(chars * self.motion["type-char"], self.motion["type-max"]) + self.motion["swap"]
        return round(start, 3)


def code_rows(bad_tf: str, code_diff: list[str], max_lines: int, small_from: int,
              typist: Typist, elide: bool = True) -> dict:
    """bad_tf as numbered rows, windowed around the bad line(s).

    Each "-" line of code_diff is located in bad_tf by the same
    normalisation G7 used to prove it is there, and paired in order with a
    "+" line: same argument -> only the value is retyped in place;
    otherwise the whole line is. Extra "+" lines become added rows.
    """
    lines = bad_tf.rstrip("\n").splitlines()
    norm = [normalize_code_line(line) for line in lines]
    minus = [d[2:] for d in code_diff if d.startswith("-")]
    plus = [d[2:] for d in code_diff if d.startswith("+")]
    bad_idx: list[int] = []
    for m in minus:
        target = normalize_code_line(m)
        idx = next((i for i, n in enumerate(norm) if n == target and i not in bad_idx), None)
        if idx is not None:
            bad_idx.append(idx)

    first = bad_idx[0] if bad_idx else 0
    start = max(0, min(first - max_lines // 2, len(lines) - max_lines))
    # Keep every bad line in view when they fit.
    if bad_idx and max(bad_idx) >= start + max_lines:
        start = max(0, max(bad_idx) - max_lines + 1)
    end = min(len(lines), start + max_lines)

    rows: list[dict] = []
    if start > 0 and elide:
        rows.append({"kind": "elide", "keep": Markup("&#8230;")})
    for i in range(start, end):
        line = lines[i]
        if i in bad_idx:
            k = bad_idx.index(i)
            keep, old = _split(line)
            new = None
            if k < len(plus):
                if _key(plus[k]) and _key(plus[k]) == _key(line):
                    new = _split(plus[k])[1]
                else:
                    keep, old = line[:len(line) - len(line.lstrip())], line.strip()
                    new = plus[k]
            rows.append({"kind": "bad", "n": i + 1, "keep": highlight(keep), "old": highlight(old),
                         "col": len(keep), "old_len": len(old),
                         "new": highlight(new) if new is not None else None,
                         "new_len": len(new or ""), "start": typist.next(len(new or ""))})
            if k == len(bad_idx) - 1:
                indent = line[:len(line) - len(line.lstrip())]
                for extra in plus[len(bad_idx):]:
                    rows.append({"kind": "add", "keep": indent, "new": highlight(extra),
                                 "new_len": len(extra), "start": typist.next(len(extra))})
        else:
            rows.append({"kind": "ctx", "n": i + 1, "keep": highlight(line)})
    if end < len(lines) and elide:
        rows.append({"kind": "elide", "keep": Markup("&#8230;")})

    width = max([len(lines[i]) for i in range(start, end)]
                + [len(r["keep"].striptags()) + r.get("new_len", 0) for r in rows
                   if r["kind"] in ("bad", "add")] + [0])
    return {"rows": rows, "small": width > small_from, "bad_found": bool(bad_idx)}


def diff_rows(code_diff: list[str], small_from: int, typist: Typist) -> dict:
    rows = []
    for d in code_diff:
        sign, body = d[0], d[2:]
        row = {"sign": sign, "html": highlight(body), "len": len(body)}
        if sign == "+":
            row["start"] = typist.next(len(body))
        rows.append(row)
    return {"rows": rows, "small": max(len(d) for d in code_diff) + 2 > small_from}


def split_accent(headline: str, accent: str | None) -> dict:
    """headline -> before/accent/after, so the template can colour the
    accent without the model writing markup (autoescape stays on)."""
    if accent and accent in headline:
        i = headline.index(accent)
        return {"before": headline[:i], "accent": accent, "after": headline[i + len(accent):]}
    return {"before": headline, "accent": "", "after": ""}


def build(spec: dict, rule: dict, content: dict, theme: dict, duration: float) -> dict:
    """Everything a cartoon layout template needs, from the verified bundle."""
    layout = spec.get("layout") or "spot"
    cfg = theme["layouts"][layout]
    events, motion, code_cfg = theme["events"], theme["motion"], theme["code"]
    track, pops = track_of(cfg, events)

    typist = Typist(events["fix"], motion)
    code_diff = spec["code_diff"]
    minus = [d[2:] for d in code_diff if d.startswith("-")]
    argument = _key(minus[0]) if minus else ""

    s = {
        **spec,
        "layout": layout,
        "accent": cfg["accent"],
        "headline_parts": split_accent(spec.get("headline") or spec["title"],
                                       spec.get("headline_accent")),
        "sub": spec.get("sub", ""),
        "bubble_bad": spec.get("bubble_bad") or spec.get("risk_callout", ""),
        "bubble_good": spec.get("bubble_good") or spec.get("control_callout", ""),
        "argument": argument,
        "box": cfg.get("box", {}),
    }
    if layout == "spot":
        s["code"] = code_rows(content["bad_tf"], code_diff, code_cfg["max_lines"],
                              code_cfg["small_from_col"], typist)
        s["mascot"] = compose(theme["mascot"], track, pops, duration, uid="m-spot")
    elif layout == "review":
        # An excerpt: line numbers already say where it sits in main.tf.
        s["code"] = code_rows(content["bad_tf"], code_diff, cfg.get("max_lines", 6),
                              code_cfg["small_from_col"], Typist(events["fix"], motion),
                              elide=False)
        s["diff"] = diff_rows(code_diff, code_cfg["small_from_col"], typist)
        s["mascot"] = compose(theme["mascot"], track, pops, duration, uid="m-review")
    else:
        s["diff"] = diff_rows(code_diff, code_cfg["small_from_col"], typist)
        if layout in ("path", "myth"):
            # Two places on the page: beside the problem until the relief
            # beat, then beside the answer.
            relief = events["relief"]
            before = [(t, p) for t, p in track if t < relief]
            after = [(t, p) for t, p in track if t >= relief]
            s["mascot"] = compose(theme["mascot"], before, pops, duration, uid=f"m-{layout}-a")
            s["mascot_after"] = compose(theme["mascot"], [(0.0, after[0][1])] + after[1:],
                                        [relief], duration, uid=f"m-{layout}-b")
        else:
            s["mascot"] = compose(theme["mascot"], track, pops, duration, uid=f"m-{layout}")
    if layout == "path":
        steps = spec.get("steps", [])
        s["steps"] = [{"n": i + 1, "text": t, "last": i == len(steps) - 1} for i, t in enumerate(steps)]
    if layout == "inside":
        s["value_table"] = spec.get("value_table", [])
    return s
