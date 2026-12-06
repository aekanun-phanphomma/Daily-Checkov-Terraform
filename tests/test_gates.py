import copy
import json
from pathlib import Path

import pytest

from common import Rule
from gates import (GateFailure, gate_diagram, gate_fresh, gate_post, gate_safety, gate_schema,
                   normalize_code_line)

FIXTURE = Path(__file__).parent / "fixtures" / "s3"
CONTENT = json.loads((FIXTURE / "content.json").read_text())
DIAGRAM = json.loads((FIXTURE / "diagram.json").read_text())
RULE = Rule("CKV_AWS_53", "aws", "aws_s3_bucket_public_access_block", "P1", "x")


def fails(gate, *args, repairable=True):
    with pytest.raises(GateFailure) as info:
        gate(*args)
    assert info.value.repairable is repairable
    return info.value.detail


def test_fixture_passes_static_gates():
    gate_schema(CONTENT)
    gate_post(CONTENT)
    gate_safety(CONTENT["bad_tf"], "bad_tf", RULE)
    gate_safety(CONTENT["good_tf"], "good_tf", RULE)
    gate_diagram(DIAGRAM, CONTENT["bad_tf"], CONTENT["good_tf"])


def test_schema_rejects_missing_key():
    broken = {k: v for k, v in CONTENT.items() if k != "post_en"}
    assert "post_en" in fails(gate_schema, broken)


def test_unknown_is_not_repairable():
    broken = {**CONTENT, "why_it_matters": ["UNKNOWN because no context given"] * 3}
    fails(gate_schema, broken, repairable=False)


@pytest.mark.parametrize("snippet, expected", [
    ('module "x" {\n  source = "git::https://example.com/x"\n}\n', "module"),
    ('provider "aws" {\n  region = "us-east-1"\n}\n', "provider"),
    ('data "external" "x" {\n  program = ["sh"]\n}\n', "external"),
    ('resource "null_resource" "x" {}\n', "null_resource"),
    ('resource "aws_instance" "x" {\n  ami = "a"\n  provisioner "local-exec" {\n'
     '    command = "id"\n  }\n}\n', "provisioner"),
])
def test_safety_rejects_untrusted_constructs(snippet, expected):
    assert expected in fails(gate_safety, CONTENT["bad_tf"] + snippet, "bad_tf", RULE)


def test_safety_requires_the_rule_resource():
    tf = 'resource "aws_s3_bucket" "data" {\n  bucket = "x"\n}\n'
    assert "aws_s3_bucket_public_access_block" in fails(gate_safety, tf, "bad_tf", RULE)


def test_safety_reports_hcl_syntax_errors():
    assert "does not parse" in fails(gate_safety, 'resource "aws_s3_bucket" {', "bad_tf", RULE)


@pytest.mark.parametrize("extra, expected", [
    (" See https://example.com", "URL"),
    (" #Terraform", "hashtag"),
    (" ทดสอบ", "Thai"),
    (" \U0001F680", "emoji"),
])
def test_post_must_be_plain_english(extra, expected):
    assert expected in fails(gate_post, {**CONTENT, "post_en": CONTENT["post_en"] + extra})


def test_code_diff_must_come_from_the_code():
    spec = copy.deepcopy(DIAGRAM)
    spec["code_diff"][1] = "+ block_public_acls = maybe"
    assert "does not appear in good_tf" in fails(
        gate_diagram, spec, CONTENT["bad_tf"], CONTENT["good_tf"])


def test_roles_must_be_different_things():
    # The old card drew "NSG Rule -> NSG Rule": one thing guarding itself.
    spec = copy.deepcopy(DIAGRAM)
    spec["target"]["label"] = "public  ACCESS block"
    assert "same label" in fails(gate_diagram, spec, CONTENT["bad_tf"], CONTENT["good_tf"])
    spec = copy.deepcopy(DIAGRAM)
    spec["ally"] = {"label": "Anonymous client"}
    assert "same label" in fails(gate_diagram, spec, CONTENT["bad_tf"], CONTENT["good_tf"])


def test_spec_is_one_path_not_a_graph():
    # Free-form nodes/edges let the model draw pictures the story template
    # cannot tell; the schema now only has the roles the card draws.
    spec = copy.deepcopy(DIAGRAM)
    spec.pop("gate")
    assert "gate" in fails(gate_diagram, spec, CONTENT["bad_tf"], CONTENT["good_tf"])
    spec = copy.deepcopy(DIAGRAM)
    spec["attacker"]["type"] = "control"
    assert "control" in fails(gate_diagram, spec, CONTENT["bad_tf"], CONTENT["good_tf"])


def test_extra_keys_and_aligned_diff_lines_are_tidied_not_failed():
    # Both cost a repair each on the first real run.
    spec = copy.deepcopy(DIAGRAM)
    spec["metadata"] = {"model": "x"}
    spec["code_diff"][0] = "-   block_public_acls       = false"
    gate_diagram(spec, CONTENT["bad_tf"], CONTENT["good_tf"])
    assert "metadata" not in spec
    assert spec["code_diff"][0] == "- block_public_acls = false"
    content = {**CONTENT, "notes": "extra"}
    gate_schema(content)
    assert "notes" not in content


def test_normalize_ignores_alignment_and_comments():
    assert normalize_code_line("  block_public_acls       = true # FIX: x") == \
        "block_public_acls = true"


# G6b: the seams that made the first posts read alike.
RECENT = [
    "Leaving SSH exposed to the public internet creates a vector.\n\nBody.\n\n"
    "How do you currently verify management ports are private?",
]


@pytest.mark.parametrize("post, expected", [
    ("Exposing port 22 invites attacks.\n\nBody text here.", "stock word"),
    ("Port 22 was open.\n\nCheckov check CKV_AWS_24 evaluates security groups.", "formula"),
    ("Leaving nothing to chance.\n\nBody.", "stock word"),
    ("Port 22 was open.\n\nBody.\n\nHow do you currently audit this?", "closing"),
])
def test_post_must_not_reuse_recent_seams(post, expected):
    assert expected in fails(gate_fresh, post, RECENT)


def test_first_word_must_differ_from_recent_openings():
    recent = ["Port 22 sat open on a test VM.\n\nBody.\n\nWould CI catch it?"]
    assert "first word" in fails(gate_fresh, "Port 3389 too.\n\nBody.\n\nThoughts?", recent)
    gate_fresh("One wildcard did it.\n\nBody.\n\nThoughts?", recent)


def test_fresh_post_passes_with_and_without_history():
    post = "One wildcard in source_address_prefix.\n\nStep 1: a scan.\n\nWould your pipeline stop it?"
    gate_fresh(post, RECENT)
    gate_fresh(post, [])


# G7b: the cartoon card's words.
from gates import LAYOUT_FIELDS, gate_cartoon  # noqa: E402

SOURCE = "class S3BlockPublicACLs: def get_inspected_key(self): return 'block_public_acls'"


def cartoon(layout="spot", **changes):
    spec = copy.deepcopy(DIAGRAM)
    spec.update(layout=layout, **changes)
    return spec


def g7b(spec, recent=()):
    gate_cartoon(spec, CONTENT["bad_tf"], CONTENT["good_tf"], SOURCE, list(recent))


def test_fixture_passes_g7b_in_every_layout():
    for layout in LAYOUT_FIELDS:
        g7b(cartoon(layout))


@pytest.mark.parametrize("layout, field", [(lay, f) for lay, fs in LAYOUT_FIELDS.items() for f in fs])
def test_each_layout_requires_its_fields(layout, field):
    spec = cartoon(layout)
    spec.pop(field)
    assert field in fails(g7b, spec)


def test_headline_accent_must_be_inside_the_headline():
    assert "headline_accent" in fails(g7b, cartoon(headline_accent="nobody."))


@pytest.mark.parametrize("field, text", [
    ("headline", "90% of buckets leak like everyone."),
    # "3" is inside aws_s3_bucket: numbers match whole tokens, not substrings.
    ("bubble_bad", "This lets 3 million people read it!"),
    ("sub", "Fixed in 5 minutes, flagged in 2."),
])
def test_numbers_not_in_the_code_are_rejected(field, text):
    assert "number" in fails(g7b, cartoon(**{field: text}))


def test_numbers_from_the_code_and_tech_names_are_fine():
    g7b(cartoon(bubble_bad="S3 lets IPv4 clients in when this is false!"))
    sg_bad = 'resource "aws_security_group" "x" {\n  ingress {\n    from_port = 22\n  }\n}\n'
    spec = cartoon(headline="Uh oh. Port 22 is open to everyone.")
    gate_cartoon(spec, sg_bad, sg_bad, SOURCE, [])


def test_steps_are_checked_for_numbers_too():
    spec = cartoon("path")
    spec["steps"][1] = "Within 4 hours a scanner finds the bucket"
    assert "steps[1]" in fails(g7b, spec)


@pytest.mark.parametrize("field", ["headline", "bubble_bad", "bubble_good"])
def test_stock_openers_are_rejected(field):
    spec = cartoon(**{field: "Leaving this flag off exposes data."})
    if field == "headline":
        spec["headline_accent"] = "exposes data."
    assert "stock word" in fails(g7b, spec)


def test_value_table_values_need_evidence():
    # From code_diff (Checkov judged them) -> fine; the result must agree.
    g7b(cartoon("inside"))
    wrong = cartoon("inside", value_table=[{"value": "false", "result": "PASS"},
                                           {"value": "true", "result": "PASS"}])
    assert "Checkov showed it FAIL" in fails(g7b, wrong)
    # In the check source -> fine.
    g7b(cartoon("inside", value_table=[{"value": "false", "result": "FAIL"},
                                       {"value": "block_public_acls", "result": "PASS"}]))
    # Neither -> UNKNOWN, not repairable: the next rule.
    guessed = cartoon("inside", value_table=[{"value": "false", "result": "FAIL"},
                                             {"value": "\"maybe\"", "result": "PASS"}])
    assert "UNKNOWN" in fails(g7b, guessed, repairable=False)


def test_headline_must_not_start_like_a_recent_one():
    recent = ["One false flag leaks everything", "Another headline entirely"]
    assert "recent post" in fails(g7b, cartoon(), recent)
    g7b(cartoon(), ["One true flag", "False flags everywhere"])


def test_diagram_schema_accepts_the_layout_set_by_the_pipeline():
    spec = cartoon("myth")
    gate_diagram(spec, CONTENT["bad_tf"], CONTENT["good_tf"])
    assert spec["layout"] == "myth"
    spec["layout"] = "poster"
    assert "layout" in fails(gate_diagram, spec, CONTENT["bad_tf"], CONTENT["good_tf"])
