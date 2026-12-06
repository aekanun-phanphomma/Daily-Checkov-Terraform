import generate
from generate import FORMATS, RECENT_POSTS, post_format, prompt


def run_rotation(state: dict, days: int) -> list[str]:
    """Simulate the daily job: pick a format, record it, repeat."""
    seen = []
    for day in range(days):
        fmt = post_format(state)
        seen.append(fmt)
        state["posts"].append({"date": f"2027-01-{day + 1:02d}", "format": fmt})
    return seen


def test_never_the_same_format_twice_and_each_at_least_once_per_seven(tmp_path, monkeypatch):
    monkeypatch.setattr(generate, "OUT_DIR", tmp_path)
    # From an empty history, from a lopsided one, and after a manual extra
    # post that repeated a format: the old count-modulo rotation broke on
    # the last two.
    for history in ([], ["myth"] * 6, ["review", "review", "oneline", None, "timeline"]):
        state = {"posts": [{"date": f"2026-12-{i + 1:02d}", "format": f}
                           for i, f in enumerate(history)]}
        seen = run_rotation(state, 40)
        allf = [p["format"] for p in state["posts"]][len(history):]
        assert all(a != b for a, b in zip(allf, allf[1:], strict=False)), seen
        for start in range(len(seen) - 6):
            assert set(seen[start:start + 7]) == set(FORMATS), (history, seen)


def test_format_history_falls_back_to_the_bundle_meta(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(generate, "OUT_DIR", tmp_path)
    (tmp_path / "2026-11-01").mkdir()
    (tmp_path / "2026-11-01" / "meta.json").write_text(json.dumps({"format": "inside"}))
    state = {"posts": [{"date": "2026-11-01"}, {"date": "2026-11-02"}]}
    assert generate.format_history(state) == ["inside", None]


def test_every_format_has_a_prompt():
    for name in FORMATS:
        text = prompt(f"formats/{name}")
        assert text.startswith("Format:")
        # Every format names the check, so the post can never drop it.
        assert "{{check_id}}" in text


def test_freshness_window_is_shorter_than_a_format_cycle():
    # Otherwise "Myth:" would collide with the myth post one cycle earlier.
    assert RECENT_POSTS < len(FORMATS)


def test_recent_posts_reads_published_bundles_oldest_first(tmp_path, monkeypatch):
    import json
    for name, text in [("2026-10-16", "a"), ("2026-10-16-2", "b"), ("2026-10-17", "c"),
                       ("today", "skip")]:
        (tmp_path / name).mkdir()
        (tmp_path / name / "content.json").write_text(json.dumps({"post_en": text}))
    monkeypatch.setattr(generate, "OUT_DIR", tmp_path)
    assert generate.recent_posts(2) == ["b", "c"]
