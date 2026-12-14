#!/bin/bash
# 在普通终端准备所选工具包。可从任意目录运行。
set -euo pipefail

usage() { echo '用法：prepare.sh [common|jianying|remotion|behind|all]（默认 behind）'; }
die() { printf '准备未完成：%s\n' "$*" >&2; exit 1; }
[ "$#" -le 1 ] || { usage >&2; exit 2; }
mode=${1:-behind}
case "$mode" in common|jianying|remotion|behind|all) ;; -h|--help) usage; exit 0 ;; *) usage >&2; exit 2 ;; esac

scripts=$(cd "$(dirname "$0")" && pwd -P)
self="$scripts/${0##*/}"
behind="$scripts/../kits/behind-word-video-kit"
[ "$(uname -s)" = Darwin ] || die '完整流程需要 macOS。'
unset PYTHONHOME PYTHONPATH

requires() { command -v "$1" >/dev/null 2>&1 || die "缺少 $1。$2"; }
if [[ "$mode" != common && "$mode" != jianying ]]; then
  requires node '请安装 Node.js 18 或更高版本。'
  node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)' || die '请安装 Node.js 18 或更高版本。'
  requires pnpm 'Remotion 需 pnpm 10，检查 PATH。剪映可单独准备。'
  pnpm --version >/dev/null || die '当前 pnpm 无法启动，请检查 Node.js 和 pnpm。'
fi
requires ffmpeg '可用 Homebrew 安装 ffmpeg。'
requires ffprobe '可用 Homebrew 安装 ffmpeg，其中包含 ffprobe。'
requires swift '请先安装 Apple 命令行工具，用于抠像和跟脸。'
requires git '请安装 Git 或 Apple 命令行工具。'
[ -f "$behind/setup.sh" ] && [ -f "$scripts/baseline.py" ] || die '找不到口播工具，请完整解压 Skill。'

# 只选能建立独立环境的基础解释器，跳过正在使用的其他项目的虚拟环境。
base_ok() {
  [ -x "$1" ] && "$1" -I -c 'import ensurepip, sys, venv; sys.exit(not (sys.version_info >= (3,10) and sys.prefix == sys.base_prefix))' >/dev/null 2>&1
}
find_python() {
  local name place candidate prefix
  if [ -n "${KIT_PYTHON:-}" ]; then
    candidate=$(command -v "$KIT_PYTHON") && base_ok "$candidate" || return 1
    printf '%s\n' "$candidate"
    return
  fi
  for name in python3.11 python3.12 python3.13 python3.14 python3.10 python3; do
    case "$name" in python3) prefix=python ;; *) prefix="python@${name#python}" ;; esac
    for place in "$(command -v "$name" || true)" "/opt/homebrew/bin/$name" "/usr/local/bin/$name" \
        "/opt/homebrew/opt/$prefix/bin/$name" "/usr/local/opt/$prefix/bin/$name" \
        "$HOME/.local/bin/$name" "/Library/Frameworks/Python.framework/Versions/${name#python}/bin/$name"; do
      if base_ok "$place"; then printf '%s\n' "$place"; return; fi
    done
  done
  # 用户可能在先前准备时指定过未加入 PATH 的基础 Python。
  if [ -x "$behind/.venv/bin/python" ] && [ ! -L "$behind/.venv" ]; then
    candidate=$("$behind/.venv/bin/python" -I -c 'import sys; print(sys._base_executable)' 2>/dev/null) || return 1
    if base_ok "$candidate"; then printf '%s\n' "$candidate"; return; fi
  fi
  return 1
}
base=$(find_python) || die '需要可建立虚拟环境的 Python 3.10 或更高版本。推荐安装 3.11 或 3.12，已有安装可用 KIT_PYTHON 指定解释器的完整路径。'
base=$("$base" -I -c 'import os, sys; print(os.path.abspath(sys.executable))')

# 同一 Skill 的两个准备命令排队。锁在脚本的只读文件句柄上，退出后自动释放。
if [ "${LOCAL_VIDEO_PREPARE_LOCKED:-}" != "$self" ]; then
  exec "$base" -I -c '
import fcntl, os, subprocess, sys
script, mode = sys.argv[1:]
with open(script, "rb") as handle:
    fcntl.flock(handle, fcntl.LOCK_EX)
    env = dict(os.environ, LOCAL_VIDEO_PREPARE_LOCKED=script)
    sys.exit(subprocess.call(["/bin/bash", script, mode], env=env))
' "$self" "$mode"
fi

# 两种包装共用 .venv，只补缺失依赖。遇到已损坏的环境就保留现场。
enable_venv() {
  local envdir="$PWD/.venv" py="$PWD/.venv/bin/python"
  created=0
  if [ -e "$envdir" ] || [ -L "$envdir" ]; then
    [ ! -L "$envdir" ] && [ -f "$envdir/pyvenv.cfg" ] && [ -r "$envdir/bin/activate" ] && [ -x "$py" ] &&
      "$py" -I -c 'from pathlib import Path; import ensurepip, pip, sys, venv; sys.exit(not (sys.version_info >= (3,10) and sys.prefix != sys.base_prefix and Path(sys.prefix).resolve() == Path(sys.argv[1]).resolve()))' "$envdir" ||
      die "已有 Python 环境无法沿用，已保留。请检查该目录，或另外解压一份 Skill：$envdir"
    grep -Eiq '^include-system-site-packages[[:space:]]*=[[:space:]]*true[[:space:]]*$' "$envdir/pyvenv.cfg" ||
      die "口播剪辑需要能读取基础 Python 依赖的环境，已保留原环境。请另外解压一份 Skill：$envdir"
  else
    "$base" -I -m venv --system-site-packages "$envdir"
    created=1
  fi
  source "$envdir/bin/activate"
  # 整个目录移动后，activate 里的旧绝对路径仍可能存在。
  PATH=${PATH#"$VIRTUAL_ENV/bin:"}
  export VIRTUAL_ENV="$envdir" PATH="$envdir/bin:$PATH"
  unset PIP_USER PIP_TARGET PIP_PREFIX PIP_ROOT PIP_PYTHON
  export PIP_REQUIRE_VIRTUALENV=true
}

behind_ready() {
  local font
  python -c 'import numpy, PIL, fontTools, brotli, faster_whisper, jieba, opencc' &&
    python skills/remotion-cut/scripts/rc_model.py --check || return 1
  if [[ "$mode" == jianying || "$mode" == all ]]; then
    python -c 'from Crypto.Cipher import AES' || return 1
  fi
  for font in skills/{behind-word-viz,pip-board-viz}/assets/fonts/*; do
    [ -f "$font" ] && [ -f "$HOME/Library/Fonts/${font##*/}" ] || return 1
  done
}
prepare_behind() (
  cd "$behind"
  "$base" -I "$scripts/baseline.py"
  enable_venv
  if [ "$created" = 1 ] || ! behind_ready >/dev/null 2>&1; then
    case "$mode" in
      common) /bin/bash ./setup.sh --common ;;
      jianying|all) /bin/bash ./setup.sh --jianying ;;
      *) /bin/bash ./setup.sh ;;
    esac
    behind_ready || die '当前步骤的依赖、转写模型或字体尚未备齐，请查看上方提示。'
  fi
  echo '当前步骤所需的 Python 依赖、转写模型和字体已就绪。'
)
prepare_behind
