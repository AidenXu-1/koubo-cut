#!/bin/bash
# 检查环境、安装 Python 依赖和字体。可以重复运行：已有的 .venv 和字体不会被覆盖。
# Python：自动找 3.10 以上的解释器，在仓库根目录建 .venv，依赖都装在里面（不动系统 Python）。
#   想指定解释器：KIT_PYTHON=/path/to/python3.12 ./setup.sh
cd "$(dirname "$0")" || exit 1
fail=0
PY_OK=0
VENV="$PWD/.venv"
VPY="$VENV/bin/python"

check() {
  if command -v "$1" >/dev/null 2>&1; then echo "✅ $1"; else echo "❌ 缺 $1：$2"; fail=1; fi
}

# 版本够（3.10+）并且能建虚拟环境
py_ok() {
  "$1" -c 'import sys, venv, ensurepip; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1
}
py_version() {
  "$1" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))' 2>/dev/null
}

# 依次查 python3.13 … python3.10、Homebrew 路径、python3；跳过本仓库 .venv 里的（激活过 .venv 时 PATH 里会有它）
pick_python() {
  local names="python3.13 python3.12 python3.11 python3.10" dirs="${KIT_PYTHON_DIRS-/opt/homebrew/bin /usr/local/bin}" c p
  for c in ${KIT_PYTHON:+"$KIT_PYTHON"} $names \
           $(for p in $dirs; do for c in $names; do echo "$p/$c"; done; done) \
           $(for p in $dirs; do echo "$p/python3"; done) python3; do
    p=$(command -v "$c" 2>/dev/null) || continue
    case "$p" in "$VENV"/*) continue ;; esac
    if py_ok "$p"; then echo "$p"; return 0; fi
  done
  return 1
}

[ "$(uname)" = "Darwin" ] && echo "✅ macOS" || { echo "❌ 完整流程需要 macOS（Vision 抠像）"; fail=1; }

# ---------- Python：.venv ----------
if [ -e "$VENV" ] || [ -L "$VENV" ]; then
  if [ -x "$VPY" ] && py_ok "$VPY"; then
    echo "✅ Python $(py_version "$VPY")（已有的 .venv，沿用）"; PY_OK=1
  else
    # 建它的那个 Python 被卸载或升级了，或者版本低于 3.10。不删，挪到一边再重建
    aside="$PWD/.venv.broken-$(date +%Y%m%d-%H%M%S)"
    if mv "$VENV" "$aside"; then echo "⚠️ 原来的 .venv 用不了（Python 没了或低于 3.10），已挪到 ${aside##*/}，确认不要了可以删掉"
    else echo "❌ 原来的 .venv 用不了，也挪不走：请手动处理 $VENV 后重新运行"; fail=1; PY_OK=-1; fi
  fi
fi
if [ "$PY_OK" = 0 ]; then
  if BASE=$(pick_python); then
    if "$BASE" -m venv --system-site-packages "$VENV" && py_ok "$VPY"; then
      echo "✅ Python $(py_version "$VPY")（${BASE}）→ 已建 .venv"; PY_OK=1
    else
      echo "❌ 用 ${BASE} 建 .venv 失败（看上面的报错）"; fail=1
      # 半成品不留，免得下次被当成可用的
      [ -x "$VPY" ] && py_ok "$VPY" || rm -rf "$VENV"
    fi
  else
    have=$(command -v python3 2>/dev/null)
    echo "❌ 没找到 Python 3.10 以上的版本${have:+（python3 是 $(py_version "$have")：${have}）}"
    echo "   安装：brew install python@3.12"
    echo "   没有 Homebrew 的话，到 https://www.python.org/downloads/macos/ 下载 3.12 的安装包"
    echo "   装好后重新运行 ./setup.sh（已经装在别处时：KIT_PYTHON=<python 路径> ./setup.sh）"
    fail=1
  fi
fi
[ "$PY_OK" = 1 ] || PY_OK=0

if [[ "${1:-}" != --jianying && "${1:-}" != --common ]]; then
  check node "安装 Node 18+"
  check pnpm "请安装 pnpm 10 并确认可以从终端运行"
fi
check ffmpeg "brew install ffmpeg"
check ffprobe "brew install ffmpeg"
check swift "xcode-select --install"
JIANYING=0; [ "${1:-}" = "--jianying" ] && JIANYING=1
# 剪映回听复用同一份本地 small 模型。独立安装的 whisper.cpp 仍可选用。
if [ "$PY_OK" = 1 ]; then
  "$VPY" -m pip install --quiet --disable-pip-version-check numpy pillow fonttools brotli faster-whisper jieba opencc-python-reimplemented $( [ "$JIANYING" = 1 ] && echo pycryptodome ) \
    && echo "✅ Python 依赖（装在 .venv）" || { echo "❌ Python 依赖安装失败"; fail=1; PY_OK=0; }
else
  echo "❌ Python 依赖没装：先解决上面的 Python 问题"
fi

if [ "$PY_OK" = 1 ]; then
  "$VPY" skills/remotion-cut/scripts/rc_model.py || fail=1
else
  echo "❌ 转写模型未准备：Python 依赖没装好"; fail=1
fi

# 两个风格包各自带字体；同名字体已存在就不动，内容不同时提示
mkdir -p "$HOME/Library/Fonts"
for pack in behind-word-viz pip-board-viz; do
  for f in "skills/$pack/assets/fonts/"*; do
    name=$(basename "$f")
    target="$HOME/Library/Fonts/$name"
    if [ -e "$target" ]; then
      if cmp -s "$f" "$target"; then echo "✅ 字体已存在 ${name}（${pack}）"; else echo "⚠️ 字体 ${name} 已存在且内容不同，保留你原来的（${pack}）"; fi
    elif cp "$f" "$target"; then echo "✅ 已安装字体 ${name}（${pack}）"; else echo "❌ 字体安装失败 ${name}"; fail=1; fi
  done
done

if [ "$JIANYING" = 1 ]; then
  [ -d "$HOME/Movies/JianyingPro/User Data/Projects/com.lveditor.draft" ] && echo "✅ 找到剪映草稿目录" || echo "⚠️ 没找到剪映草稿目录"
fi

mkdir -p work projects
[ "$fail" = 0 ] && echo "环境就绪，下一步读 AGENTS.md（之后照常用 python3 运行脚本，会自动改用 .venv，不用手动激活）" || { echo "请先解决上面的 ❌"; exit 1; }
