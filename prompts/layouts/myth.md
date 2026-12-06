Layout "myth" (myth vs fact): a grey "Myth" card that gets crossed out,
a white "Fact" card under it, then the code_diff. The myth is a belief
that leads engineers to write bad_tf, stated as a belief and never
attributed to anyone; the fact says, technically, why it is wrong.

Add:
  "myth": "12-90",
  "fact": "12-110"

Example (security group, SSH open to 0.0.0.0/0; write today's own):
  "headline": "Key-only SSH makes an open port fine?",
  "headline_accent": "fine?",
  "sub": "A common shortcut, and why Checkov still flags it.",
  "myth": "With password login off, leaving port 22 open to the internet is harmless.",
  "fact": "Every scanner can still reach sshd, so any key leak or daemon bug is one hop from a shell."
