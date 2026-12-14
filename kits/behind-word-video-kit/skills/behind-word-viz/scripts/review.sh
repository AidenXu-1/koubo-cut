#!/bin/zsh
# 审查联系表：每秒抽一帧（完整竖屏，含中英文字幕与底部黑透），9×4 一张，存 out/seq/sheet_<id>_N.jpg。逐张看：
#   字大小 / 元素碰撞 / 黑透压字 / 出画 / 关键词被挡 / 停留太短 / 上方字太多 / 黄色和划线有没有混进来
# 用法: review.sh <工程> "C1-片名:c1" ["C2-片名:c2" ...]
[[ -n "$RENDER_HELPER" || ! -x "${0:A:h:h:h:h}/.venv/bin/python3" ]] || PATH="${0:A:h:h:h:h}/.venv/bin:$PATH"   # 用 setup.sh 建的 .venv，不用手动激活
P="${1:?工程}"; shift; cd "$P" || exit 1
set -euo pipefail
[[ -f pnpm-lock.yaml && -f node_modules/.modules.yaml && -x node_modules/.bin/remotion && ! -e package-lock.json && ! -e node_modules/.package-lock.json ]] || { echo "请先通过口播工具包准备 pnpm 依赖，保留原工程，勿混用其他安装方式" >&2; exit 1; }
rm -rf out/bundle; pnpm exec remotion bundle src/index.ts --out-dir out/bundle >/dev/null 2>&1 || exit 1
for spec in "$@"; do
  id=${spec%%:*}; n=${spec##*:}
  [[ "$n" =~ '^c[0-9]+$' ]] || { echo "无效片段编号 $n"; exit 1; }
  old=(out/seq/sheet_${n}_*.jpg(N))
  if (( $#old )); then rm -f -- "${old[@]}"; fi
  rm -rf out/seq/$n; mkdir -p out/seq/$n
  if ! pnpm exec remotion render out/bundle "$id" out/seq/$n --sequence --every-nth-frame=30 --image-format=jpeg --scale=0.3 --concurrency=6 --log=error >/dev/null 2>&1
  then
    # 不混用失败后留下的半套帧。
    rm -rf out/seq/$n; mkdir -p out/seq/$n
    pnpm exec remotion render out/bundle "$id" out/seq/$n --sequence --every-nth-frame=30 --image-format=jpeg --scale=0.3 --concurrency=4 2>&1 | tail -5
  fi
  python3 - "$n" <<'PY'
import sys, glob, re
from PIL import Image, ImageDraw
n = sys.argv[1]
fs = sorted(glob.glob(f"out/seq/{n}/*.jpeg"), key=lambda f: int(re.findall(r"(\d+)", f.split("/")[-1])[-1]))
if not fs: raise SystemExit("审片渲染失败，未生成画面")
W, H = 324, 576
for part in range(0, len(fs), 36):
    ch = fs[part:part + 36]
    o = Image.new("RGB", (W * 9, H * 4), "black"); d = ImageDraw.Draw(o)
    for i, f in enumerate(ch):
        im = Image.open(f)
        if im.size != (W,H): raise SystemExit(f"审片帧画幅不符 {im.size}")
        o.paste(im, ((i % 9) * W, (i // 9) * H)); d.text(((i % 9) * W + 6, (i // 9) * H + 4), f"{part + i}s", fill=(255, 255, 0))
    o.save(f"out/seq/sheet_{n}_{part // 36}.jpg", quality=90)
print(n, len(fs), "帧 →", f"out/seq/sheet_{n}_*.jpg")
PY
done
rm -rf out/bundle
