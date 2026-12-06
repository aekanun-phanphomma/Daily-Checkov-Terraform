Layout "path" (attacker's timeline): 3 or 4 numbered step cards down the
page, what an attacker can do next because of the bad value, the last
step being the damage. Then a "Fix" card with code_diff. Steps are a
plainly hypothetical illustration: no durations, counts or real incidents.

Add:
  "steps": ["8-70", "8-70", "8-70"]      (3 or 4 items)

Example (security group, SSH open to 0.0.0.0/0; write today's own):
  "headline": "Four steps from 0.0.0.0/0 to a shell.",
  "headline_accent": "a shell.",
  "sub": "Nothing here is exotic. It only needs one open port.",
  "steps": ["A scanner finds TCP 22 answering on a public IP",
            "It tries common usernames and leaked keys over SSH",
            "One login works: the attacker has a shell on the host",
            "From there it reaches everything the instance can reach"]
