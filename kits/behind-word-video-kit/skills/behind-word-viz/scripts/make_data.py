#!/usr/bin/env python3
"""生成 src/data.ts：每条 <ID>_SUBS = [起, 止, 中文, 英文] + <ID>_DUR。
英文在 _work/en/<id>.txt，一行对一条字幕（行数必须相等），写成「中文字幕 | English」：中文和当前字幕不一致就报错，防止中文改了英文没跟着改。
精剪逐行检查译文，去掉句读，保留数字、域名、缩写和词内符号。
用法: make_data.py <工程>"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json
from pathlib import Path
from gate import split_pair, subtitle_english

P = Path(sys.argv[1])
out = ["// 由 scripts/make_data.py 生成：时间线字幕（秒），第 4 项是英文"]
for f in sorted((P / "_work").glob("*_subs.json")):
    n = f.name.split("_")[0]
    subs = json.loads(f.read_text(encoding="utf-8"))
    dur = json.loads((P / f"_work/{n}_segs.json").read_text(encoding="utf-8"))["duration"]
    ef = P / f"_work/en/{n}.txt"
    if not ef.is_file():
        sys.exit(f"缺少 {ef}，请按当前中文逐行翻译")
    lines = ef.read_text(encoding="utf-8").strip().splitlines()
    if not subs or len(lines) != len(subs):
        sys.exit(f"{n}: 需要逐条双语字幕，英文 {len(lines)} 行，字幕 {len(subs)} 条")
    clean = []
    for i, (line, sub) in enumerate(zip(lines, subs), 1):
        zh, raw = split_pair(line)
        en = subtitle_english(raw)
        if zh != sub[2] or not en:
            sys.exit(f"{n}: 第 {i} 行请按当前中文「{sub[2]}」重写，格式为 中文字幕 | 英文译文")
        clean.append(en)
    out.append(f"export const {n.upper()}_SUBS: [number, number, string, string][] = {json.dumps([[round(s[0], 3), round(s[1], 3), s[2], e] for s, e in zip(subs, clean)], ensure_ascii=False)};")
    out.append(f"export const {n.upper()}_DUR = {dur};")
    print(n, len(subs), "条双语字幕")
if len(out) == 1:
    sys.exit("未找到已通过粗剪的字幕文件 *_subs.json")
(P / "src/data.ts").write_text("\n".join(out) + "\n")
