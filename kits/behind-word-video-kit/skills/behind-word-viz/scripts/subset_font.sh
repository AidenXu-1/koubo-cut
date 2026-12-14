#!/bin/zsh
# 按 src 里用到的字裁猴尊宋体（标题/大字/标签）和思源黑体常规（字幕），文件名带内容哈希，写 src/fontVersion.ts。
# 每次改文案、加关键词、改字幕后都要重跑，否则新字静默回退成黑体。
# 用法: subset_font.sh <工程>
export BEHIND_FONTS="${0:A:h:h}/assets/fonts"
[[ -n "$RENDER_HELPER" || ! -x "${0:A:h:h:h:h}/.venv/bin/python3" ]] || PATH="${0:A:h:h:h:h}/.venv/bin:$PATH"   # 用 setup.sh 建的 .venv，不用手动激活
P="${1:?工程}"; cd "$P" || exit 1
python3 - <<'PY'
import glob, hashlib, os, re, subprocess
from pathlib import Path
txt = "".join(Path(f).read_text() for f in glob.glob("src/**/*.ts*", recursive=True))
txt += "".join(chr(int(v, 16)) for v in re.findall(r"\\u([0-9A-Fa-f]{4})", txt) if not 0xD800 <= int(v,16) <= 0xDFFF)
chars = set(re.findall(r'[^\x00-\x1f]', txt)) | set(chr(c) for c in range(32, 127)) | set("×→—·")
Path("_work").mkdir(exist_ok=True); Path("_work/chars.txt").write_text("".join(sorted(chars)))
F = Path(os.environ["BEHIND_FONTS"])
fonts = {"houzun": F / "猴尊宋体.ttf", "sub": F / "SourceHanSansCN-Regular.otf"}
names = {}
for k, src in fonts.items():
    if not src.exists(): raise SystemExit(f"缺字体 {src}")
    tmp = Path(f"public/fonts/_{k}.woff2")
    subprocess.run(["python3", "-m", "fontTools.subset", str(src), "--text-file=_work/chars.txt", "--flavor=woff2", f"--output-file={tmp}"], check=True)
    h = hashlib.sha1(tmp.read_bytes()).hexdigest()[:8]
    name = f"{'houzun' if k == 'houzun' else 'sub_cn'}-{h}.woff2"
    for old in glob.glob(f"public/fonts/{'houzun' if k == 'houzun' else 'sub_cn'}-*.woff2"):
        if Path(old).name != name: os.remove(old)
    tmp.rename(Path("public/fonts") / name); names[k] = name
Path("src/fontVersion.ts").write_text(f'export const FONT_V = {{ houzun: "{names["houzun"]}", sub: "{names["sub"]}" }};\n')
print("字体裁剪", len(chars), "字 →", names)
PY
