#!/usr/bin/env python3
"""
查「切在波峰中间」的刀口（2026-11-16 用户：「最好不要在中间开始截断，尽量保持波峰完整」）。

对主轨每个刀口，看出点前 30ms、入点后 30ms 的音量（100Hz 高通），和该处前后 1s 人声的 90 分位比：
刀口音量离峰值不到 THRESH dB → 判为切在字中间。顺便给出 ±120ms 内最近的波谷位置当建议刀点。

用法：
  python3 jy_peaks.py <草稿或 draft_info.json> [--timeline 名] [--thresh 14]
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import jy_audio
from jy import resolve, load, text_of  # noqa
SR = 16000
WIN = int(0.03 * SR)

def load_draft(p, timeline=None):
    f = resolve(str(p))
    if timeline:
        root = f.parent
        pj = json.loads((root / "Timelines/project.json").read_text(encoding="utf-8"))
        matches = [t["id"] for t in pj["timelines"] if not t.get("is_marked_delete") and timeline in (t["name"],t["id"])]
        if len(matches) != 1:
            sys.exit("时间线名称不唯一或未找到，请使用完整名称或 ID")
        f = root / "Timelines" / matches[0]
    return load(str(f))[1]

_cache = {}
def audio(path):
    if path not in _cache:
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-vn", "-map", "0:a:0", "-af", "highpass=f=100", "-ar", str(SR), "-ac", "1",
                            "-f", "s16le", "-"], capture_output=True)
        if r.returncode or not r.stdout:
            sys.exit(f"不能读取音频，未完成刀口检查：{path}")
        _cache[path] = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)
    return _cache[path]

def db(x):
    return 20 * np.log10(np.sqrt(np.mean(x * x)) + 1e-6)

def env(x, t0, t1):
    a, b = int(t0 * SR), int(t1 * SR)
    seg = x[max(a, 0):max(b, 0)]
    n = len(seg) // WIN
    return np.array([db(seg[i * WIN:(i + 1) * WIN]) for i in range(n)]) if n else np.array([-120.0])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft"); ap.add_argument("--timeline"); ap.add_argument("--thresh", type=float, default=14)
    a = ap.parse_args()
    p = a.draft if Path(a.draft).exists() else str(resolve(a.draft))
    d = load_draft(p, a.timeline)
    vids = {m["id"]: m["path"] for m in d["materials"]["videos"]}
    texts = {t["id"]: text_of(t) for t in d["materials"]["texts"]}
    subs = sorted([(s["target_timerange"].get("start", 0) / 1e6, texts.get(s["material_id"], "")) for t in d["tracks"] if t["type"] == "text" for s in t["segments"]])
    segs = [s for s in [t for t in d["tracks"] if t["type"] == "video"][0]["segments"]]
    bad = 0
    for k, s in enumerate(segs):
        x = audio(jy_audio.real_path(vids[s["material_id"]], resolve(a.draft).parent))
        sp = s.get("speed") or 1.0
        st = s["source_timerange"].get("start", 0) / 1e6
        en = st + s["source_timerange"]["duration"] / 1e6
        tt = s["target_timerange"].get("start", 0) / 1e6
        for kind, t, edge in (("入", st, env(x, st, st + 0.03)), ("出", en, env(x, en - 0.03, en))):
            if (kind == "入" and k == 0) or (kind == "出" and k == len(segs) - 1):
                continue
            peak = np.percentile(env(x, t - 1, t + 1), 90)
            lvl = float(edge.max())
            if lvl > peak - a.thresh and lvl > -45:
                e = env(x, t - 0.12, t + 0.12)
                j = int(np.argmin(e)); sug = t - 0.12 + (j + 0.5) * 0.03
                tl = tt if kind == "入" else tt + (en - st) / sp
                near = next((x_ for t_, x_ in reversed(subs) if t_ <= tl + 0.01), "")
                print(f"  ⚠ {tl:7.2f}s {kind}点 源{t:8.3f}  刀口 {lvl:5.1f} dB / 峰 {peak:5.1f} dB  建议挪到 {sug:8.3f}（{sug - t:+.2f}s）「{near}」")
                bad += 1
    print(f"共 {len(segs)} 段，疑似切在波峰中间 {bad} 处")

if __name__ == "__main__":
    main()
