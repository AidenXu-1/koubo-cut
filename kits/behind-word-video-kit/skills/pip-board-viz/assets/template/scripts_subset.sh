#!/bin/zsh
# 改了文案或字幕后重跑：按工程用字重新子集化猴尊宋体（标题、重点字）和思源黑体（字幕）
set -e
cd "${0:A:h}"
ASSETS="${PIP_BOARD_ASSETS:-$(cat .pack_assets 2>/dev/null)}"
[[ -d "$ASSETS/fonts" ]] || { echo "找不到风格包字体，设置 PIP_BOARD_ASSETS=skills/pip-board-viz/assets 的绝对路径"; exit 1; }
[[ -n "$RENDER_HELPER" || ! -x "${ASSETS:A:h:h:h}/.venv/bin/python3" ]] || PATH="${ASSETS:A:h:h:h}/.venv/bin:$PATH"   # 用 setup.sh 建的 .venv，不用手动激活
mkdir -p _work public/fonts
python3 - <<'PY'
import glob
from pathlib import Path
chars = set()
for pattern in ("src/**/*.ts*", "_work/subtitles.json", "src/**/title.json"):
    for f in glob.glob(pattern, recursive=True):
        chars |= set(Path(f).read_text(encoding="utf-8"))
chars |= {chr(c) for c in range(32, 127)} | set("“”‘’？！，。、：；（）…·—万+")
Path("_work/chars.txt").write_text("".join(sorted(chars)), encoding="utf-8")
PY
python3 -m fontTools.subset "$ASSETS/fonts/猴尊宋体.ttf" --text-file=_work/chars.txt --flavor=woff2 --output-file=public/fonts/houzun.woff2 --layout-features='*'
python3 -m fontTools.subset "$ASSETS/fonts/SourceHanSansCN-Regular.otf" --text-file=_work/chars.txt --flavor=woff2 --output-file=public/fonts/sub_cn.woff2 --layout-features='*'
echo "export const FONT_V = \"$(date +%s)\";" > src/fontVersion.ts
