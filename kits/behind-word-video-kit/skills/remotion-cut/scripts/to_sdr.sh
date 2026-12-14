#!/bin/zsh
# HDR → SDR BT.709，并修掉 AVFoundation 导出时没有色调映射的第 1 帧。
# 用法: to_sdr.sh <原视频> <输出.mp4> [起始秒 时长秒]
set -e
IN="${1:?原视频}"; OUT="${2:?输出.mp4}"
HERE="${0:A:h}"
TMP="${OUT:r}.tonemap.mp4"
trap 'rm -f "$TMP"' EXIT
if [ -n "${3:-}" ]; then swift "$HERE/to_sdr.swift" "$IN" "$TMP" h264 "$3" "${4:?时长}"; else swift "$HERE/to_sdr.swift" "$IN" "$TMP"; fi
ffmpeg -v error -y -i "$TMP" \
  -vf "trim=start_frame=1,setpts=PTS-STARTPTS,tpad=start=1:start_mode=clone,format=yuv420p" \
  -c:v libx264 -preset medium -crf 12 \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -c:a copy -movflags +faststart "$OUT"
echo "✅ SDR: $OUT"
