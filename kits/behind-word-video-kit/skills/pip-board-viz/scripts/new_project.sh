#!/bin/zsh
# 用法:
#   new_project.sh <工程目录> --input <输入目录> --title "第一行|第二行可空|手写英文"   已有成品口播时
#   new_project.sh <工程目录> --cut-first                                             兼容入口，只建中性粗剪工程
#   new_project.sh <工程目录> --adopt [--title "..."]                                 先填 src/title.json 或用 --title
# 输入目录必须有 public/aroll.mp4、_work/tokens.txt、_work/subtitles.json（格式见 check_input.py）。
set -e
P="$1"; shift || true
INPUT=""; TITLE=""; MODE="input"
while (( $# )); do
  case "$1" in
    --input) INPUT="$2"; shift 2 ;;
    --title) TITLE="$2"; shift 2 ;;
    --cut-first) MODE="cut"; shift ;;
    --adopt) MODE="adopt"; shift ;;
    *) echo "未知参数: $1"; exit 1 ;;
  esac
done
[[ -n "$P" ]] || { echo "用法见脚本开头"; exit 1; }
[[ "$MODE" != "input" || -d "$INPUT" ]] || { echo "用法见脚本开头"; exit 1; }
SK="${0:A:h:h}"
KIT="${SK:h:h}"
[[ -n "$RENDER_HELPER" || ! -x "$KIT/.venv/bin/python3" ]] || PATH="$KIT/.venv/bin:$PATH"   # 用 setup.sh 建的 .venv，不用手动激活

if [[ "$MODE" == "cut" ]]; then
  exec zsh "$KIT/skills/behind-word-viz/scripts/new_project.sh" "$P"
fi

write_title() {
  python3 - "$TITLE" "$P/src/title.json" "$KIT/tools" "$1" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[3])
from gate import pip_title
p = Path(sys.argv[2])
try:
    title = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if sys.argv[1]:
        a, b, en = sys.argv[1].split("|")
        if not isinstance(title, dict):
            title = {}
        title.update(l1=a, l2=b, en=en)
    a, b, en = pip_title(title)
except ValueError as e:
    raise SystemExit(f"核对 src/title.json 或 --title '中文第一行|第二行可空|手写英文'：{e}")
if sys.argv[1] and sys.argv[4] != "--check":
    title.update(l1=a, l2=b, en=en)
    p.write_text(json.dumps(title, ensure_ascii=False)+"\n", encoding="utf-8")
PY
}

# 接上口播：同步片长、人脸跟踪、字体子集
attach() {
  python3 "$SK/scripts/check_input.py" "$P"
  # 原子集脚本读取文件里的实际字符。只还原 JSON 转义，不改标题、字幕文字或时间。
  python3 - "$P/src/title.json" "$P/_work/subtitles.json" <<'PY'
import json, sys
from pathlib import Path
for path in map(Path, sys.argv[1:]):
    raw = path.read_text(encoding="utf-8")
    if "\\u" in raw:
        path.write_text(json.dumps(json.loads(raw), ensure_ascii=False)+"\n", encoding="utf-8")
PY
  local FR=$(ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_read_packets -of csv=p=0 "$P/public/aroll.mp4")
  FR="${FR%%,*}"
  sed -i '' "s/DURATION_FRAMES = [0-9]*/DURATION_FRAMES = $FR/" "$P/src/config.ts"
  echo "片长 $FR 帧"
  python3 "$SK/scripts/face_track.py" "$P/public/aroll.mp4" "$P/src/faceTrack.json"
  (cd "$P" && zsh ./scripts_subset.sh >/dev/null) && echo "字体已子集化"
}

if [[ "$MODE" == "adopt" ]]; then
  [[ -f "$P/src/pipkit.tsx" ]] || { echo "不是圆窗工程: $P"; exit 1; }
  P="${P:A}"
  if [[ -f "$P/_gate/neutral.json" && -z "$RENDER_HELPER" ]]; then
    python3 - "$KIT/tools" "$P" <<'PYTHON'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import gate
if gate.require_previous(Path(sys.argv[2]), "package") != gate.PIP_STYLE:
    raise SystemExit("未选择高级口播包装")
PYTHON
  fi
  write_title
  attach
  echo "✓ 口播已接入。预览: cd \"$P\" && pnpm exec remotion studio --port 3137"
  exit 0
fi

[[ -e "$P" ]] && { echo "目标已存在: $P"; exit 1; }
if [[ "$MODE" == "input" ]]; then
  INPUT="${INPUT:A}"
  [[ ! -e "$INPUT/_gate/neutral.json" ]] || { echo "已有粗剪工程请直接在原工程选择包装并 --adopt"; exit 1; }
  python3 "$SK/scripts/check_input.py" "$INPUT"
  write_title --check
fi
mkdir -p "${P:h}"; P="${P:A}"
cp -R "$SK/assets/template" "$P"
mkdir -p "$P/public/sfx" "$P/public/img" "$P/public/fonts" "$P/_work" "$P/out"
print -r -- "$SK/assets" > "$P/.pack_assets"
cp "$SK/assets/fonts/Cherolina.otf" "$P/public/fonts/Cherolina.otf"
# 两种包装和中性粗剪共用锁定的 pnpm 依赖，禁止从任意相邻工程复制。
if [[ -n "${CODEX_SANDBOX:-}" ]]; then
  [[ "${P:A:h}" == "$KIT/projects" ]] || { echo "沙箱内请使用工具包 projects 下的独立工程"; exit 1; }
  (cd "$KIT" && python3 tools/render_request.py install "projects/${P:A:t}")
else
  python3 "$KIT/tools/render_helper.py" --install-project "$P"
fi
python3 "$KIT/tools/gate.py" style "$P" pip-board
"$SK/scripts/prep_sfx.sh" "$P"
write_title
cp "$INPUT/public/aroll.mp4" "$P/public/aroll.mp4"
cp "$INPUT/_work/tokens.txt" "$P/_work/tokens.txt"
cp "$INPUT/_work/subtitles.json" "$P/_work/subtitles.json"
attach
echo "✓ 工程就绪。预览: cd \"$P\" && pnpm exec remotion studio --port 3137"
