#!/usr/bin/env python3
"""已经有剪好的口播 mp4 + srt 时用：转成 public/aroll_<id>.mp4（720×1280 30fps），写 _work/<id>_subs.json / _segs.json。
用法: from_srt.py <工程> <口播.mp4> <字幕.srt> <id>"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json, re, subprocess, sys
from pathlib import Path
P, mp4, srt, n = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
ts = lambda s: sum(float(x) * k for x, k in zip(s.replace(",", ".").split(":"), (3600, 60, 1)))
subs = []
for blk in re.split(r"\n\s*\n", Path(srt).read_text(encoding="utf-8-sig").strip()):
    L = blk.strip().splitlines()
    i = next(k for k, l in enumerate(L) if "-->" in l)
    a, b = [ts(x.strip()) for x in L[i].split("-->")]
    subs.append([a, b, "".join(L[i + 1:]).strip()])
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", mp4], capture_output=True, text=True).stdout)
(P / "_work").mkdir(exist_ok=True)
# 统一成 720×1280 30fps（抠像遮罩按这个尺寸、逐帧对应；原片帧率不是 30 时直接拷会错位）
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp4, "-vf", "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,fps=30",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(P / f"public/aroll_{n}.mp4")], check=True)
dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(P / f"public/aroll_{n}.mp4")], capture_output=True, text=True).stdout)
json.dump({"duration": dur, "segs": [[0, dur, 0]], "source": mp4}, open(P / f"_work/{n}_segs.json", "w"), ensure_ascii=False)
json.dump(subs, open(P / f"_work/{n}_subs.json", "w"), ensure_ascii=False)
print(f"{n}: {len(subs)} 条字幕，{dur:.2f}s")
