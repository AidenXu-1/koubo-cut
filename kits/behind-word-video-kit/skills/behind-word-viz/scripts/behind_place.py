#!/usr/bin/env python3
"""置于人物身后的关键词：按抠像遮罩实测头顶高度定位置，写 src/behind.ts。
每个字在出现的整段时间里每 0.1s 取遮罩，在字的横向范围内找人物最高点（连续 10 行够宽才算，去零星噪点），
取整段 5% 分位（头最高的时候），让头最多盖住字高 COVER；中心 y 限制在 [MIN_Y, MAX_Y]。
跳读 VP9 头几帧可能没有透明通道（整帧全白）：往前多读 2 秒再丢掉，全白帧跳过。
用法: behind_place.py <工程>    （读 _work/behind_spec.json）"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json, os, subprocess, sys
from pathlib import Path
import numpy as np
COVER, MIN_Y, MAX_Y = 0.18, 430, 900
P = Path(sys.argv[1]); os.chdir(P)
RAW = json.load(open("_work/behind_spec.json"))
SPEC = {k: v for k, v in RAW.items() if not k.startswith("_")}
def heading_end(n):
    source = Path("src") / (n.upper() + ".tsx")
    from gate import strip_comments, title_end, clip_title
    try:
        code = strip_comments(source.read_text(encoding="utf-8"))
        clip_title(code)
        end = title_end(code)
        if "_title_end" in RAW and abs(float(RAW["_title_end"]) - end) > .001:
            raise ValueError("_title_end 需与当前标题退场时间一致")
        return end
    except (OSError, ValueError, TypeError) as e:
        raise SystemExit(f"请先核对 {source} 的片头：{e}")

def T(subs, dur, e):
    if isinstance(e, (int, float)): return float(e)
    if e == "end": return dur
    off = 0.0
    for sg in ("+", "-"):
        if sg in e[1:]:
            i = e.rindex(sg); off = float(e[i:]); e = e[:i]; break
    for s in subs:
        if s[2].startswith(e): return s[0] + off
    raise SystemExit("找不到字幕开头：" + e)

def width(zh, fs):
    return sum(0.55 if c.isascii() else 1.0 for c in zh) * fs * 1.02

def ready(n):
    f = f"public/person_{n}.webm"
    if not os.path.exists(f) or os.path.exists(f"_work/matte/.busy_{n}"): return False
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], capture_output=True, text=True).stdout.strip()
    return o not in ("", "N/A") and abs(float(o) - json.load(open(f"_work/{n}_segs.json"))["duration"]) < 0.2

out = {}
for n, items in SPEC.items():
    TITLE_END = heading_end(n)
    if not ready(n):
        print("跳过（抠像还没好）", n); out[n] = []; continue
    subs = json.load(open(f"_work/{n}_subs.json")); dur = json.load(open(f"_work/{n}_segs.json"))["duration"]
    res = []
    for it in items:
        a, b = T(subs, dur, it["frm"]), min(dur - 0.05, T(subs, dur, it["to"]))
        if a < TITLE_END + 0.1:
            print(f"  ⚠ {it['zh']} 原定 {a:.2f}s 出现，开头标题 {TITLE_END}s 才收起 → 推到 {TITLE_END + 0.1:.1f}s")
            a = TITLE_END + 0.1
        if b - a < 0.6:
            print(f"  ✗ {it['zh']} 推迟后只剩 {b - a:.2f}s，跳过"); continue
        size = it.get("size", 230); fs = min(size, 960 / max(1, len(it["zh"])))
        w = width(it["zh"], fs); x0, x1 = int(max(0, 540 - w / 2) / 1.5), int(min(1080, 540 + w / 2) / 1.5)
        pre = min(2.0, a)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a - pre:.3f}", "-c:v", "libvpx-vp9", "-i", f"public/person_{n}.webm", "-ss", f"{pre:.3f}",
                              "-t", f"{b - a:.3f}", "-vf", "fps=10,alphaextract", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
        fr = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 1280, 720)[:, :, x0:x1]
        tops = []
        for m in fr:
            if (m > 128).mean() > 0.97: continue
            solid = np.convolve(((m > 128).sum(1) > 25).astype(int), np.ones(10, dtype=int), "valid")
            rows = np.where(solid == 10)[0]
            tops.append(rows[0] * 1.5 if len(rows) else 1920)
        top = float(np.percentile(tops, 5)) if tops else 760.0
        y = max(it.get("min_y", MIN_Y), min(MAX_Y, top + COVER * fs - fs / 2))   # min_y：人站得高的段落可放更高（镜头上摇时头顶到 y≈420）
        r = dict(id=it["id"], from_=round(a, 3), to=round(b, 3), zh=it["zh"], size=size, y=round(y), headTop=round(top), cover=round(max(0.0, (y + fs / 2 - top) / fs), 2))
        if "en" in it: r["en"] = it["en"]
        if "dimAt" in it: r["dimAt"] = round(T(subs, dur, it["dimAt"]), 3)
        res.append(r)
        print(f"{n} {it['zh']:8} {a:6.2f}-{b:6.2f} 字高 {fs:.0f} 头顶 {top:.0f} → y {y:.0f}，最多被挡 {r['cover']:.0%}" + ("  ⚠ 停留不到 1.2 秒" if b - a < 1.2 else ""))
    out[n] = res
ts = "// 由 scripts/behind_place.py 生成：置于人物身后的关键词（位置按抠像实测头顶高度）\n"
ts += "export type BehindSpec = { id: string; from_: number; to: number; zh: string; size: number; y: number; en?: string; dimAt?: number; headTop?: number; cover?: number };\n"
for n, res in out.items():
    ts += f"export const BEHIND_{n.upper()}: BehindSpec[] = {json.dumps(res, ensure_ascii=False)};\n"
Path("src/behind.ts").write_text(ts)
