#!/bin/zsh
# 高级口播包装分段渲染。同一次验收的中断可续跑，换版后分段视频、混音均重新生成。
set -e
cd "$(dirname "$0")"
[[ -f pnpm-lock.yaml && -f node_modules/.modules.yaml && -x node_modules/.bin/remotion && ! -e package-lock.json && ! -e node_modules/.package-lock.json ]] || { echo "请先通过口播工具包准备 pnpm 依赖，保留原工程，勿混用其他安装方式" >&2; exit 1; }
if [[ -f _gate/neutral.json && -z "$RENDER_HELPER" ]]; then
  ASSETS=$(cat .pack_assets)
  python3 "${ASSETS:A:h:h:h}/tools/gate.py" ready "$PWD" pip-board
fi
TOTAL=$(grep -o "DURATION_FRAMES = [0-9]*" src/config.ts | grep -o "[0-9]*$")
[[ "$TOTAL" == <-> && "$TOTAL" -gt 0 ]] || { echo "未获取有效片长"; exit 1; }
mkdir -p out
# 只以真实核验过的一版为缓存依据。未绑定的独立旧工程不跨次复用。
if [[ -f _gate/neutral.json && -f _gate/package.json && -f _gate/accept.json ]]; then
  KEY=$(shasum -a 256 _gate/package.json _gate/accept.json render_chunks.sh | shasum -a 256 | cut -d' ' -f1)
  WORK="out/render-cache/$KEY"
  mkdir -p "$WORK"
else
  WORK=$(mktemp -d "out/render-XXXXXXXX")
fi
STEP=1800
: > "$WORK/list.tmp"
i=0
for ((s=0; s<TOTAL; s+=STEP)); do
  e=$(( s+STEP-1 < TOTAL-1 ? s+STEP-1 : TOTAL-1 ))
  f=$(printf "%s/c%02d.mp4" "$WORK" "$i")
  if [[ ! -s "$f" ]]; then
    echo "== chunk $i frames $s-$e"
    pnpm exec remotion render Main "$f.tmp.mp4" --frames=$s-$e --concurrency=${CONCURRENCY:-6} --crf=18 --muted --codec=h264 --color-space=bt709
    mv "$f.tmp.mp4" "$f"
  fi
  echo "file '$(basename "$f")'" >> "$WORK/list.tmp"
  i=$((i+1))
done
mv "$WORK/list.tmp" "$WORK/list.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$WORK/list.txt" -c copy "$WORK/video.mp4"
if [[ ! -s "$WORK/mix.wav" ]]; then
  pnpm exec remotion render Main "$WORK/mix.tmp.wav" --codec=wav --concurrency=1
  mv "$WORK/mix.tmp.wav" "$WORK/mix.wav"
fi
ffmpeg -v error -y -i "$WORK/video.mp4" -i "$WORK/mix.wav" -map 0:v -map 1:a -c:v copy -bsf:v h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1 -colorspace bt709 -color_primaries bt709 -color_trc bt709 -af "alimiter=limit=0.89:attack=2:release=50:level=disabled:latency=1" -c:a aac -b:a 256k -shortest -movflags +faststart "$WORK/final.mp4"
target="out/成片.mp4"
version=1
while [[ -e "$target" ]]; do
  version=$((version+1))
  target="out/成片-v$version.mp4"
done
mv -n "$WORK/final.mp4" "$target"
[[ ! -f "$WORK/final.mp4" ]] || { echo "输出目录中出现了同名成片，请重新导出"; exit 1; }
echo "已生成 $target。请用 gate.py export 检查该文件。"
