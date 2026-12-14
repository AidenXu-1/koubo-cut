#!/usr/bin/env python3
"""Validate the Remotion input contract in a directory.

Usage: check_input.py <dir>
Required: public/aroll.mp4 (1080x1920, 30fps, audio), _work/tokens.txt (`词|成片秒` per line),
_work/subtitles.json ([{"start": 0.0, "end": 0.81, "zh": "中文", "en": ""}], sorted, non-overlapping).
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json
import re
import subprocess
import sys
from pathlib import Path


def probe(video, stream, fields):
    return subprocess.run(["ffprobe", "-v", "error", "-select_streams", stream, "-show_entries", f"stream={fields}", "-of", "csv=p=0", str(video)],
                          check=True, capture_output=True, text=True).stdout.strip()


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    root = Path(sys.argv[1])
    video, tokens, subs = root / "public/aroll.mp4", root / "_work/tokens.txt", root / "_work/subtitles.json"
    for path in (video, tokens, subs):
        if not path.is_file():
            raise SystemExit(f"缺输入文件: {path}")
    info = probe(video, "v:0", "width,height,r_frame_rate")
    if info != "1080,1920,30/1":
        raise SystemExit(f"aroll 必须是 1080×1920 30fps，当前: {info}")
    if not probe(video, "a:0", "codec_type"):
        raise SystemExit("aroll 没有音轨")

    lines = [x for x in tokens.read_text(encoding="utf-8").splitlines() if x.strip()]
    bad = [x for x in lines if not re.fullmatch(r"[^|]+\|\d+(?:\.\d+)?", x.strip())]
    if not lines or bad:
        raise SystemExit(f"tokens 格式应为每行「词|成片秒」，问题行: {bad[:3]}")

    rows = json.loads(subs.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise SystemExit("subtitles.json 必须是非空数组")
    previous = 0.0
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not {"start", "end", "zh", "en"} <= set(row):
            raise SystemExit(f"第 {i} 条字幕缺 start/end/zh/en")
        if row["end"] <= row["start"] or row["start"] < previous - 1e-3:
            raise SystemExit(f"第 {i} 条字幕时间无效或与上一条重叠")
        previous = row["end"]
    print(f"✓ 输入合格：tokens {len(lines)} 行，字幕 {len(rows)} 条")


if __name__ == "__main__":
    main()
