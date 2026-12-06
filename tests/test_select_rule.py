from common import Rule
from select_rule import ordered_candidates


def rule(id, cloud, priority="P1", enabled=True):
    return Rule(id=id, cloud=cloud, resource="r", priority=priority, topic="t",
                enabled=enabled)


CATALOG = [
    rule("A1", "aws"), rule("A2", "aws"), rule("Z1", "azure"), rule("G1", "gcp"),
    rule("A3", "aws", priority="P2"), rule("OFF", "gcp", enabled=False),
]


def ids(rules):
    return [r.id for r in rules]


def test_empty_history_starts_with_aws_p1():
    assert ids(ordered_candidates(CATALOG, {"posts": []})) == ["A1", "A2", "Z1", "G1", "A3"]


def test_rotates_to_cloud_after_last_posted():
    state = {"posts": [{"check_id": "A1", "cloud": "aws"}]}
    assert ids(ordered_candidates(CATALOG, state)) == ["Z1", "G1", "A2", "A3"]


def test_p1_is_exhausted_before_p2():
    state = {"posts": [{"check_id": i, "cloud": c}
                       for i, c in [("A1", "aws"), ("A2", "aws"), ("Z1", "azure")]]}
    assert ids(ordered_candidates(CATALOG, state)) == ["G1", "A3"]


def test_disabled_and_posted_rules_are_never_offered():
    state = {"posts": [{"check_id": "G1", "cloud": "gcp"}]}
    assert "OFF" not in ids(ordered_candidates(CATALOG, state))
    assert "G1" not in ids(ordered_candidates(CATALOG, state))


def test_recent_topic_waits_its_turn_within_the_cloud():
    # Each cloud's first P1 was SSH, so three SSH posts went out in a row.
    catalog = [Rule("Z_SSH", "azure", "r", "P1", "network-ingress"),
               Rule("Z_BLOB", "azure", "r", "P1", "public-exposure"),
               Rule("G_SSH", "gcp", "r", "P1", "network-ingress"),
               Rule("A_SSH", "aws", "r", "P1", "network-ingress")]
    state = {"posts": [{"check_id": "A_SSH", "cloud": "aws"}]}
    # Cloud rotation still wins (azure next), but not SSH again within it.
    assert ids(ordered_candidates(catalog, state))[:2] == ["Z_BLOB", "Z_SSH"]


def test_a_cloud_with_only_recent_topics_hands_over_to_the_next_fresh_one():
    # The AZURE_10 / GCP_2 / AWS_24 run: every cloud's first P1 was SSH. Even
    # with topic-aware ordering inside a cloud, AWS (next in rotation) had
    # only SSH left at P1 -- so the fresh topic in the following cloud wins.
    catalog = [Rule("CKV_AWS_24", "aws", "r", "P1", "network-ingress"),
               Rule("CKV_AWS_25", "aws", "r", "P1", "network-ingress"),
               Rule("CKV_AZURE_10", "azure", "r", "P1", "network-ingress"),
               Rule("CKV_AZURE_B", "azure", "r", "P1", "public-exposure"),
               Rule("CKV_GCP_2", "gcp", "r", "P1", "network-ingress"),
               Rule("CKV_GCP_B", "gcp", "r", "P1", "iam-wildcard")]
    state = {"posts": [{"check_id": "CKV_AZURE_10", "cloud": "azure"},
                       {"check_id": "CKV_GCP_2", "cloud": "gcp"}]}
    queue = ids(ordered_candidates(catalog, state))
    assert queue[0] == "CKV_AZURE_B"            # not a third SSH post (CKV_AWS_24)
    assert queue[:2] == ["CKV_AZURE_B", "CKV_GCP_B"] and queue[2:] == ["CKV_AWS_24", "CKV_AWS_25"]


def test_rotation_is_unchanged_when_the_next_cloud_has_a_fresh_topic():
    catalog = [Rule("A_NEW", "aws", "r", "P1", "secrets"),
               Rule("Z_NEW", "azure", "r", "P1", "logging"),
               Rule("G_SSH", "gcp", "r", "P1", "network-ingress")]
    state = {"posts": [{"check_id": "G_SSH", "cloud": "gcp"}]}
    assert ids(ordered_candidates(catalog, state))[0] == "A_NEW"
