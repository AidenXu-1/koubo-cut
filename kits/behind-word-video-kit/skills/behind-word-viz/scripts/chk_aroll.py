#!/usr/bin/env python3
"""核对口播和字幕时间对得上（音画同步）：whisper 识别 aroll，每条字幕找文字最像的识别句，算起点偏差。
中位数偏差 >0.15s 或超过 1/5 的句子偏差 >0.4s 就是抽错了（直播录像跳读不准、片段拼接累积误差）。
用法: chk_aroll.py <工程> <id>"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import difflib, json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "remotion-cut/scripts"))
from rc_common import simplifier, transcribe  # noqa: E402

P, n = Path(sys.argv[1]), sys.argv[2]
subs = json.load(open(P / f"_work/{n}_subs.json"))
simplify = simplifier()
clean = lambda text: re.sub(r"[^\w]|_", "", simplify(text)).lower()
words = [(w["start"], clean(w["text"])) for w in transcribe(P / f"public/aroll_{n}.mp4", "small", "zh", 4)]
words = [w for w in words if w[1]]
asr = [(start, "".join(x for _, x in words[i:i + 12])[:8]) for i, (start, _) in enumerate(words)]
offs, bad = [], []
for a, b, t in subs:
    cand = [(difflib.SequenceMatcher(None, clean(t)[:8], x).ratio(), s) for s, x in asr if abs(s - a) < 4]
    if not cand: continue
    r, s = max(cand)
    if r < 0.5: continue
    offs.append(s - a)
    if abs(s - a) > 0.4: bad.append((round(a, 2), t, round(s - a, 2)))
offs.sort(); med = offs[len(offs) // 2] if offs else 0
print(f"{n}: 比对 {len(offs)}/{len(subs)} 句，中位偏差 {med:+.2f}s，偏差 >0.4s 的 {len(bad)} 句")
for x in bad[:10]: print("  ", x)
print("✅ 对上了" if abs(med) <= 0.15 and len(bad) <= len(offs) / 5 else "❌ 口播没对上字幕，检查片段表或换 --step")
