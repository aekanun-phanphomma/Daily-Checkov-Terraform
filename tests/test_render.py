import copy
import json
from pathlib import Path

import pytest

import icons
from render import ATTACKER_IPS, ICONS, TYPE_ICON, build_story, pick_icon

DIAGRAM = json.loads((Path(__file__).parent / "fixtures" / "s3" / "diagram.json").read_text())
RULE = {"id": "CKV_AWS_53", "cloud": "aws", "resource": "aws_s3_bucket_public_access_block"}


@pytest.fixture(autouse=True)
def no_vendor_icons(tmp_path, monkeypatch):
    # Rendering decisions must not depend on whether this machine has packs.
    monkeypatch.setattr(icons, "VENDOR_DIR", tmp_path)


def test_gate_shows_the_first_verified_diff_pair():
    story = build_story(DIAGRAM, RULE)
    assert story["gate"]["before"] == "block_public_acls = false"
    assert story["gate"]["after"] == "block_public_acls = true"
    assert story["target"]["icon"] == "bucket" and story["target"]["img"] is None
    # Seen in the first real run: the gate must not borrow the target's icon.
    assert story["gate"]["icon"] == "lock"


def test_log_uses_documentation_ips_and_the_allowed_cidr():
    spec = copy.deepcopy(DIAGRAM)
    spec["ally"] = {"label": "Admin subnet"}
    spec["code_diff"] = ['- cidr_blocks = ["0.0.0.0/0"]', '+ cidr_blocks = ["10.20.30.0/24"]']
    story = build_story(spec, RULE)
    assert story["log_before"][0]["text"].startswith(ATTACKER_IPS[0])
    allowed = [r["text"] for r in story["log_after"] if r["allowed"]]
    assert allowed and all(t.startswith("10.20.30.12") for t in allowed)
    assert story["ally"]["icon"] == "network"


def test_long_diff_gives_up_the_log_before_the_card_overflows():
    spec = copy.deepcopy(DIAGRAM)
    spec["code_diff"] += ["- restrict_public_buckets = false", "+ restrict_public_buckets = true"]
    assert len(build_story(spec, RULE)["log_before"]) == 3
    spec["ally"] = {"label": "Admin role"}
    assert build_story(spec, RULE)["log_before"] == []


@pytest.mark.parametrize("label, resource, expected", [
    ("S3 Bucket", "aws_s3_bucket_public_access_block", "bucket"),
    ("Web SG", "aws_security_group", "firewall"),
    ("Orders DB", "aws_db_instance", "database"),
    ("Key Vault", "azurerm_key_vault", "key"),
    ("GKE cluster", "google_container_cluster", "cluster"),
    ("Function", "aws_lambda_function_url", "function"),
    ("Thing", "google_compute_instance", "server"),
])
def test_resource_icon_is_inferred_from_label_and_type(label, resource, expected):
    assert pick_icon({"type": "resource", "label": label}, resource) == expected


def test_model_icon_wins_and_other_types_use_their_default():
    assert pick_icon({"type": "resource", "label": "x", "icon": "queue"}, "aws_s3_bucket") == "queue"
    assert pick_icon({"type": "internet", "label": "Anyone"}, "aws_s3_bucket") == "globe"
    assert set(TYPE_ICON.values()) <= ICONS


def test_every_catalog_topic_has_a_scene_kit():
    from common import load_catalog
    from render import KIT_OF_TOPIC, KITS
    missing = sorted({r.topic for r in load_catalog()} - set(KIT_OF_TOPIC))
    assert not missing, f"add to KIT_OF_TOPIC: {missing}"
    assert set(KIT_OF_TOPIC.values()) <= set(KITS)


def test_fixes_that_do_not_block_are_not_drawn_as_blocking():
    # Logging records the call; encryption makes the read useless. Neither
    # stops the request, so the after-scene must not show it stopped.
    for topic in ("logging", "encryption-at-rest", "transport-security"):
        assert build_story(DIAGRAM, {**RULE, "topic": topic})["kit"]["blocks"] is False
    assert build_story(DIAGRAM, {**RULE, "topic": "network-ingress"})["kit"]["blocks"] is True


def test_log_column_fits_the_longest_source():
    spec = {**DIAGRAM, "attacker": {"type": "user", "label": "Stolen access key"}}
    row = build_story(spec, RULE)["log_before"][0]["text"]
    assert row.startswith("Stolen access key  ")


def test_storyboard_is_consistent():
    from render import STORYBOARD, STILL_AT, TIMELINE, DURATION
    beats, regions = STORYBOARD["beats"], set(STORYBOARD["focus"]["regions"])
    starts = [b["at"] for b in beats]
    assert starts[0] == 0 and starts == sorted(starts) and starts[-1] < DURATION
    for b in beats:
        named = set(b.get("support", [])) | (set() if b["focus"] == "all" else set(b["focus"]))
        assert named <= regions, b["name"]
        # One focal point at a time: only the outro hands focus to everything.
        assert b["focus"] == "all" or len(b["focus"]) == 1, b["name"]
    assert all(0 < at < DURATION for at in TIMELINE.values())
    assert STILL_AT >= beats[-1]["at"] + STORYBOARD["focus"]["ramp"], "card.png must be the outro"


def test_focus_ramps_between_beats_and_ends_at_full_contrast():
    from render import STORYBOARD, focus_keyframes
    frames = focus_keyframes()
    levels = STORYBOARD["focus"]["levels"]
    assert set(frames) == set(STORYBOARD["focus"]["regions"])
    for stops in frames.values():
        pcts = [p for p, _ in stops]
        assert pcts[0] == 0 and pcts[-1] == 100 and pcts == sorted(pcts)
        assert stops[-1][1] == levels["focus"]
    # Frame 0 is the thumbnail: the bad line in the code panel is the focus.
    assert frames["code"][0][1] == levels["focus"]


def test_open_gate_flood_ends_before_the_fix_beat():
    from render import STORYBOARD, TIMELINE, packet_schedule
    fix_beat = next(b["at"] for b in STORYBOARD["beats"] if b["name"] == "fix")
    packets = packet_schedule()
    assert packets["flood"] and max(packets["flood"]) + 1.0 <= fix_beat   # 1 s ride
    assert min(packets["stopped"]) >= TIMELINE["safe"]


def test_classic_theme_still_renders_until_it_is_removed():
    from render import render_html
    html = render_html(DIAGRAM, {**RULE, "topic": "public-exposure"}, theme="classic")
    assert "checkov --check CKV_AWS_53" in html and "class=\"stage\"" in html
