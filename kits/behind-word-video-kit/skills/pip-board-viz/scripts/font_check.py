#!/usr/bin/env python3
"""检查工程字体子集：python3 font_check.py <工程目录> [--check]。

默认缺字时自动重跑 scripts_subset.sh；--check 只检查不改文件，有缺字退出码为 1（闸门用）。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import glob
import json
import subprocess
import sys
from pathlib import Path

from gate import font_cmaps, pip_title, strip_comments, visible
from subtitle_text import subtitle_english

ARGS = [a for a in sys.argv[1:] if a != "--check"]
CHECK_ONLY = "--check" in sys.argv[1:]
P = Path(ARGS[0] if ARGS else ".").resolve()


def used():
    chars = set()
    for f in glob.glob(str(P / "src/**/*.ts*"), recursive=True):
        chars |= set(strip_comments(Path(f).read_text(encoding="utf-8")))
    return {c for c in chars if ord(c) > 0x2e80}


def report():
    try:
        first, second, hand = pip_title(json.loads((P / "src/title.json").read_text(encoding="utf-8")))
        subs = json.loads((P / "_work/subtitles.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"检查标题和字幕：{exc}")
    chars = used()
    need = {"houzun.woff2": chars | visible(first + second),
            "sub_cn.woff2": chars | visible("".join(s["zh"] + subtitle_english(s.get("en")) for s in subs)),
            "Cherolina.otf": visible(hand)}
    files = {font: str(P / "public/fonts" / font) for font in need}
    maps, error = font_cmaps(list(files.values()))
    if error:
        raise SystemExit(f"检查字体文件：{error}")
    return {font: sorted(c for c in text if ord(c) not in maps[files[font]]) for font, text in need.items()}


result = report()
if any(result.values()) and not CHECK_ONLY:
    print("缺字，重跑 scripts_subset.sh")
    subprocess.run(["zsh", str(P / "scripts_subset.sh")], check=True)
    result = report()
if any(result.values()):
    for font, chars in result.items():
        if chars:
            tip = "，请替换相应符号或改写英文短语" if font == "Cherolina.otf" else ""
            print(f"⚠️ {font} 仍缺 {len(chars)} 字：{''.join(chars)}{tip}")
    sys.exit(1)
else:
    print("✓ 字体子集齐全")
