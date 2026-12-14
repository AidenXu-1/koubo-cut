#!/usr/bin/env python3
"""找可商用真图：Openverse（只要 CC0）+ 维基共享（公版/CC0），每个关键词下 N 张候选，出带文件名的联系表，记录出处。
用法: find_images.py <输出目录> "名字=英文关键词" ["名字=关键词" ...] [--n 5] [--src openverse|commons|both]
看联系表挑图 → 缩到 ≤1400 放进工程 public/img/，出处从 <输出目录>/meta.json 抄进 _work/credits.txt。
Openverse 常回 504，已自动重试；维基共享必须带 User-Agent；缩略图宽度只能用接口给的 thumburl（自己拼会 400）。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse, json, subprocess, time, urllib.parse
from pathlib import Path
UA = "clipviz/1.0 (personal video editing)"
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("q", nargs="+"); ap.add_argument("--n", type=int, default=5)
ap.add_argument("--src", default="both", choices=["openverse", "commons", "both"])
a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
meta = json.loads((out / "meta.json").read_text()) if (out / "meta.json").exists() else {}

def get(url):
    for _ in range(6):
        t = subprocess.run(["curl", "-s", "-m", "30", "-A", UA, url], capture_output=True, text=True).stdout
        try: return json.loads(t)
        except Exception: time.sleep(2)
    return {}

for item in a.q:
    name, q = item.split("=", 1)
    hits = []
    if a.src in ("openverse", "both"):
        d = get("https://api.openverse.org/v1/images/?license=cc0&page_size=%d&q=%s" % (a.n, urllib.parse.quote(q)))
        hits += [(r["url"], r.get("foreign_landing_url"), "cc0", r.get("title")) for r in d.get("results", [])[:a.n]]
    if a.src in ("commons", "both"):
        d = get("https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrnamespace=6&gsrlimit=%d&prop=imageinfo&iiprop=url|extmetadata&iiurlwidth=1280&format=json&gsrsearch=%s" % (a.n, urllib.parse.quote(q)))
        for p in (d.get("query", {}).get("pages", {}) or {}).values():
            ii = p["imageinfo"][0]; lic = ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
            if any(k in lic.lower() for k in ("public domain", "cc0", "pd")):
                hits.append((ii.get("thumburl") or ii["url"], ii.get("descriptionurl"), lic, p["title"]))
    for i, (url, src, lic, title) in enumerate(hits):
        f = out / f"{name}_{i}.jpg"
        subprocess.run(["curl", "-s", "-L", "-m", "60", "-A", UA, "-o", str(f), url]); time.sleep(0.5)
        meta[f.name] = {"url": url, "src": src, "license": lic, "title": title}
    print(name, len(hits))
(out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
from PIL import Image, ImageDraw
ims = []
for f in sorted(out.glob("*.jpg")):
    try: im = Image.open(f).convert("RGB"); im.thumbnail((260, 190)); ims.append((f.name, im))
    except Exception: pass
o = Image.new("RGB", (8 * 260, max(1, (len(ims) + 7) // 8) * 210), "white"); dr = ImageDraw.Draw(o)
for i, (n, im) in enumerate(ims): o.paste(im, ((i % 8) * 260, (i // 8) * 210 + 18)); dr.text(((i % 8) * 260 + 4, (i // 8) * 210 + 2), n, fill="black")
o.save(out / "_sheet.jpg"); print("联系表", out / "_sheet.jpg")
