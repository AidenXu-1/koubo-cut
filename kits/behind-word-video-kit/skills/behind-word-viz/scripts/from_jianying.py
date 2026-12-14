#!/usr/bin/env python3
"""从剪映草稿的某条时间线导出主轨片段表和字幕（带时间）。
用法: from_jianying.py <工程> <剪映草稿目录> <时间线名|-> <片段id，如 c1>
写 _work/<id>_segs.json（{duration, segs:[[源起点,时长,时间线起点],...], source}）和 _work/<id>_subs.json（[[起,止,文字],...]）。
时间线名写 - 表示草稿本身（不是合集）。主轨有变速、复合片段时会报错，需要先在剪映里展开。
多原片（多段 MOV 拼一条）：segs 每项多两列 [源起点,时长,时间线起点,原片序号,音量]，sources 列出原片；
音频轨（哔声等）写进 extra_audio：[[路径,源起点,时长,时间线起点,音量],...]。rebuild_aroll.py 会按音量混音（音量 0 = 静音段）。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "jianying-draft/scripts"))
import jy, jy_audio  # noqa: E402

P, D, TL, n = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
if TL == "-":
    f = D / "draft_info.json"
else:
    pj = json.loads((D / "Timelines/project.json").read_text())
    tid = next(t["id"] for t in pj["timelines"] if t["name"] == TL)
    f = D / "Timelines" / tid / "draft_info.json"
d = json.loads(jy.decrypt_text(f.read_text(encoding="utf-8")))
main = [t for t in d["tracks"] if t["type"] == "video"][0]
vids = {m["id"]: m for m in d["materials"]["videos"]}
segs, sources = [], []
for s in main["segments"]:
    if (s.get("speed") or 1) != 1:
        sys.exit("主轨有变速片段，先在剪映里处理")
    m = vids[s["material_id"]]
    path = jy_audio.real_path(m["path"], D)
    if path not in sources:
        sources.append(path)
    segs.append([s["source_timerange"].get("start", 0) / 1e6, s["source_timerange"]["duration"] / 1e6, s["target_timerange"].get("start", 0) / 1e6,
                 sources.index(path), s.get("volume", 1.0)])
auds = {m["id"]: m for m in d["materials"].get("audios", [])}
extra = []
for t in d["tracks"]:
    if t["type"] == "audio":
        for s in t.get("segments", []):
            m = auds.get(s["material_id"])
            if m and m.get("path"):
                extra.append([jy_audio.real_path(m["path"], D), s["source_timerange"].get("start", 0) / 1e6, s["source_timerange"]["duration"] / 1e6,
                              s["target_timerange"].get("start", 0) / 1e6, s.get("volume", 1.0)])
tx = {m["id"]: m for m in d["materials"]["texts"]}
subs = []
for t in d["tracks"]:
    if t["type"] == "text" and t.get("flag") == 1:
        for s in t.get("segments", []):
            a = s["target_timerange"].get("start", 0) / 1e6
            subs.append([a, a + s["target_timerange"]["duration"] / 1e6, json.loads(tx[s["material_id"]]["content"])["text"]])
subs.sort()
(P / "_work").mkdir(exist_ok=True)
json.dump({"duration": d["duration"] / 1e6, "segs": segs, "source": sources[0], "sources": sources, "extra_audio": extra}, open(P / f"_work/{n}_segs.json", "w"), ensure_ascii=False)
json.dump(subs, open(P / f"_work/{n}_subs.json", "w"), ensure_ascii=False)
print(f"{n}: {len(segs)} 段，{len(subs)} 条字幕，时长 {d['duration'] / 1e6:.2f}s")
