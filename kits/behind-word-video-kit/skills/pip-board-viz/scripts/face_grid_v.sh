#!/bin/zsh
# 竖屏 A-roll 抽 8 帧拼 4×2 网格(每格画 10% 线),读人脸中心 → config.ts 的 FACE_X / FACE_Y(1080×1920 像素)
# 用法: face_grid_v.sh <aroll.mp4> <out.jpg>
set -e
IN="$1"; OUT="$2"
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$IN")
STEP=$(python3 -c "print(float('$DUR')/9)")
ffmpeg -v error -y -i "$IN" -vf "fps=1/$STEP,scale=270:480,drawgrid=w=27:h=48:t=1:c=red@0.6,tile=4x2" -frames:v 1 "$OUT"
echo "每格 = 画面 10%(x 108px,y 192px):$OUT"
