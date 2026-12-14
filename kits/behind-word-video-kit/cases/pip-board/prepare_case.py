#!/usr/bin/env python3
"""Create placeholder A-roll and copy this pack's assets so a pip-board case can be previewed.

Usage: python3 cases/pip-board/prepare_case.py <case directory name>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[1] / "skills/pip-board-viz/assets"


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    case = (HERE / sys.argv[1]).resolve()
    if case.parent != HERE or not (case / "src/config.ts").exists():
        raise SystemExit(f"找不到案例: {sys.argv[1]}")
    match = re.search(r"DURATION_FRAMES = (\d+)", (case / "src/config.ts").read_text(encoding="utf-8"))
    if not match:
        raise SystemExit("config.ts 里没有 DURATION_FRAMES")
    frames = int(match.group(1))

    public = case / "public"
    (public / "sfx").mkdir(parents=True, exist_ok=True)
    (public / "fonts").mkdir(parents=True, exist_ok=True)
    for wav in (PACK / "sfx").glob("*.wav"):
        shutil.copy2(wav, public / "sfx" / wav.name)
    shutil.copy2(PACK / "fonts/Cherolina.otf", public / "fonts/Cherolina.otf")

    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x3a3f4a:s=1080x1920:r=30",
        "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-frames:v", str(frames),
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
        str(public / "aroll.mp4"),
    ], check=True)
    print(f"✅ 占位文件已生成：{case.name}（{frames / 30:.1f}s）")


if __name__ == "__main__":
    main()
