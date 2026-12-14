#!/usr/bin/env python3
"""Generate placeholder A-roll, matte and BGM so a case can be previewed without source footage."""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("用法: python3 cases/prepare_case.py <案例目录名>")
    case = (ROOT / sys.argv[1]).resolve()
    if case.parent != ROOT or not (case / "src/data.ts").exists():
        raise SystemExit(f"找不到案例: {sys.argv[1]}")

    data = (case / "src/data.ts").read_text(encoding="utf-8")
    match = re.search(r"export const C(\d+)_DUR = ([\d.]+)", data)
    if not match:
        raise SystemExit("data.ts 里没有时长")
    cid, duration = f"c{match.group(1)}", float(match.group(2)) + 1
    public = case / "public"
    public.mkdir(exist_ok=True)

    ffmpeg("-f", "lavfi", "-i", "color=c=0x3a3f4a:s=720x1280:r=30",
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{duration:.3f}",
           "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
           str(public / f"aroll_{cid}.mp4"))

    transparent = ["-f", "lavfi", "-i", "color=c=black@0.0:s=720x1280:r=30,format=yuva420p"]
    vp9 = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "63", "-cpu-used", "8", "-auto-alt-ref", "0"]
    ffmpeg(*transparent, "-t", f"{duration:.3f}", *vp9, str(public / f"person_{cid}.webm"))

    code = "".join(p.read_text(encoding="utf-8") for p in (case / "src").glob("C*.tsx"))
    if 'matte="windows"' in code:
        behind = (case / "src/behind.ts").read_text(encoding="utf-8")
        specs = re.search(r"export const BEHIND_C\d+: BehindSpec\[\] = (\[.*\]);?", behind)
        count = len(json.loads(specs.group(1))) if specs else 0
        for i in range(count):
            ffmpeg(*transparent, "-t", "30", *vp9, str(public / f"person_{cid}_w{i}.webm"))

    for name in sorted(set(re.findall(r'bgm/([\w.-]+\.mp3)', code))):
        (public / "bgm").mkdir(exist_ok=True)
        ffmpeg("-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{duration:.3f}",
               "-c:a", "libmp3lame", "-q:a", "9", str(public / "bgm" / name))

    print(f"✅ 占位文件已生成：{case.name}（{duration:.1f}s）")


if __name__ == "__main__":
    main()
