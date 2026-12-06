Layout "review" (code review comment): a pull-request view of main.tf with
the bad line highlighted; the mascot leaves bubble_bad as a review comment
on it and requests changes; a suggested change shows code_diff; after the
fix the mascot approves with bubble_good. Hypothetical, no names.

Add:
  "bubble_bad": "8-60",
  "bubble_good": "8-60"

Example (security group, SSH open to 0.0.0.0/0; write today's own):
  "headline": "One line I would not approve today.",
  "headline_accent": "not approve",
  "sub": "A pull request opens SSH to the world. Here is the review.",
  "bubble_bad": "This opens SSH to every address. Can we scope it?",
  "bubble_good": "Scoped to the admin range. Approved!"
