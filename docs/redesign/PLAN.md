# CheckovDaily redesign: cartoon "Shield" style

Hand this file to a coding agent working in this repo. Prompt to use:

> Read `docs/redesign/PLAN.md` and every file it lists under "Read first".
> Implement the phases in order. After each phase, run the tests and render
> the fixture, show me the PNG, and stop for my review before the next phase.

---

## 1. Goal

Posts currently look machine-made: every rule renders through one template
(`templates/story.html`), so every card is the same boxes, dashed arrows and
red/green chips. The post text already rotates through five formats
(`prompts/formats/*.md`), but the picture never changes with it.

Replace the visual layer with a warm cartoon style built around an original
mascot ("Shield"), with one layout per post format, so the feed looks
hand-made, varies day to day and still shows only verified facts.

Target look: `docs/redesign/reference/a5-cartoon.png`
(source: `docs/redesign/reference/a5-cartoon.html`).

## 2. Keep exactly as is (non-negotiable)

- The verification pipeline: terraform validate, Checkov FAIL on bad /
  PASS on good, gates in `src/gates.py`. No visual change may weaken a gate.
- No text-to-image or image-generation model, ever. The model writes JSON;
  pixels come from HTML/SVG templates. Same JSON in, same pixels out.
- Frame-stepped rendering in `src/render.py` (pause + seek every CSS
  animation, pipe PNG frames into ffmpeg). Canvas 1200x1500, 24 fps.
- The overflow check (`_OVERFLOW`, `[data-fit]`) that turns a too-long label
  into a repair request. Every new text box must carry `data-fit`.
- Content rules in `prompts/system.md`: no invented stats, CVEs, breach
  names, real IPs or account IDs.
- `templates/storyboard.yaml` stays the single home for timings, colours
  and kits. Templates hold no magic numbers.

## 3. Read first

`README.md`, `src/render.py`, `src/generate.py`, `src/gates.py`,
`src/select_rule.py`, `templates/story.html`, `templates/storyboard.yaml`,
`schemas/diagram.schema.json`, `schemas/content.schema.json`,
`prompts/system.md`, `prompts/content.md`, `prompts/diagram.md`,
`prompts/formats/*.md`, `tests/test_render.py`, `tests/test_gates.py`,
`.github/workflows/daily.yml`.

Note: on the Windows/OneDrive copy some files are hardlinked. Work from a
fresh `git clone` and `git pull` first, so `state/posted.json` is current
(the local copy stops at 2026-10-18).

## 4. Design system

### Tokens (add a `cartoon` theme to `storyboard.yaml`)

| token | value | use |
|---|---|---|
| bg | `#fdf3e1` | page, with a dot grid `#f1dfbf` 2.2px every 34px |
| ink | `#1d1b26` | text, all outlines, hard shadows |
| muted | `#5b5568` | sub text |
| faint | `#8a8398` | footer |
| card | `#ffffff` | bubbles, badges |
| code-bg | `#2b2838` | code window |
| code-ink | `#ece8f6` | code default |
| code-key | `#ffb86b` | HCL keywords / blocks |
| code-str | `#b6f09c` | strings |
| code-attr | `#9cc8ff` | arguments |
| code-num | `#6c6680` | line numbers |
| risk | `#ff5a3c` | headline accent, bad line, CTA |
| risk-tint | `rgba(255,90,60,.25)` | bad line background |
| safe | `#3fbf7f` | fixed line, PASSED |
| safe-tint | `rgba(63,191,127,.22)` | fixed line background |
| sun | `#ffcf4a` | cloud/check badge |
| shield | `#7cc4ff` / `#5aa9ec` | mascot body light / shade |

Shape language: every box has a 3.5-4px `ink` border, radius 26-30px (pills
99px), and a hard offset shadow `Npx Npx 0 ink` with N = 4 for small items,
8 for the code window. No blur shadows, no gradients except the mascot shade.

### Type

| role | font | weight / size |
|---|---|---|
| headline | Fredoka | 700, 80-88px, line-height 1.02, max 2 lines |
| badge, CTA | Fredoka | 700, 22px / 36px |
| body, bubble | Nunito | 600 / 800, 24-28px |
| code | JetBrains Mono | 500, 26-28px, line-height 1.66 |

Font files are in `docs/redesign/fonts/` (all SIL OFL). Move them to
`templates/fonts/`. Important: `render.py` uses `page.set_content(html)`,
so relative `url(...)` font paths will not resolve. Embed each font as a
`data:font/woff2;base64,...` URI from Jinja at render time (deterministic,
no network in CI), then `await document.fonts.ready` before the first
screenshot. Add a test that fails if any `@font-face` falls back.

## 5. The mascot

Original character: a rounded blue shield with big eyes and pink cheeks.
Starting artwork: `docs/redesign/reference/mascot-worried.svg`. It must stay
an original design; do not make it resemble any existing brand mascot.

Build it as one SVG body plus swappable parts so poses stay consistent:

```
templates/mascot/
  body.svg          shield outline, shade, cheeks, ground shadow
  eyes/  worried.svg  shocked.svg  happy.svg  squint.svg  closed.svg
  mouth/ o.svg  frown.svg  smile.svg  grin.svg  flat.svg
  arms/  point-left.svg  wave.svg  shrug.svg  thumbs-up.svg  hold-sign.svg
  props/ magnifier.svg  sign.svg  lock.svg  clipboard.svg
```

Poses are named combinations in `storyboard.yaml`:

| pose | eyes | mouth | arms | prop | when |
|---|---|---|---|---|---|
| worried | worried | o | point-left | - | hook: bad code on screen |
| shocked | shocked | o | shrug | - | attack beat |
| detective | squint | flat | hold-sign | magnifier | inside-the-check layout |
| reviewer | squint | frown | hold-sign | clipboard | code-review layout |
| relieved | happy | smile | wave | - | after the fix |
| proud | happy | grin | thumbs-up | lock | PASSED / outro |

Mascot motion (CSS keyframes only, seekable): idle bob 2px every 1.6s,
blink every 3.2s (eyes swap to `closed` for 2 frames), a 6-degree head tilt
on pose change, and a 0.25s squash-and-stretch when it pops in.

Write `scripts/mascot_sheet.py` that renders every pose to one contact sheet
PNG, so pose consistency can be reviewed at a glance.

## 6. Layouts: one per post format

The post format chosen for the day also chooses the layout. Map in
`storyboard.yaml` (`layout_of_format`):

| format file | layout | what the still frame shows |
|---|---|---|
| `oneline.md` | **spot** | headline, full bad code, bad line highlighted, mascot points at it with a bubble ("Psst… one line here…"). Reference image is this layout. |
| `timeline.md` | **path** | headline, 3-4 numbered step cards down the page (from the post's Step lines), last step in risk colour, then a "Fix" card. Mascot shocked beside step 1, relieved beside the fix. |
| `myth.md` | **myth** | two stacked cards: "Myth" (grey, crossed out on reveal) and "Fact" (white). Mascot shrugs at the myth, thumbs-up at the fact. Code diff strip at the bottom. |
| `inside.md` | **inside** | "Which value actually passes?" header, a table of values that FAIL vs PASS taken from the check source, mascot as detective with magnifier. |
| `review.md` | **review** | a pull-request diff view: file name, the bad line with a review comment balloon from the mascot (as reviewer), "Request changes" pill, then the suggested change. |

All five share: top badges (series number, cloud + check ID), the footer
("verified with Checkov <version>" + repo link), the dot-grid background and
the CTA pill. Build them as Jinja partials (`templates/cartoon/_base.html`,
`_code.html`, `_mascot.html`, `_bubble.html`) plus one file per layout.

Facts on screen must come from verified fields only: the code lines from
`bad_tf` / `good_tf` (or the G7-checked `code_diff`), the check ID, the
resource type, and model text that passes the gates.

## 7. Video storyboard (spot layout, 14s; the others follow the same beats)

| t (s) | beat | what moves |
|---|---|---|
| 0.0 | hook | still-complete headline + code + mascot (frame 0 is the feed thumbnail, so it must read alone) |
| 1.2 | point | mascot pops in with squash; bubble scales in from its tail |
| 2.6 | spot | bad line flashes risk-tint twice, a hand-drawn underline draws under the value |
| 4.4 | strike | bad value struck through; mascot switches to shocked |
| 5.4 | fix | good line types in character by character over the bad one |
| 7.4 | verdict | a stamp drops on the code window: "Checkov: FAILED" then flips to "PASSED" |
| 8.4 | relief | mascot to relieved, bubble text swaps to `bubble_good` |
| 10.0 | outro | everything at rest, CTA pulses once; `still_at` = 12.6 |

Keep every time in `storyboard.yaml` `beats:` / `events:` as today.

## 8. Data contract changes

Extend `schemas/diagram.schema.json` (keep existing fields that the gates use):

```json
"layout":       {"enum": ["spot", "path", "myth", "inside", "review"]},
"headline":     {"type": "string", "minLength": 12, "maxLength": 46},
"headline_accent": {"type": "string", "maxLength": 16},
"sub":          {"type": "string", "maxLength": 90},
"bubble_bad":   {"type": "string", "minLength": 8, "maxLength": 60},
"bubble_good":  {"type": "string", "minLength": 8, "maxLength": 60},
"steps":        {"type": "array", "minItems": 3, "maxItems": 4,
                 "items": {"type": "string", "maxLength": 70}},
"myth":         {"type": "string", "maxLength": 90},
"fact":         {"type": "string", "maxLength": 110},
"value_table":  {"type": "array", "maxItems": 5, "items": {
                 "type": "object", "required": ["value", "result"],
                 "properties": {"value": {"type": "string", "maxLength": 28},
                                "result": {"enum": ["FAIL", "PASS"]}}}}
```

`layout` is set by the pipeline from the day's format, not chosen by the
model. `steps` / `myth`+`fact` / `value_table` are required only for their
layout (enforce in `gates.py`, not with `oneOf`, so repair messages stay clear).

New gates:
- `headline_accent` must be a substring of `headline`.
- Bubbles and headline: no digits unless the same token appears in the code
  (stops invented numbers); no banned openers from `prompts/content.md`.
- `value_table` values must each appear in the check source code passed in
  `<rule_context>`; otherwise UNKNOWN and fall through.
- Freshness: the first three words of `headline` must not match any of the
  last 10 posts (store `headline` in `state/posted.json`).

Update `prompts/diagram.md` with the new fields, the character limits, and
one good example per layout. Tone for bubbles: friendly, short, one idea.

## 9. Variety

- `select_rule.py` already prefers a topic not in the last 3 posts, but only
  inside the cloud chosen by rotation, so a cloud with few fresh topics can
  still repeat. Make it stronger: if every candidate in the next cloud is a
  recent topic, take the best fresh-topic candidate from the following cloud
  instead. Add a test with a state that reproduces the AZURE_10 / GCP_2 /
  AWS_24 run.
- Format rotation: never the same format two days running, and every format
  at least once per 7 posts. Record `format` in `state/posted.json`.
- Mascot pose and headline accent colour therefore vary with the layout.

## 10. Phases and acceptance

1. **Foundation**: fonts embedded, `cartoon` tokens, `_base.html`. Accept:
   a fixture renders with the right fonts (test checks `document.fonts`).
2. **Mascot kit**: SVG parts, poses, `mascot_sheet.py`. Accept: contact
   sheet reviewed by me; every pose shares the identical body outline.
3. **Spot layout, still**: `tests/fixtures/s3` renders to a PNG that matches
   the reference look. Accept: me, side by side with `a5-cartoon.png`.
4. **Spot layout, video**: beats from section 7. Accept: rendering twice
   gives byte-identical MP4s; no overflow; 14s; plays on LinkedIn.
5. **Schema, prompts, gates** from section 8. Accept: tests for every new
   gate, including a failing case each.
6. **Variety** from section 9. Accept: selector and rotation tests.
7. **Other layouts**: path, myth, inside, review, one at a time, each with a
   fixture and my review.
8. **Switch over**: `daily.yml` uses the cartoon renderer; keep the old
   `story.html` behind a `--theme classic` flag for one month, then delete.
   Run the workflow with `dry_run: true` and show me the bundle.

## 11. Out of scope

Thai-language posts, new social platforms, image-generation APIs, changing
the rule catalog or priorities.
