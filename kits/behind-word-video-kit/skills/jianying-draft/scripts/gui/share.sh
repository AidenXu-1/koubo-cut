#!/bin/bash
# 剪映「分享审阅」自动化（2026-10-03 在 0922 合集上试通，坐标基于 1512x982 点的屏幕、剪映窗口最大化）
# 用法: share.sh "作品名称"   —— 前提：剪映已打开目标草稿，并且这个草稿【从没分享过】
# 注意：分享按整个草稿出一条链接；同一草稿第二次点分享会直接弹出旧链接。多时间线合集只能拿到一条。
# 依赖：终端有「辅助功能」+「屏幕录制」权限。生成前务必截图确认保存位置是「我的云空间」（会跳成小组空间）。
G=$(cd "$(dirname "$0")" && pwd)
c(){ osascript -l JavaScript "$G/click.js" "$@"; }
w(){ python3 -c "import time;time.sleep($1)"; }
c 1308 45; w 3                                   # 右上角「分享」
printf '%s' "$1" | pbcopy; c 968 365; w 0.4      # 作品名称输入框
osascript -e 'tell application "System Events" to keystroke "a" using command down' -e 'delay 0.2' -e 'tell application "System Events" to keystroke "v" using command down'
w 1.5; screencapture -x /tmp/jy_share_check.png  # 人工/模型核对：名称 + 保存位置
[ "$2" = "--go" ] || { echo "已填名称，核对 /tmp/jy_share_check.png 后加 --go 重跑生成"; exit 0; }
c 1024 663                                       # 「生成链接」
for i in $(seq 1 40); do w 10; printf '' | pbcopy; c 945 664; w 1
  v=$(pbpaste); if echo "$v" | grep -q capcut.cn/share; then echo "$v"; c 1025 664; exit 0; fi; done
echo TIMEOUT; exit 1
