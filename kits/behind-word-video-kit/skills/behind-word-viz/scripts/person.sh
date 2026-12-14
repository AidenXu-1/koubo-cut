#!/bin/zsh
# 抠像：口播 + Vision 人像分割遮罩 → 只有人物的透明 webm（VP9 alpha），边缘 1.2px 羽化。约每秒 7 帧。
# 口播应是 30fps（rebuild_aroll / from_srt 已统一），否则遮罩逐帧会错位。
# 用法: person.sh <工程> <id>
SK="${0:A:h}"; P="${1:?工程}"; n="${2:?id}"
mkdir -p "$P/_work/matte"; touch "$P/_work/matte/.busy_$n"
swift "$SK/seg.swift" "$P/public/aroll_$n.mp4" 720 1280 2>"$P/_work/matte/seg_$n.log" | \
ffmpeg -v error -y -i "$P/public/aroll_$n.mp4" -f rawvideo -pix_fmt gray -s 720x1280 -r 30 -i - \
  -filter_complex "[0:v]scale=720:1280,fps=30[b];[1:v]gblur=sigma=1.2,format=gray[m];[b][m]alphamerge,format=yuva420p[v]" -map "[v]" -an \
  -c:v libvpx-vp9 -b:v 2M -deadline good -cpu-used 4 -row-mt 1 -auto-alt-ref 0 "$P/public/person_$n.webm" && echo "done $n"
rm -f "$P/_work/matte/.busy_$n"
