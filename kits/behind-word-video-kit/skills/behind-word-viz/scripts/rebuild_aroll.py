#!/usr/bin/env python3
"""按时间线片段表从原片抽口播 public/aroll_<id>.mp4（预览/抠像用，720×1280 30fps）。
两步：① 从 STEP 秒整数倍起连续解码成本地 30fps 恒定帧率代理（直播录像跳读会落错 0.5–3 秒，所以只在整数倍起跳）；
② 从代理按帧号/样本数切段拼接，每段长度 = 时间线帧数/30，不累积误差。代理用完即删（几百 MB）。
多原片（segs 第 4 列 = sources 序号）每个原片各出一个代理；第 5 列音量照乘（0 = 静音段，哔声那种）；
extra_audio（剪映音频轨，如 beep）按时间线位置混进去，不做归一化。iPhone MOV 有两条音轨（AAC + 空间音频），只取第一条。
用法: rebuild_aroll.py <工程> <id> [--step 480] [--src 原片路径（只对单原片有效）]"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse, json, os, subprocess
from pathlib import Path
ap = argparse.ArgumentParser(); ap.add_argument("P"); ap.add_argument("n"); ap.add_argument("--step", type=float, default=480); ap.add_argument("--src")
a = ap.parse_args(); P = Path(a.P); n = a.n
J = json.load(open(P / f"_work/{n}_segs.json")); segs = J["segs"]
SRCS = J.get("sources") or [a.src or J["source"]]
if a.src and len(SRCS) == 1:
    SRCS = [a.src]
segs = [s + [0, 1.0][len(s) - 3:] if len(s) < 5 else s for s in segs]   # 旧格式 [源起点,时长,时间线起点] 补 原片0、音量1

proxies, bases = [], []
for k, SRC in enumerate(SRCS):
    mine = [s for s in segs if s[3] == k]
    lo = min(s[0] for s in mine); hi = max(s[0] + s[1] for s in mine)
    base = int(lo // a.step) * a.step
    proxy = P / f"_work/proxy_{n}_{k}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(base), "-i", SRC, "-t", f"{hi - base + 1:.3f}", "-map", "0:v:0", "-map", "0:a:0",
                    "-vf", "fps=30,scale=720:1280", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18", "-g", "30",
                    "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(proxy)], check=True)
    proxies.append(proxy); bases.append(base)
    print(f"  代理 {k}: {Path(SRC).name} {base:.0f}s 起")

fc, parts = [], []
for i, (s0, d, t, k, vol) in enumerate(segs):
    base = bases[k]
    f0 = round((s0 - base) * 30); nf = round(d * 30); a0 = round((s0 - base) * 48000)
    fc.append(f"[{k}:v]trim=start_frame={f0}:end_frame={f0 + nf},setpts=PTS-STARTPTS[v{i}]")
    fc.append(f"[{k}:a]atrim=start_sample={a0}:end_sample={a0 + nf * 1600},asetpts=PTS-STARTPTS,volume={vol:.6f}[a{i}]")
    parts.append(f"[v{i}][a{i}]")
fc.append("".join(parts) + f"concat=n={len(segs)}:v=1:a=1[v][amain]")
inputs = []
for p in proxies:
    inputs += ["-i", str(p)]
extra = J.get("extra_audio") or []
mix = ["[amain]"]
for j, (path, s0, d, t, vol) in enumerate(extra):
    idx = len(proxies) + j
    inputs += ["-i", path]
    ms = round(t * 1000)
    fc.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=start={s0}:end={s0 + d},asetpts=PTS-STARTPTS,"
              f"volume={vol:.6f},adelay={ms}|{ms}[x{j}]")
    mix.append(f"[x{j}]")
if extra:
    fc.append("".join(mix) + f"amix=inputs={len(mix)}:normalize=0:duration=first[a]")
else:
    fc[-1] = fc[-1].replace("[amain]", "[a]")
(P / f"_work/{n}_fc.txt").write_text(";\n".join(fc))
subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex_script", str(P / f"_work/{n}_fc.txt"), "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-c:a", "aac", "-b:a", "160k", str(P / f"public/aroll_{n}.mp4")], check=True)
for p in proxies:
    os.remove(p)
print(f"{n}: public/aroll_{n}.mp4，应 {J['duration']:.2f}s；下一步 chk_aroll.py 核对")
