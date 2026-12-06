Layout "inside" (inside the check): a table titled "Which value actually
passes?" listing values of the argument the check inspects, each marked
FAIL or PASS. Take values and results ONLY from check_source_code (and
the values in code_diff, which Checkov has already judged). A value that
is in neither is rejected and the rule is skipped, so do not guess. If the
source does not make the values clear, write UNKNOWN as a value.

Add:
  "value_table": [{"value": "<= 28", "result": "FAIL" or "PASS"}, ...]   (2 to 5 rows)

Example (a check whose source fails on 0.0.0.0/0 and ::/0; write today's
own from today's source):
  "headline": "Which CIDR does Checkov actually reject?",
  "headline_accent": "reject?",
  "sub": "Not every wide range fails. Here is what the check reads.",
  "value_table": [{"value": "0.0.0.0/0", "result": "FAIL"},
                  {"value": "::/0", "result": "FAIL"},
                  {"value": "10.0.0.0/16", "result": "PASS"}]
