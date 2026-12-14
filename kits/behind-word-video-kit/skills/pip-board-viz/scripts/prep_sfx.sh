#!/bin/zsh
# 用法: prep_sfx.sh <工程目录>  把本风格包 assets/sfx 里的音效复制到工程 public/sfx。
set -e
P="${1:?工程目录}"
SK="${0:A:h:h}"
mkdir -p "$P/public/sfx"
cp "$SK"/assets/sfx/*.wav "$P/public/sfx/"
echo "音效已复制 $(ls "$P/public/sfx" | wc -l | tr -d ' ') 个 → $P/public/sfx"
