#!/bin/zsh
# 用法: export.sh <工程> <输出目录> "C1-片名:文件名" ["C2-片名:文件名" ...]
# 确认高清交付后，直接从母版包装导出，保留 BT.709、CRF 16、320k AAC 和音画校正。
set -e
SK="${0:A:h}"
P="${1:?工程}"; DST="${2:?输出目录}"; shift 2; DST="${DST:A}"
cd "$P"
[[ -f pnpm-lock.yaml && -f node_modules/.modules.yaml && -x node_modules/.bin/remotion && ! -e package-lock.json && ! -e node_modules/.package-lock.json ]] || { echo "请先通过口播工具包准备 pnpm 依赖，保留原工程，勿混用其他安装方式" >&2; exit 1; }
(( $# > 0 )) || { echo "请指定要导出的成片"; exit 1; }
if [[ -f _gate/neutral.json && -z "$RENDER_HELPER" ]]; then
  python3 "${SK:h:h:h}/tools/gate.py" ready "$PWD" behind-word
fi
mkdir -p "$DST" out
WORK=$(mktemp -d "out/export-XXXXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
pnpm exec remotion bundle src/index.ts --out-dir "$WORK/bundle"
for spec in "$@"; do
  id=${spec%%:*}; name=${spec##*:}
  [[ "$id" == [Cc]<->-* && -n "$name" && "$name" != */* ]] || { echo "请给出正式成片编号和文件名"; exit 1; }
  echo "== $name $(date +%H:%M:%S)"
  pnpm exec remotion render "$WORK/bundle" "$id" "$WORK/output.mp4" --codec=h264 --color-space=bt709 --crf=16 --jpeg-quality=${JPGQ:-95} --offthreadvideo-cache-size-in-bytes=2000000000 --audio-codec=aac --audio-bitrate=320k --concurrency=${CONC:-3} --timeout=${TIMEOUT:-120000} --log=error
  cid=$(printf "%s" "${id%%-*}" | tr "A-Z" "a-z")
  python3 "$SK/fix_av_sync.py" "$WORK/output.mp4" "public/aroll_$cid.mp4"
  # H.264 码流和 MP4 容器都写入同一 BT.709 标记，避免某些播放器只识别到矩阵。只封装，不转码。
  ffmpeg -v error -y -i "$WORK/output.mp4" -map 0:v:0 -map 0:a:0 -c copy -colorspace bt709 -color_primaries bt709 -color_trc bt709 -bsf:v h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1 -movflags +faststart "$WORK/tagged.mp4"
  rm "$WORK/output.mp4"
  target="$DST/$name.mp4"
  version=1
  while [[ -e "$target" ]]; do
    version=$((version+1))
    target="$DST/$name-v$version.mp4"
  done
  mv -n "$WORK/tagged.mp4" "$target"
  [[ ! -f "$WORK/tagged.mp4" ]] || { echo "输出目录中出现了同名成片，请重新导出"; exit 1; }
  echo "已生成 $target。请用 gate.py export 检查该文件。"
done
