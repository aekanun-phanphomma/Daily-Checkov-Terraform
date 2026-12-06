# CheckovDaily

One Terraform misconfiguration a day, posted to LinkedIn and a Facebook Page:
what the Checkov rule checks, why it matters, a diagram, and the misconfigured
and fixed Terraform. An LLM writes it, but **real tools decide whether it is
published**: the misconfigured example must FAIL the rule in Checkov, the fix
must PASS it, and both must pass `terraform validate`. If they do not, nothing
is posted.

```text
GitHub Actions  (cron 30 0 * * *  ==  07:30 Asia/Bangkok)
│
├─ generate job  (Gemini key only, read-only repo, no social tokens)
│   ├─ select rule        catalog/rules.yaml minus state/posted.json,
│   │                     P1 first, a fresh topic (not in the last 3 posts)
│   │                     before a recent one, rotating AWS -> Azure -> GCP
│   ├─ LLM: content       bad_tf, good_tf, why_it_matters, post_en
│   │                     in today's format (least recently used of 5,
│   │                     never yesterday's; prompts/formats/)
│   │    G1 schema        jsonschema; "UNKNOWN" -> skip rule
│   │    G6 post text     plain English, no URLs/hashtags/emoji/code
│   │    G6b fresh        no stock opener/formula line, not the last posts' open/close
│   │    G2 safety        HCL parses; no module/provider/provisioner/
│   │                     external data; only aws_/azurerm_/google_ types
│   │    G3 terraform     init -backend=false + validate (temp copy), fmt
│   │    G4 bad FAILS     checkov --check <ID>  -> in failed_checks
│   │    G5 good PASSES   <ID> passed + no P1 sibling failed + guideline URL
│   ├─ LLM: card text     headline, sub, bubbles / steps / myth+fact /
│   │                     value table (by layout), roles, code_diff
│   │    G7 diagram       roles distinct, code_diff copied from the code
│   │    G7b cartoon      layout fields present, no number that is not in
│   │                     the code, value table evidenced, fresh headline
│   │    G8 render        cartoon layout of the day's format -> 14 s MP4 +
│   │                     PNG (1200x1500), every text box must fit
│   │   any gate fails -> repair prompt with the tool output
│   │   (2 repairs per rule, shared) -> next rule (max 3 per run)
│   └─ upload bundle  |  on failure: open a GitHub issue
│
└─ publish job  (social tokens, contents: write, never runs model output)
    ├─ stage: out/today -> out/<date>/, add state entry, commit + push
    ├─ post LinkedIn (video, PNG fallback), then Facebook Page (/videos, /photos fallback)
    │   each id saved to state/posted.json the moment it is confirmed
    └─ commit state (even if a platform failed, so re-runs never duplicate)
```

Every post links to its `out/<date>/` folder, so anyone can clone the repo
and re-run the proof: `checkov -d out/<date>/bad --check <ID>`.

## Design decisions

- **The LLM drafts and the tools judge.** The model never decides that its
  own output is correct. It also gets the check's real source code (resolved
  from `checkov --list`) as context, so it does not have to guess what the
  check inspects. That is the single biggest cut in repair loops.
- **Priority is ours, not Checkov's.** Open-source Checkov has no severity
  (severity comes from Prisma Cloud and needs an API key). `P1`–`P3` in the
  catalog are a curator's call, and posts never claim "Checkov severity".
- **Every link comes from a tool.** The model is forbidden from writing URLs
  (gate G6). The post's links are the repo folder we just pushed, the check's
  source from `checkov --list` and the guideline URL from Checkov's own JSON
  report. A rule without a guideline is skipped.
- **No text-to-image models.** They misspell labels, draw arrows the wrong
  way and cannot be verified. The model writes a small JSON spec, G7 checks
  it against the verified code, and a fixed template renders it. Frames are
  seeked, not screen-recorded, so the same spec always yields the same video.
  The MP4 is not committed (~150 MB a year); the PNG is, and is the fallback
  if a video upload fails.
- **A cartoon card, one layout per format.** Every post used to render
  through one template, so every card was the same boxes and arrows. Now
  the day's post format picks one of five layouts (spot, path, myth,
  inside, review; `layout_of_format` in `templates/storyboard.yaml`), all
  built around Shield, an original mascot drawn as one SVG body plus
  swappable eyes, mouths, arms and props (`templates/mascot/`), combined
  into named poses (`python scripts/mascot_sheet.py` renders all of them).
  Facts on the card still come only from verified fields: the code rows
  are bad_tf/good_tf after `terraform fmt`, the changed lines the G7-checked
  code_diff. G7b checks the words: no number that is not a token of the
  code (a "3" does not pass because the code says aws_s3), no stock
  opener, a headline that does not start like the last ten, and in the
  "which value passes?" table only values Checkov itself judged
  (code_diff) or that the check's source -- with the base classes it
  inherits from -- contains; anything else is UNKNOWN and the next rule.
  Fonts (SIL OFL, `templates/fonts/`) are embedded as data: URIs and a
  font that fails to load is an error, never a silent fallback.
- **One stage, one story (classic card, until 2027-01-06).** The 14-second video is a single scene, not a
  before/after pair of panels: traffic floods through the open gate and the
  target is EXPOSED, the bad line is struck out and the fix types in,
  Checkov flips FAILED -> PASSED, then the same attack bursts on the closed
  gate while the allowed source still gets through. The change happens where
  the viewer is already looking, and frame 0 already shows the bad line, so
  the feed thumbnail is never a blank card. The spec has exactly the roles
  the scene draws (attacker, gate, target, optional ally), so the model
  cannot describe a picture the template cannot tell -- the old free-form
  graph produced "NSG rule -> NSG rule". The values on the gate come from
  code_diff, which G7 has matched against the code.
- **Variety is designed in, not hoped for.** The first four posts read
  alike, yet their word-trigram overlap was at most 0.08: what repeated was
  structure (a "Leaving/Exposing ..." hook, a "Checkov check CKV_X evaluates
  ..." paragraph, a "How do you ...?" closer) and topic (three SSH posts in
  a row, because every cloud's first P1 rule was SSH). So three mechanisms,
  each aimed at one of those: five post formats (attacker's timeline, code
  review comment, one-line fix, myth vs fact, inside the check), taken
  least recently used first and never two days running, each with its own
  card layout; a selector that puts a fresh topic before the cloud
  rotation, so a cloud with only recent topics left hands over to the
  next; and G6b, which rejects the stock openers and the formula line and
  a post that opens or closes the way one of the last four did (four, not
  more: "Myth:" must not collide with the myth post one cycle earlier).
  Scenarios are allowed as long as they are plainly hypothetical; facts,
  numbers and names still are not.
- **One focal point per beat (classic card).** The card has five regions (title, status,
  stage, code, log) and `templates/storyboard.yaml` names, for each beat,
  the one in focus and the ones that support it; every other region dims.
  The eye goes hook (the bad line) -> stage (attack) -> code (fix) ->
  status (FAILED -> PASSED) -> stage (gate holds) -> everything (outro,
  which is also card.png). Each beat starts half a second before its first
  change, so the viewer arrives before anything moves. Motion is fades,
  draws and short settles, each once: no glow, shake or repeating pulse.
  Timings, colours and kits are data in that file; the template holds only
  layout and motion, and tests check the storyboard stays consistent.
- **Scene kits per topic.** The log and stamps say what the fix actually
  does: a security group DENYs, a public-access block returns 403, IAM
  goes OVER-PRIVILEGED -> LEAST PRIVILEGE. Encryption and logging do not
  stop the request, so their scenes keep the traffic flowing after the fix
  (CIPHERTEXT, LOGGED) instead of drawing a block that would teach the
  wrong thing. A test fails if a catalog topic has no kit.
- **Official cloud icons, picked by code.** `catalog/icons.yaml` maps each
  resource type to the AWS or Azure architecture icon, and a test fails a PR
  that adds a rule without one. The vendors license the packs for diagrams,
  not redistribution, so they are not in the repo: CI downloads each pack,
  accepts it only if its sha256 matches the pinned one, and extracts just the
  mapped files. Icons are drawn unmodified; EXPOSED/PROTECTED effects go on
  the frame around them. No pack (or GCP, which has none yet) means neutral
  icons and a warning, never a missed post.
- **Model output is untrusted code.** `terraform init` downloads whatever the
  configuration asks for, so G2 rejects modules, third-party providers,
  provisioners and external data *before* init runs. The job that runs it
  holds no social tokens and cannot push.
- **Retry budget per rule, not per gate.** A fix for one gate can break
  another, so every repair re-runs all gates, and a shared budget of 2 keeps
  the worst case at 3 rules × 3 attempts. A rule that still fails is skipped
  for the next one. Model unavailability stops the run (not the rule's fault).
- **Proof before post, state per platform.** The bundle is pushed before
  posting so the link works immediately. LinkedIn and Facebook ids are
  recorded separately, so re-running after a partial failure only posts to
  the platform that is missing.
- **Gemini, Flash first.** Same key and fallback/retry logic as
  Daily-news-IT-Guy, but Flash before Flash-Lite: here the model writes code
  that must survive validate + Checkov, and each failed attempt costs another
  call plus a minute of tooling. See `src/llm.py`.

## Setup

### 1. Secrets (same names and values as Daily-news-IT-Guy)

Secrets cannot be copied between repositories, so set them again here.
LinkedIn and Facebook tokens can be shared by both bots.

```bash
gh secret set GEMINI_API_KEY        # https://aistudio.google.com/apikey
gh secret set LINKEDIN_ACCESS_TOKEN # scope: openid profile w_member_social
gh secret set LINKEDIN_AUTHOR_URN   # urn:li:person:<id>  (optional, skips /userinfo)
gh secret set FACEBOOK_PAGE_ID
gh secret set FACEBOOK_PAGE_TOKEN   # Page token, not a user token
```

A platform without its secrets is skipped, not failed. Setting only half of
the Facebook pair is an error.

### 2. Variables

```bash
gh variable set LINKEDIN_TOKEN_ISSUED --body 2026-10-16   # day the token was issued
# optional overrides, no commit needed:
gh variable set GEMINI_MODEL     --body "gemini-3.7-flash,gemini-3.5-flash"
gh variable set LINKEDIN_VERSION --body 202601
# official icons (optional): the pack download URLs; sha256 is pinned in catalog/icons.yaml
# (from aws.amazon.com/architecture/icons and learn.microsoft.com/azure/architecture/icons)
gh variable set AWS_ICONS_URL   --body "https://d1.awsstatic.com/onedam/marketing-channels/website/public/shared/architecture-icon-release/Icon-package_07312026.5846e92413caa21490223536cc97f1269e44fa92.zip"
gh variable set AZURE_ICONS_URL --body "https://arch-center.azureedge.net/icons/Azure_Public_Service_Icons_V24.zip"
```

`linkedin-token-check` opens an issue when the token has less than 10 days
left. It expires 60 days after issue and cannot be refreshed automatically.

### 3. First run

Actions → **checkov-daily** → Run workflow → tick **dry run**. It generates,
runs every gate, uploads the bundle as an artifact and prints the post,
without committing or posting anything. Untick it to publish for real.

## Local development

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv -r requirements.txt
.venv/Scripts/python -m playwright install chromium     # Linux/macOS: .venv/bin/python

python src/icons.py extract ~/Downloads/Icon-package_*.zip ~/Downloads/Azure_Public_Service_Icons_*.zip

python -m pytest -q                       # fast tests incl. catalog drift
RUN_SLOW=1 python -m pytest -q            # + end-to-end on the S3 fixture

# whole pipeline without an API key, replaying a recorded answer
LLM_FIXTURE_DIR=tests/fixtures/s3 python src/generate.py --rule CKV_AWS_53
python src/publish.py post --dry-run --dir out/today
python src/select_rule.py                 # preview the queue
```

## Operating it

| Event | What happens | What to do |
| --- | --- | --- |
| No rule passed today | Issue "no post for <date>" with each rule's failing gate | If one rule keeps failing, set `enabled: false` on it |
| LinkedIn 401 | Job fails, Facebook still posts, re-run posts LinkedIn only | Refresh the token, update secret + `LINKEDIN_TOKEN_ISSUED` |
| LinkedIn 426 | Version retired | Set `LINKEDIN_VERSION` to a current `YYYYMM` |
| Bump Checkov | `tests/test_catalog.py` flags IDs that moved | Fix the catalog, then bump |
| Catalog exhausted | generate exits 1 → issue | Add rules (verify with `checkov --list`) |
| Warning "aws icons unavailable" | Card uses neutral icons | Vendor shipped a new pack: download it, re-pin `sha256` in `catalog/icons.yaml`, check the mapped paths still exist |

## Layout

```text
catalog/rules.yaml        curated rules (verified against pinned Checkov)
catalog/icons.yaml        resource type -> official icon, pinned pack hashes
state/posted.json         history, one entry per day, ids per platform
prompts/                  system, content, diagram, repair
prompts/formats/          the five post formats, one per day in turn
schemas/                  content + diagram JSON schemas
src/select_rule.py        catalog + state -> ordered candidates
src/generate.py           LLM calls, repair loop, rule fallback
src/gates.py              G1-G7
src/render.py             G8: spec -> card HTML -> MP4 + PNG (Playwright)
src/icons.py              verify icon packs, extract the mapped icons
src/publish.py            stage, LinkedIn, Facebook
templates/storyboard.yaml every timing, colour, size and kit; layouts, poses
templates/cartoon/        _base + partials, one template per layout
templates/mascot/         Shield: body.svg + eyes/ mouth/ arms/ props/
templates/fonts/          Fredoka, Nunito, JetBrains Mono (SIL OFL)
templates/story.html      the classic card (--theme classic, until 2027-01-06)
src/cartoon.py            verified bundle -> rows/steps/table a layout draws
src/mascot.py             poses + track -> animated, seekable SVG
scripts/mascot_sheet.py   every pose on one contact sheet
prompts/layouts/          per-layout card brief with an example
icons/vendor/             extracted icons (gitignored)
tests/                    unit tests + S3 fixture end-to-end
out/<date>/               published bundles: bad/ good/ card.png post.txt meta.json
```
