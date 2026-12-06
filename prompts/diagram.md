The Terraform below has been verified: bad_tf FAILS {{check_id}} and good_tf
PASSES it ({{check_name}}). Write the text for today's card. The card is a
cartoon: a friendly shield mascot reacts while the bad line is found,
struck out and fixed. The code itself is drawn from bad_tf and good_tf by
the pipeline; you write the words around it.

<rule_context>
check_source_code (the check, then the checkov base classes it inherits
from; this code decides PASS/FAIL):
{{source_code}}
</rule_context>
<bad_tf>
{{bad_tf}}
</bad_tf>
<good_tf>
{{good_tf}}
</good_tf>

Return ONE JSON object with these keys (limits are characters, enforced):
{
  "headline": "12-46: the hook, readable in a feed thumbnail",
  "headline_accent": "2-16: a word or two copied EXACTLY from headline; drawn in colour",
  "sub": "12-90: one or two short sentences under the headline",
  "title": "5-60: plain description of the fix, used as alt text",
  "attacker": {"type": "internet", "label": "<= 22"},
  "gate": {"label": "<= 22"},
  "target": {"label": "<= 22"},
  "attack_label": "<= 28",
  "risk_callout": "5-90",
  "control_callout": "5-90",
  "code_diff": ["- <line from bad_tf>", "+ <line from good_tf>"],
  ...plus the fields today's layout needs (below)
}

Today's layout: {{layout}}.
{{layout_brief}}

Rules for every field:
- Headline: short, concrete and a little playful ("Uh oh. Port 22 is open
  to everyone." is the tone). At most two lines on the card.
- Numbers: only numbers that appear in bad_tf or good_tf (a port, a CIDR,
  a version). No counts, percentages, durations or statistics.
- Do not open the headline or a bubble with "Leaving", "Exposing",
  "Publicly", "Unrestricted", "Misconfigured", "Imagine", "Did you know"
  or "In today's".
- Bubbles (when the layout has them) are the mascot talking: friendly,
  short, one idea each. bubble_bad reacts to the problem, bubble_good to
  the fix.
- English only. No emoji, URLs, hashtags or markdown.
- Do NOT include a "layout" key: the pipeline sets it.

Roles (the alt text and the classic card use them):
- attacker: who reaches the target in bad_tf. "type" is "internet" (anyone,
  anonymous) or "user" (an authenticated principal, a workload, a role).
- gate: the control that {{check_id}} is about, the thing the fix changes,
  named the way an engineer would ("NSG rule", "Security group",
  "Public access block", "Bucket policy", "Key policy").
- target: what the attacker is after ("Target VM", "S3 bucket"). Never the
  same thing as the gate.
- ally: OPTIONAL. Only when good_tf still lets a legitimate source through
  (for example SSH restricted to an internal range: "Admin subnet").
- attack_label: the protocol, port or API, e.g. "TCP 22 (SSH)", "s3:GetObject".
- All four labels must differ from each other.

code_diff: 2 to 6 lines. Lines starting with "- " are copied from bad_tf,
lines starting with "+ " from good_tf, without trailing comments. They are
checked against the code character for character (ignoring repeated
spaces). Put the line that matters most first: the card highlights it.
