#!/usr/bin/env python3
"""从剪映时间线抽封面候选帧：时间线时刻 → 原片时刻，按清晰度挑候选，输出原画质 PNG + 拼图。
用法: jy_frames.py <draft_info.json> <输出目录> [--n 12] [--keywords 词1,词2] [--src-dir 原片目录]
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse, json, os, re, subprocess, sys, io
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))

def run(cmd): return subprocess.run(cmd, capture_output=True, text=True).stdout

def segments(draft):
    out = run([sys.executable, os.path.join(HERE, "jy.py"), "summary", draft])
    segs = []
    pat = re.compile(r"(\d+):(\d+):([\d.]+) → (\d+):(\d+):([\d.]+)\s+\[videos\] (.+?) 源 (\d+):(\d+):([\d.]+)\+([\d.]+)s ×([\d.]+)")
    for m in pat.finditer(out):
        g = m.groups()
        t0 = int(g[0])*3600+int(g[1])*60+float(g[2]); t1 = int(g[3])*3600+int(g[4])*60+float(g[5])
        s0 = int(g[7])*3600+int(g[8])*60+float(g[9])
        segs.append(dict(t0=t0, t1=t1, name=g[6].strip(), s0=s0, sp=float(g[11])))
        if "轨道 1" in out[:m.start()].split("轨道 0")[-1]: break
    return segs

def subs(draft):
    srt = "/tmp/_jyf.srt"
    run([sys.executable, os.path.join(HERE, "jy.py"), "srt", draft, "-o", srt])
    items = []
    for blk in open(srt, encoding="utf-8").read().strip().split("\n\n"):
        L = blk.split("\n")
        if len(L) < 3: continue
        a, b = L[1].split(" --> ")
        f = lambda s: int(s[:2])*3600+int(s[3:5])*60+float(s[6:].replace(",", "."))
        items.append((f(a), f(b), "".join(L[2:])))
    return items

def to_src(segs, t):
    for s in segs:
        if s["t0"] <= t < s["t1"]:
            return s["name"], s["s0"] + (t - s["t0"]) * s["sp"]
    return None, None

def grab(path, ts, w=None):
    vf = ["-vf", f"scale={w}:-2"] if w else []
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ts:.3f}", "-i", path, "-frames:v", "1", *vf, "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    return Image.open(io.BytesIO(raw)).convert("RGB")

def sharp(img):
    a = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = a.shape; a = a[int(h*.1):int(h*.6), int(w*.15):int(w*.85)]  # 脸部区域
    lap = a[1:-1,1:-1]*4 - a[:-2,1:-1] - a[2:,1:-1] - a[1:-1,:-2] - a[1:-1,2:]
    return float(lap.var())

def font(sz):
    for p in ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc"]:
        if os.path.exists(p): return ImageFont.truetype(p, sz)
    return ImageFont.load_default()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft"); ap.add_argument("out")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--keywords", default="")
    ap.add_argument("--src-dir", default=".")
    ap.add_argument("--min-gap", type=float, default=4.0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    segs, items = segments(a.draft), subs(a.draft)
    kws = [k for k in a.keywords.split(",") if k]
    cands = []
    for (b, e, txt) in items:
        best = None
        for frac in (.25, .5, .75):
            t = b + (e - b) * frac
            name, st = to_src(segs, t)
            if name is None: continue
            sc = sharp(grab(os.path.join(a.src_dir, name), st, 270))
            if not best or sc > best[0]: best = (sc, t, name, st)
        if best:
            bonus = 2.0 if any(k in txt for k in kws) else 1.0
            cands.append(dict(score=best[0]*bonus, t=best[1], name=best[2], st=best[3], txt=txt, kw=bonus > 1))
    cands.sort(key=lambda c: -c["score"])
    pick = []
    for c in cands:
        if all(abs(c["t"] - p["t"]) >= a.min_gap for p in pick): pick.append(c)
        if len(pick) >= a.n: break
    pick.sort(key=lambda c: c["t"])
    thumbs = []
    for i, c in enumerate(pick, 1):
        img = grab(os.path.join(a.src_dir, c["name"]), c["st"])
        m, s = divmod(c["t"], 60)
        safe = re.sub(r'[\\/:*?"<>|\s]', "", c["txt"])[:20]
        fn = f"{i:02d}_{int(m)}m{s:04.1f}s_{safe}.png"
        img.save(os.path.join(a.out, fn)); c["file"] = fn
        thumbs.append(img.resize((270, 480)))
    cols = 6; rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols*270, rows*(480+46)), "white"); d = ImageDraw.Draw(sheet); f = font(16)
    for i, (th, c) in enumerate(zip(thumbs, pick)):
        x, y = (i % cols)*270, (i // cols)*(480+46)
        sheet.paste(th, (x, y))
        d.text((x+6, y+484), f"#{i+1} {c['t']:.1f}s{' ★' if c['kw'] else ''}", fill="black", font=f)
        d.text((x+6, y+504), c["txt"][:15], fill="black", font=f)
    sheet.save(os.path.join(a.out, "_contact.jpg"), quality=85)
    json.dump(pick, open(os.path.join(a.out, "_picks.json"), "w"), ensure_ascii=False, indent=1)
    print(f"{len(items)} 句字幕 → {len(pick)} 候选 → {a.out}")

if __name__ == "__main__": main()
