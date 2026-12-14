#!/usr/bin/env python3
"""
A-roll 人脸轨迹(给圆窗取景用):录制时人会晃,固定的 FACE_X/FACE_Y 会让圆窗里的脸跑偏。
用法: python3 face_track.py <public/aroll.mp4> <src/faceTrack.json> [--fps 10] [--smooth 0.6]

1. ffmpeg 按 --fps 抽 540×960 小图(放工程 _work/ 下,用完删)
2. macOS Vision(scripts/face/faces,swift 编译的)逐帧找所有人脸
3. 锁定主讲人:开头取最大的脸,之后每帧取「离上一帧最近、大小相近」的那张;
   画面里站着的其他人不会被选上。多张脸时跳得太远(>12% 画面)当没检测到;只有一张脸且大小相近就直接收(跳切会整体跳位)。
4. 缺帧线性插值 → 中值滤波去跳点 → 居中滑动平均(--smooth 秒,无延迟)
输出 {"fps":10,"x":[…],"y":[…],"h":[…]},单位是 1080×1920 像素(h = 人脸框高)。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse, json, os, shutil, statistics, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("out")
ap.add_argument("--fps", type=float, default=10); ap.add_argument("--smooth", type=float, default=0.6)
a = ap.parse_args()
W, H = 1080, 1920
work = Path(a.out).resolve().parent.parent / "_work" / "_face_frames"
shutil.rmtree(work, ignore_errors=True); work.mkdir(parents=True)
subprocess.run(["ffmpeg", "-v", "error", "-i", a.video, "-vf", f"fps={a.fps},scale=540:960", "-q:v", "4", str(work / "%06d.jpg")], check=True)
bin_ = HERE / "face" / "faces"
if not bin_.exists():
    subprocess.run(["swiftc", "-O", str(HERE / "face" / "faces.swift"), "-o", str(bin_)], check=True)
rows = [json.loads(l) for l in subprocess.run([str(bin_), str(work)], capture_output=True, text=True, check=True).stdout.splitlines()]
shutil.rmtree(work, ignore_errors=True)

xs, ys, hs = [], [], []
# 起点:全片每帧最大脸的位置中位数(第一帧可能把背景里的东西认成脸,一锁错后面全被当跳点丢掉)
big = [max(r["faces"], key=lambda b: b[3]) for r in rows if r["faces"]]
prev = [statistics.median(b[i] for b in big) for i in range(4)] if big else None
miss = 0
for r in rows:
    fs = r["faces"]
    pick = None
    if fs:
        if True:
            cands = [(abs(b[0] - prev[0]) + abs(b[1] - prev[1]) + 0.5 * abs(b[3] - prev[3]), b) for b in fs]
            d, b = min(cands)
            # 只有一张脸、大小也对得上 = 就是主讲人(精剪跳切时人会整体跳位,不能当误检丢)
            pick = b if d < 0.12 or (len(fs) == 1 and abs(b[3] - prev[3]) < 0.4 * prev[3]) else None
    if pick:
        prev = pick
        xs.append(pick[0] * W); ys.append(pick[1] * H); hs.append(pick[3] * H)
    else:
        miss += 1
        xs.append(None); ys.append(None); hs.append(None)

def fill(v):
    idx = [i for i, x in enumerate(v) if x is not None]
    if not idx:
        sys.exit("一帧人脸都没找到")
    out = v[:]
    for i in range(len(v)):
        if out[i] is None:
            lo = max([j for j in idx if j < i], default=None); hi = min([j for j in idx if j > i], default=None)
            if lo is None: out[i] = v[hi]
            elif hi is None: out[i] = v[lo]
            else: out[i] = v[lo] + (v[hi] - v[lo]) * (i - lo) / (hi - lo)
    return out

def med(v, k=2):
    return [statistics.median(v[max(0, i - k): i + k + 1]) for i in range(len(v))]

def avg(v, k):
    return [sum(v[max(0, i - k): i + k + 1]) / len(v[max(0, i - k): i + k + 1]) for i in range(len(v))]

k = max(1, round(a.smooth * a.fps / 2))
res = {"fps": a.fps, **{n: [round(x, 1) for x in avg(med(fill(v)), k)] for n, v in (("x", xs), ("y", ys), ("h", hs))}}
json.dump(res, open(a.out, "w"))
sx = statistics.pstdev(res["x"]); sy = statistics.pstdev(res["y"])
print(f"✓ {a.out}:{len(rows)} 帧,缺 {miss} 帧({miss / max(1, len(rows)):.0%});人脸中心 x {min(res['x']):.0f}–{max(res['x']):.0f}(σ{sx:.0f}),"
      f"y {min(res['y']):.0f}–{max(res['y']):.0f}(σ{sy:.0f}),脸高 {min(res['h']):.0f}–{max(res['h']):.0f}px")
