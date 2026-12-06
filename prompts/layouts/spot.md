Layout "spot" (one-line fix): the full bad_tf on screen with the bad line
highlighted; the mascot points at it and says bubble_bad, then bubble_good
once the fix types in. The sub invites the reader to find the line.

Add:
  "bubble_bad": "8-60",
  "bubble_good": "8-60"

Example (for a security group that opens SSH to 0.0.0.0/0; do not copy it,
write one for today's code):
  "headline": "Uh oh. Port 22 is open to everyone.",
  "headline_accent": "everyone.",
  "sub": "This Terraform is valid. Checkov still says no. Can you find the line?",
  "bubble_bad": "Psst... one line here lets any IPv4 address knock!",
  "bubble_good": "Only the admin range gets in now. Phew!"
