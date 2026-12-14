"""让仓库里的脚本不用手动激活就用对 Python。脚本开头 import 这个模块即可，不用调函数。

背景：工具包要 Python 3.10+，依赖由 ./setup.sh 装进仓库根目录的 .venv。
使用者终端里的 python3 可能是 3.9（macOS 自带），也可能版本够但没装依赖。

被 import 时（只在「正在运行的主脚本是本仓库 tools/ skills/ cases/ 里的文件」时生效）：
  1. 有 .venv 且当前解释器不是它：把 .venv/bin 放到 PATH 最前，用 .venv/bin/python 原样重跑本命令。
     PATH 一并改掉，脚本再调用的 zsh 脚本、qa.mjs 里的 python3 也是同一个。
  2. 没有 .venv 且当前 Python 低于 3.10：报错，让使用者先运行 ./setup.sh。
  3. 其余情况不动（已经在 .venv 里；或没有 .venv 但版本够，沿用以前装在系统里的依赖）。

渲染助手的子进程（环境变量 RENDER_HELPER=1）不转：助手在沙箱外，只用它自己在仓库外准备的解释器，
不碰仓库里的 .venv（沙箱里的 AI 能改它）。render_helper.py 本身也不 import 这个模块。
"""
import os
import sys

MIN = (3, 10)
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
VENV = os.path.join(ROOT, ".venv")
TREES = ("tools", "skills", "cases")
GUARD = "KIT_PYTHON_REEXEC"


def main_script():
    """主脚本的真实路径；python3 -c、python3 -、python3 -m unittest 这些不算。"""
    path = getattr(sys.modules.get("__main__"), "__file__", None)
    if not path:
        return None
    path = os.path.realpath(path)
    return path if any(path.startswith(os.path.join(ROOT, tree) + os.sep) for tree in TREES) else None


def in_venv():
    return os.path.realpath(sys.prefix) == os.path.realpath(VENV)


def path_with_venv(current):
    first = os.path.join(VENV, "bin")
    return os.pathsep.join([first] + [p for p in current.split(os.pathsep) if p and p != first])


def ensure():
    if os.environ.get("RENDER_HELPER") or not main_script():
        return
    python = os.path.join(VENV, "bin", "python")
    usable = os.access(python, os.X_OK)
    if usable:
        os.environ["PATH"] = path_with_venv(os.environ.get("PATH", ""))
    if in_venv():
        os.environ.pop(GUARD, None)
        return
    if usable and os.environ.get(GUARD) != VENV:
        os.environ[GUARD] = VENV      # .venv 坏掉时不反复重跑
        sys.stdout.flush()
        sys.stderr.flush()
        os.execv(python, [python, *sys.argv])
    if sys.version_info < MIN:
        sys.exit(f"❌ 这个工具包要 Python {MIN[0]}.{MIN[1]} 以上，现在用的是 {sys.version.split()[0]}（{sys.executable}）。\n"
                 f"   先在仓库根目录运行 ./setup.sh：它会自动找 3.10+ 的 Python，把依赖装进 {VENV}，之后照常用 python3 运行即可。")


ensure()
