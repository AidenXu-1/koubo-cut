#!/usr/bin/env python3
"""删掉草稿里没有任何片段引用的素材（根目录和 Timelines 下的主文件都处理）。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json, subprocess, sys, tempfile
from pathlib import Path
J = Path(__file__).with_name("jy.py")
D = Path(sys.argv[1])
TMP = Path(tempfile.gettempdir()) / "jy_prune.json"
for f in [D / "draft_info.json", *D.glob("Timelines/*/draft_info.json")]:
    subprocess.run(["python3", J, "decrypt", f, "-o", TMP], check=True, capture_output=True)
    d = json.load(open(TMP))
    refs = set()
    for t in d["tracks"]:
        for s in t.get("segments", []):
            refs.add(s["material_id"]); refs.update(s.get("extra_material_refs", []))
    removed = 0
    for k, lst in d["materials"].items():
        if isinstance(lst, list) and lst and isinstance(lst[0], dict) and "id" in lst[0]:
            keep = [m for m in lst if m["id"] in refs]
            removed += len(lst) - len(keep); d["materials"][k] = keep
    json.dump(d, open(TMP, "w"), ensure_ascii=False)
    subprocess.run(["python3", J, "encrypt", TMP, "-o", f], check=True, capture_output=True)
    bak = f.with_name("draft_info.json.bak")
    bak.write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"{f.relative_to(D)}：删掉 {removed} 个未引用素材")
