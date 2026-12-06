"""End-to-end with the recorded S3 answer: real terraform, real Checkov.

Slow (provider download + three Checkov runs + Chromium), so opt-in:
RUN_SLOW=1 pytest
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytestmark = pytest.mark.skipif(not os.environ.get("RUN_SLOW"),
                                reason="set RUN_SLOW=1 for the end-to-end run")


def test_s3_fixture_passes_every_gate(tmp_path):
    env = {**os.environ, "LLM_FIXTURE_DIR": str(ROOT / "tests/fixtures/s3")}
    proc = subprocess.run(
        [sys.executable, "src/generate.py", "--dir", str(tmp_path), "--rule", "CKV_AWS_53"],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=900)
    assert proc.returncode == 0, proc.stderr[-3000:]
    meta = json.loads((tmp_path / "meta.json").read_text())
    assert meta["guideline_url"].startswith("https://")
    assert (tmp_path / "card.png").stat().st_size > 10_000
    # LinkedIn rejects videos under 75 KB.
    assert (tmp_path / "card.mp4").stat().st_size > 75_000
    assert not (tmp_path / "bad" / ".terraform").exists()
    assert meta["theme"] == "cartoon" and meta["layout"] and meta["series"] > 0


def test_cartoon_video_is_deterministic_and_14_seconds(tmp_path):
    """Same spec, same pixels: two renders give byte-identical MP4s."""
    import hashlib
    import re

    import imageio_ffmpeg

    sys.path.insert(0, str(ROOT / "src"))
    from render import DURATION, render_card

    fixture = ROOT / "tests/fixtures/s3"
    spec = {**json.loads((fixture / "diagram.json").read_text()), "layout": "spot"}
    content = json.loads((fixture / "content.json").read_text())
    rule = {"id": "CKV_AWS_53", "cloud": "aws", "resource": "aws_s3_bucket_public_access_block",
            "topic": "public-exposure"}
    digests = []
    for run in ("a", "b"):
        (tmp_path / run).mkdir()
        render_card(spec, rule, tmp_path / run, theme="cartoon", series=1, content=content)
        digests.append(hashlib.sha256((tmp_path / run / "card.mp4").read_bytes()).hexdigest())
    assert digests[0] == digests[1]
    probe = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(tmp_path / "a" / "card.mp4")],
                           capture_output=True, text=True)
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", probe.stderr).groups()
    assert abs(int(h) * 3600 + int(m) * 60 + float(s) - DURATION) < 0.05
    assert "h264" in probe.stderr and "yuv420p" in probe.stderr
