#!/usr/bin/env python3
"""渲染助手：在沙箱外替沙箱里的 AI 跑 Chromium、Vision、AVFoundation 相关的固定命令。

为什么需要：Codex 默认沙箱（macOS seatbelt）里 Chromium 起不来（bootstrap_check_in … Permission denied (1100)），
Remotion Studio 监听文件报 EMFILE，Vision 抠像不报错地出一张全白遮罩，人脸识别找不到脸，HDR 转 SDR 直接崩。

怎么用（使用者在一个普通终端里，不是 Codex 里）：
  cd <仓库根目录>
  python3 tools/render_helper.py --install-project <工程目录>  # 原生工程一次性准备 pnpm 依赖
  python3 tools/render_helper.py                       # 一直开着，Ctrl-C 结束
  python3 tools/render_helper.py --allow-output ~/Movies/成片   # 允许把成片导出到工程以外的这个目录
  python3 tools/render_helper.py --seed <可信的同版 pnpm node_modules>  # 不联网：从已有依赖克隆
沙箱里的 AI 只通过 tools/render_request.py 往 .render-helper/ 里放请求文件。

只做白名单里的事，命令行由本文件拼，不走 shell，不接受任意命令：
  install          检查并从助手 pnpm 依赖仓克隆，已有同版原样复用，拒绝覆盖手改
  studio-start/stop/list   每个工程一个 Studio，只监听本机
  still            渲染一帧
  review           简单口播包装联系表（review.sh）
  qa               圆窗联系表（qa.mjs）
  export           简单口播包装导出（export.sh），先过精剪验收并取得导出原话
  render-chunks    圆窗导出（render_chunks.sh），同上
  matte            Vision 抠像（person.sh / person_windows.py）
  pip-adopt        圆窗接口播（new_project.sh --adopt，含人脸跟踪）
  cover-seg        封面抠像（seg_still.swift）
  to-sdr           HDR 素材转 SDR（to_sdr.sh）
  gate-package / round-begin   闸门里要渲染的两步（gate.py 原样执行）

信任边界（本助手在沙箱外，有使用者的全部权限）：
  - 工具脚本只从启动时 HEAD 提交导出的私有快照里执行；仓库里的 tools/ skills/ cases/ 和快照不一致就拒绝。
  - 依赖只认助手自己装的依赖仓（pnpm install --frozen-lockfile --ignore-scripts，放在仓库外）。工程的 node_modules 由 install 动作从依赖仓克隆，
    克隆时记下每个文件的大小、时间和 inode；之后任何改动都会被发现并拒绝。
  - 工程的 package.json、remotion.config.ts、锁文件、qa.mjs、render_chunks.sh、scripts_subset.sh 必须和风格模板一致。
  - 子进程只带最小环境变量，不带令牌和凭据；不运行任何工程或依赖安装脚本。
  - Python 也一样：助手和它的子进程只用仓库外的 Python 3.10+，包装在助手自己建的环境里（状态目录下的 python/）。
    仓库里的 .venv 是给沙箱里的命令用的，AI 能改它，助手不用；用它启动助手时会自动换回仓库外的解释器。
  - 剩下的风险：工程里的 TS/TSX 仍然会在沙箱外被打包并在 Chromium 里执行（打包器的内联 loader 还能让它在 Node 里执行），
    Studio 开着时本机任何进程都能访问它的接口；检查和执行之间有很短的时间差。所以只对你信任的工程开这个助手。

只用标准库。状态目录默认 ~/.render-helper（可用 --state 或 RENDER_HELPER_HOME 改），必须在仓库外、沙箱写不到的地方。
"""
import argparse
import contextlib
import ctypes
import fcntl
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import site
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ".render-helper"
SUBDIRS = ("requests", "running", "results", "logs", "cancel")
SNAP_TREES = ("tools", "skills", "cases")
LOCK_REL = "tools/pnpm-lock.yaml"
PRELOAD_REL = "tools/render_helper_loopback.cjs"
REMOTION_CLI = "node_modules/@remotion/cli/remotion-cli.js"
HEARTBEAT_EVERY = 2.0
HEARTBEAT_STALE = 15.0
REQUEST_MAX_BYTES = 64 * 1024
REQUEST_MAX_AGE = 600
KEEP_DAYS = 7
TIMEOUT_MAX = 6 * 3600
STUDIO_PORTS = range(3300, 3400)
STUDIO_MAX = 4
STUDIO_READY = 120
PY_MIN = (3, 10)
PY_NAMES = ("python3.13", "python3.12", "python3.11", "python3.10")
PY_DIRS = ("/opt/homebrew/bin", "/usr/local/bin")
PY_DEPS = ("numpy", "pillow", "fonttools", "brotli")     # 助手的子进程（闸门、抠像检查、字体子集、联系表）要用的包
PY_REEXEC = "RENDER_HELPER_PY_REEXEC"

ID_RE = re.compile(r"^[0-9]{8}-[0-9]{6}-[0-9a-f]{8}$")
PROJECT_RE = re.compile(r"^projects/([^/\x00-\x1f\x7f.][^/\x00-\x1f\x7f]{0,119})$")
COMP_RE = re.compile(r"^[A-Za-z0-9一-鿿][A-Za-z0-9一-鿿-]{0,79}$")
CLIP_RE = re.compile(r"^c[0-9]{1,2}$")
FILE_RE = re.compile(r"^[A-Za-z0-9_一-鿿][A-Za-z0-9_一-鿿 .-]{0,79}$")
REL_PART_RE = re.compile(r"^[A-Za-z0-9_一-鿿][A-Za-z0-9_一-鿿 .-]{0,119}$")

BEHIND, PIP = "behind-word", "pip-board"
PACK = {BEHIND: "skills/behind-word-viz", PIP: "skills/pip-board-viz"}
PINNED = {BEHIND: ("package.json", "remotion.config.ts"),
          PIP: ("package.json", "remotion.config.ts", "qa.mjs", "render_chunks.sh", "scripts_subset.sh")}
FOREIGN_LOCKS = ("yarn.lock", "package-lock.json", "bun.lock", "bun.lockb", "npm-shrinkwrap.json")
DEFAULT_TIMEOUT = {"install": 1800, "studio-start": 180, "studio-stop": 60, "studio-list": 30, "still": 900, "review": 3600, "qa": 3600,
                   "export": TIMEOUT_MAX, "render-chunks": TIMEOUT_MAX, "matte": 7200, "pip-adopt": 1800, "cover-seg": 600, "to-sdr": 7200,
                   "gate-package": 7200, "round-begin": 3600}
EXIT_REJECTED, EXIT_TIMEOUT, EXIT_CANCELED, EXIT_LOST = 64, 124, 130, 75


class Reject(Exception):
    """请求不合规，不执行。"""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def now():
    return time.strftime("%H:%M:%S")


def inside(path, base):
    path, base = str(path), str(base)
    return path == base or path.startswith(base.rstrip("/") + "/")


def python_info(path):
    """问一个解释器：(版本, 它背后的真实解释器)。虚拟环境里的 python 报的是建它的那个。跑不起来返回 None。"""
    code = "import os, sys; print(*sys.version_info[:3]); print(getattr(sys, '_base_executable', None) or sys.executable)"
    try:
        r = subprocess.run([str(path), "-I", "-c", code], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        version, base = r.stdout.splitlines()[:2]
        return tuple(int(x) for x in version.split()), base
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def find_python(root, first=()):
    """找一个仓库外的 Python 3.10+：先 first，再 python3.13 … python3.10、Homebrew 路径、python3。找不到返回 None。"""
    names = [*first, *PY_NAMES, *(f"{d}/{n}" for d in PY_DIRS for n in PY_NAMES), *(f"{d}/python3" for d in PY_DIRS), "python3"]
    for name in names:
        found = shutil.which(str(name))
        if not found:
            continue
        info = python_info(found)
        if not info or info[0] < PY_MIN:
            continue
        # 仓库里的 .venv/bin/python3：用建它的那个解释器，不用它本身
        for path in (found, info[1]):
            if path and os.path.isfile(path) and not inside(os.path.abspath(path), root) and not inside(os.path.realpath(path), root):
                return os.path.abspath(path)
    return None


def python_problem(root):
    """当前解释器不能用来跑助手的原因；能用返回 None。"""
    if sys.version_info < PY_MIN:
        return f"现在的 Python 是 {sys.version.split()[0]}，要 {PY_MIN[0]}.{PY_MIN[1]} 以上"
    for path in (sys.executable, sys.prefix):
        if inside(os.path.abspath(path), root) or inside(os.path.realpath(path), root):
            return "现在的 Python 在仓库里（.venv），沙箱里的 AI 能改它"
    return None


def use_outside_python(root=ROOT):
    """助手要跑在仓库外的 Python 3.10+ 上。当前解释器不合适就找一个合适的，原样重跑本命令。"""
    problem = python_problem(root)
    if not problem:
        return
    found = None if os.environ.get(PY_REEXEC) else find_python(root, [getattr(sys, "_base_executable", None) or sys.executable])
    if not found:
        raise SystemExit(f"❌ {problem}，也没找到仓库外可用的 Python {PY_MIN[0]}.{PY_MIN[1]}+（查过 {'、'.join(PY_NAMES)}、Homebrew 路径和 python3）。\n"
                         "   安装：brew install python@3.12（没有 Homebrew 就到 https://www.python.org/downloads/macos/ 下载安装包），装好后重新运行本命令")
    print(f"[{now()}] {problem}，改用 {found}", flush=True)
    os.environ[PY_REEXEC] = "1"
    os.execv(found, [found, *sys.argv])


def clone_file(src, dst):
    """APFS 上克隆不占空间，别的盘退回复制。"""
    try:
        libc = ctypes.CDLL("libSystem.dylib", use_errno=True)
        if libc.clonefile(os.fsencode(str(src)), os.fsencode(str(dst)), 0) == 0:
            return
    except (OSError, AttributeError):
        pass
    shutil.copy2(src, dst)


def clone_tree(src, dst):
    r = subprocess.run(["/bin/cp", "-c", "-R", str(src), str(dst)], capture_output=True)
    if r.returncode:
        shutil.rmtree(dst, ignore_errors=True)
        subprocess.run(["/bin/cp", "-R", str(src), str(dst)], check=True)


def tree_fingerprint(top):
    """目录里每个条目的类型、大小、修改时间、状态变更时间和 inode。沙箱里的进程改不了 ctime 和 inode，所以改过任何文件都会变。
    .cache 是打包缓存，不算（每次执行前由助手删掉）。"""
    h = hashlib.sha256()
    count, stack = 0, [(str(top), "")]
    while stack:
        folder, rel = stack.pop()
        rows = []
        with os.scandir(folder) as it:
            for e in it:
                name = rel + e.name
                if name == ".cache":
                    continue
                st = e.stat(follow_symlinks=False)
                if stat.S_ISDIR(st.st_mode):
                    rows.append(f"{name}\0d")
                    stack.append((e.path, name + "/"))
                elif stat.S_ISLNK(st.st_mode):
                    rows.append(f"{name}\0l\0{os.readlink(e.path)}")
                else:
                    rows.append(f"{name}\0f\0{st.st_size}\0{st.st_mtime_ns}\0{st.st_ctime_ns}\0{st.st_ino}")
        count += len(rows)
        h.update("\n".join(sorted(rows)).encode("utf-8", "surrogateescape") + b"\n\n" + rel.encode("utf-8", "surrogateescape"))
    return f"{count}:{h.hexdigest()}"


# ---------- 队列：仓库里的目录 AI 能写，所以每次读写都不跟符号链接 ----------

class Queue:
    def __init__(self, root):
        self.root = Path(root)

    def _fd(self, sub=None, create=False):
        root_fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            for name in (QUEUE,) + ((sub,) if sub else ()):
                if create:
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(name, 0o755, dir_fd=root_fd)
                fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=root_fd)
                os.close(root_fd)
                root_fd = fd
            return root_fd
        except BaseException:
            os.close(root_fd)
            raise

    def setup(self):
        os.close(self._fd(create=True))
        for sub in SUBDIRS:
            os.close(self._fd(sub, create=True))

    def write(self, sub, name, data):
        fd = self._fd(sub)
        try:
            tmp = f".{name}.{os.getpid()}.tmp"
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp, dir_fd=fd)
            out = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=fd)
            with os.fdopen(out, "wb") as f:
                f.write(data)
            os.rename(tmp, name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            os.close(fd)

    def write_json(self, sub, name, obj):
        self.write(sub, name, (json.dumps(obj, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))

    def open_log(self, name):
        fd = self._fd("logs")
        try:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(name, dir_fd=fd)
            return os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_APPEND, 0o644, dir_fd=fd)
        finally:
            os.close(fd)

    def names(self, sub):
        fd = self._fd(sub)
        try:
            return sorted(os.listdir(fd))
        finally:
            os.close(fd)

    def read(self, sub, name):
        """只读普通文件，限大小。返回 (bytes, mtime)。"""
        fd = self._fd(sub)
        try:
            f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        finally:
            os.close(fd)
        try:
            st = os.fstat(f)
            if not stat.S_ISREG(st.st_mode) or st.st_size > REQUEST_MAX_BYTES:
                raise Reject("请求文件不是普通文件或太大")
            return os.read(f, REQUEST_MAX_BYTES + 1), st.st_mtime
        finally:
            os.close(f)

    def remove(self, sub, name):
        fd = self._fd(sub)
        try:
            with contextlib.suppress(FileNotFoundError, IsADirectoryError, PermissionError):
                os.unlink(name, dir_fd=fd)
        finally:
            os.close(fd)

    def exists(self, sub, name):
        fd = self._fd(sub)
        try:
            os.stat(name, dir_fd=fd, follow_symlinks=False)
            return True
        except FileNotFoundError:
            return False
        finally:
            os.close(fd)

    def move(self, src, dst, name):
        a, b = self._fd(src), self._fd(dst)
        try:
            os.rename(name, name, src_dir_fd=a, dst_dir_fd=b)
        finally:
            os.close(a)
            os.close(b)

    def prune(self, sub, days):
        fd = self._fd(sub)
        try:
            limit = time.time() - days * 86400
            for name in os.listdir(fd):
                with contextlib.suppress(OSError):
                    if os.stat(name, dir_fd=fd, follow_symlinks=False).st_mtime < limit:
                        os.unlink(name, dir_fd=fd)
        finally:
            os.close(fd)


# ---------- 请求校验 ----------

def want_int(lo, hi):
    def check(v, name):
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise Reject(f"{name} 要是 {lo}–{hi} 的整数")
        return v
    return check


def want_num(lo, hi):
    def check(v, name):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise Reject(f"{name} 要是 {lo}–{hi} 的数字")
        return v
    return check


def want_bool(v, name):
    if not isinstance(v, bool):
        raise Reject(f"{name} 要是 true 或 false")
    return v


def want_re(pattern, what):
    def check(v, name):
        if not isinstance(v, str) or not pattern.match(v):
            raise Reject(f"{name} 不合规：{what}")
        return v
    return check


def want_specs(right, what):
    def check(v, name):
        if not isinstance(v, list) or not 1 <= len(v) <= 12:
            raise Reject(f"{name} 要是 1–12 个「Composition id:{what}」")
        out = []
        for item in v:
            if not isinstance(item, str) or item.count(":") != 1:
                raise Reject(f"{name} 每项写成「Composition id:{what}」")
            comp, tail = item.split(":")
            if not COMP_RE.match(comp) or not right.match(tail):
                raise Reject(f"{name} 里的「{item[:60]}」不合规（id 只能有字母、数字、汉字和 -；{what}不能有路径符号）")
            out.append(item)
        return out
    return check


def want_rel(v, name):
    """工程内的相对路径：不能有 ..、绝对路径、隐藏文件。"""
    if not isinstance(v, str) or not v or v.startswith("/") or len(v) > 300:
        raise Reject(f"{name} 要是工程内的相对路径")
    if any(not REL_PART_RE.match(p) for p in v.split("/")):
        raise Reject(f"{name} 路径不合规（不能有 ..、隐藏文件或特殊字符）：{v[:80]}")
    return v


def want_path(v, name):
    if not isinstance(v, str) or not v or "\x00" in v or len(v) > 1000:
        raise Reject(f"{name} 要是路径")
    return v


def want_secs(v, name):
    if not isinstance(v, list) or not 1 <= len(v) <= 400:
        raise Reject(f"{name} 要是 1–400 个秒数")
    return [want_num(0, 36000)(x, name) for x in v]


def want_range(v, name):
    if not isinstance(v, list) or len(v) != 3:
        raise Reject(f"{name} 要是 [起, 止, 步长]")
    a, b, s = (want_num(0, 36000)(x, name) for x in v)
    if s < 0.1 or b < a or (b - a) / s > 2000:
        raise Reject(f"{name} 步长至少 0.1，止不小于起，最多 2000 帧")
    return [a, b, s]


SCHEMA = {
    "install": {},
    "studio-start": {"poll": want_bool},
    "studio-stop": {},
    "studio-list": {},
    "still": {"comp": want_re(COMP_RE, "只能有字母、数字、汉字和 -"), "frame": want_int(0, 10_000_000), "out": want_rel, "scale": want_num(0.05, 2)},
    "review": {"specs": want_specs(CLIP_RE, "c1")},
    "qa": {"range": want_range, "secs": want_secs, "comp": want_re(COMP_RE, "只能有字母、数字、汉字和 -")},
    "export": {"out_dir": want_path, "specs": want_specs(FILE_RE, "文件名"), "conc": want_int(1, 16), "frame_timeout_ms": want_int(10_000, 900_000), "jpeg_quality": want_int(50, 100)},
    "render-chunks": {"concurrency": want_int(1, 16)},
    "matte": {"clip": want_re(CLIP_RE, "写 c1、c2…"), "windows": want_bool},
    "pip-adopt": {},
    "cover-seg": {"image": want_rel, "mask": want_rel},
    "to-sdr": {"input": want_path, "out": want_rel, "start": want_num(0, 86400), "duration": want_num(0.1, 86400)},
    "gate-package": {},
    "round-begin": {"final": want_bool},
}
REQUIRED = {"still": ("comp", "frame"), "review": ("specs",), "export": ("out_dir", "specs"), "matte": ("clip",), "cover-seg": ("image", "mask"),
            "to-sdr": ("input", "out")}
NO_PROJECT = {"studio-list"}
STYLE_ONLY = {"review": BEHIND, "export": BEHIND, "matte": BEHIND, "cover-seg": BEHIND, "qa": PIP, "render-chunks": PIP, "pip-adopt": PIP}
NEEDS_MODULES = {"studio-start", "still", "review", "qa", "export", "render-chunks", "gate-package", "round-begin"}


def parse_request(raw):
    """JSON → (id, action, project 字符串, args, timeout)。字段多一个少一个都拒绝。"""
    try:
        req = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise Reject("请求不是合法的 UTF-8 JSON")
    if not isinstance(req, dict):
        raise Reject("请求要是 JSON 对象")
    extra = set(req) - {"v", "id", "action", "project", "args", "timeout"}
    if extra:
        raise Reject(f"请求里有不认识的字段：{sorted(extra)[:5]}")
    if req.get("v") != 1:
        raise Reject("请求版本 v 要是 1")
    if not isinstance(req.get("id"), str) or not ID_RE.match(req["id"]):
        raise Reject("请求 id 不合规")
    action = req.get("action")
    if not isinstance(action, str) or action not in SCHEMA:
        raise Reject(f"不在白名单里的动作：{str(action)[:40]}。允许的：{' '.join(SCHEMA)}")
    args = req.get("args", {})
    if not isinstance(args, dict):
        raise Reject("args 要是对象")
    unknown = set(args) - set(SCHEMA[action])
    if unknown:
        raise Reject(f"{action} 不接受这些参数：{sorted(unknown)[:5]}")
    missing = [k for k in REQUIRED.get(action, ()) if k not in args]
    if missing:
        raise Reject(f"{action} 缺参数：{missing}")
    clean = {k: SCHEMA[action][k](v, k) for k, v in args.items()}
    if action == "qa" and ("range" in clean) == ("secs" in clean):
        raise Reject("qa 要给 range 或 secs 其中一个")
    project = req.get("project")
    if action in NO_PROJECT:
        if project is not None:
            raise Reject(f"{action} 不带工程")
    elif not isinstance(project, str) or not PROJECT_RE.match(project):
        raise Reject("project 要写成 projects/<工程名>，只能是 projects/ 下面一层的目录")
    timeout = want_int(1, TIMEOUT_MAX)(req.get("timeout", DEFAULT_TIMEOUT[action]), "timeout")
    return req["id"], action, project, clean, timeout


# ---------- 助手 ----------

class Helper:
    def __init__(self, root=ROOT, state=None, allow_output=(), seed=None, auto_install=True, out=sys.stdout, trust_worktree=False):
        self.root = Path(root).resolve()
        self.state = Path(state or os.environ.get("RENDER_HELPER_HOME") or Path.home() / ".render-helper").expanduser().resolve()
        if inside(self.state, self.root):
            raise SystemExit(f"❌ 状态目录不能放在仓库里（AI 能改）：{self.state}")
        self.kit = self.state / "kits" / hashlib.sha256(str(self.root).encode("utf-8")).hexdigest()[:12]
        self.home = self.kit / "home"
        self.tmp = self.kit / "tmp"
        self.marks = self.kit / "modules"
        self.allow_output = [Path(p).expanduser().resolve() for p in allow_output]
        self.seed = Path(seed).expanduser().resolve() if seed else None
        self.auto_install = auto_install
        self.trust_worktree = trust_worktree
        self.out = out
        self.queue = Queue(self.root)
        self.snap = None
        self.commit = None
        self.manifest = {}
        self.stat_cache = {}
        self.store = None
        self.py = sys.executable        # start() 里换成助手自己的环境
        self.pyenv = None
        self.studios = {}
        self.current = None
        self.child = None
        self.stopping = False
        self.real_home = Path.home()
        self.userbase = site.getuserbase()
        self._gate = None
        self._lock = None

    def say(self, text):
        print(f"[{now()}] {text}", file=self.out, flush=True)

    # ----- 环境 -----

    def tool_path(self):
        dirs = [str(Path(self.py).parent)]
        for tool in ("node", "pnpm", "ffmpeg", "ffprobe", "swift", "git"):
            found = shutil.which(tool)
            if found:
                dirs.append(str(Path(found).parent))
        dirs += ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
        return ":".join(dict.fromkeys(dirs))

    def base_env(self, tmp):
        """子进程的全部环境变量：不继承使用者终端里的任何东西（令牌、代理、SSH 等都不带）。"""
        preload = str(self.snap / PRELOAD_REL).replace("\\", "\\\\").replace('"', '\\"')
        return {
            "PATH": self.tool_path(), "HOME": str(self.home), "TMPDIR": str(tmp), "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8",
            "SHELL": "/bin/zsh", "USER": os.environ.get("USER", "user"), "LOGNAME": os.environ.get("LOGNAME", os.environ.get("USER", "user")),
            "PYTHONUSERBASE": self.userbase, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8",
            "RENDER_HELPER": "1",       # 工具脚本看到它就不转去仓库里的 .venv（tools/kit_python.py）
            "NODE_OPTIONS": f'--require="{preload}"',
            "npm_config_offline": "true", "npm_config_update_notifier": "false", "npm_config_fund": "false", "npm_config_audit": "false",
        }

    # ----- 启动：快照、依赖仓 -----

    def git(self, *args, binary=False, check=True):
        env = {"PATH": self.tool_path(), "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null", "LC_ALL": "C", "GIT_OPTIONAL_LOCKS": "0"}
        r = subprocess.run(["git", "-C", str(self.root), "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *args],
                           capture_output=True, env=env, timeout=120)
        if r.returncode:
            if not check:
                return None
            raise SystemExit(f"❌ git {' '.join(args[:2])} 失败：{r.stderr.decode('utf-8', 'replace').strip()[:200]}")
        return r.stdout if binary else r.stdout.decode("utf-8")

    def snapshot_worktree(self):
        """不是 git 仓库时（--trust-worktree）：以启动这一刻的文件为准。使用者自己担保这一刻的工具没被改过。"""
        building = self.kit / f".building-{os.getpid()}"
        shutil.rmtree(building, ignore_errors=True)
        manifest, digest = {}, hashlib.sha256()
        for tree in SNAP_TREES:
            for folder, dirs, files in os.walk(self.root / tree, followlinks=False):
                dirs[:] = sorted(d for d in dirs if d not in ("node_modules", "out", "__pycache__", ".git") and not os.path.islink(os.path.join(folder, d)))
                for name in sorted(files):
                    src = Path(folder) / name
                    rel = str(src.relative_to(self.root))
                    if src.is_symlink() or name == ".DS_Store" or rel.endswith("scripts/face/faces"):
                        continue
                    dst = building / rel
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    clone_file(src, dst)
                    manifest[rel] = sha256_file(dst)
                    digest.update(rel.encode("utf-8") + manifest[rel].encode())
        self.commit = "worktree-" + digest.hexdigest()[:12]
        return building, manifest

    def build_snapshot(self):
        """把 HEAD 提交里的 tools/ skills/ cases/ 导出成私有快照。之后只执行快照里的脚本。"""
        top = self.git("rev-parse", "--show-toplevel", check=False)
        restored = []
        if top is None or Path(top.strip()).resolve() != self.root:
            if not self.trust_worktree:
                raise SystemExit(f"❌ {self.root} 不是 git 仓库的根目录，助手要用提交版本核对工具。\n"
                                 "   仓库是直接拷来的、没有 git 时，确认 tools/ skills/ cases/ 是你信任的版本后加 --trust-worktree 启动（以启动这一刻的文件为准）")
            building, manifest = self.snapshot_worktree()
            self.say("⚠️ 不是 git 仓库：工具快照以现在的文件为准")
        else:
            self.commit = self.git("rev-parse", "HEAD").strip()
            building = self.kit / f".building-{os.getpid()}"
            shutil.rmtree(building, ignore_errors=True)
            manifest = {}
            for entry in self.git("ls-tree", "-r", "-z", "HEAD", "--", *SNAP_TREES, binary=True).split(b"\0"):
                if not entry:
                    continue
                meta, rel = entry.split(b"\t", 1)
                mode, kind, blob = meta.decode().split()
                rel = rel.decode("utf-8")
                if kind != "blob" or mode == "120000":
                    continue
                dst = building / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                src = self.root / rel
                ok = False
                if src.is_file() and not src.is_symlink():
                    clone_file(src, dst)
                    data = dst.read_bytes()
                    h = hashlib.new("sha1" if len(blob) == 40 else "sha256")
                    h.update(b"blob %d\0" % len(data) + data)
                    ok = h.hexdigest() == blob
                if not ok:
                    with contextlib.suppress(FileNotFoundError):
                        dst.unlink()
                    dst.write_bytes(self.git("cat-file", "blob", blob, binary=True))
                    restored.append(rel)
                os.chmod(dst, 0o755 if mode == "100755" else 0o644)
                manifest[rel] = sha256_file(dst)
        for old in self.kit.glob("snap-*"):
            shutil.rmtree(old, ignore_errors=True)
        snap = self.kit / f"snap-{self.commit[-12:] if self.commit.startswith('worktree-') else self.commit[:12]}"
        building.rename(snap)
        self.snap, self.manifest = snap, manifest
        self.say(f"工具快照：{self.commit[:21]}，{len(manifest)} 个文件 → {snap}")
        if restored:
            self.say(f"⚠️ 仓库里有 {len(restored)} 个文件和提交不一致（如 {restored[0]}）。快照用的是提交版本；仓库没恢复之前，所有请求都会被拒绝")

    def lock_info(self):
        raw = (self.snap / LOCK_REL).read_bytes()
        # A pnpm dependency tree and a Chrome executable are platform-specific.
        key = hashlib.sha256(raw).hexdigest()[:16]
        return f"pnpm-{sys.platform}-{os.uname().machine}-{key}", raw

    def template_deps(self):
        manifests = [json.loads((self.snap / pack / "assets/template/package.json").read_text(encoding="utf-8"))
                     for pack in PACK.values()]
        fields = ("dependencies", "devDependencies")
        versions = {f: manifests[0][f] for f in fields}
        if any(m.get(f) != versions[f] for m in manifests for f in fields):
            raise Reject("两个风格的依赖版本不同，请先更新公用 pnpm 锁文件")
        return versions

    @staticmethod
    def has_chrome(nm):
        folder = nm / ".remotion/chrome-headless-shell"
        return ((folder / "VERSION").is_file() and
                any(p.is_file() and os.access(p, os.X_OK) for p in folder.glob("*/*/chrome-headless-shell")))

    def pnpm_tree(self, directory, lock):
        nm = directory / "node_modules"
        try:
            if (nm.is_symlink() or not (nm / ".modules.yaml").is_file() or
                    (nm / ".pnpm/lock.yaml").read_bytes() != lock or
                    (directory / "pnpm-lock.yaml").read_bytes() != lock or
                    not (directory / REMOTION_CLI).is_file() or not (nm / ".bin/tsc").is_file()):
                return False
            for group in self.template_deps().values():
                for name, version in group.items():
                    if json.loads((nm / name / "package.json").read_text(encoding="utf-8"))["version"] != version:
                        return False
            return True
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def store_ready(self):
        if not self.store or not (self.store / ".ok").is_file():
            return False
        key, lock = self.lock_info()
        return self.store.name == key and self.pnpm_tree(self.store, lock) and self.has_chrome(self.store / "node_modules")

    def reuse_chrome(self, staging):
        """Only copy a browser from an initialized private store of this exact Remotion version."""
        version = self.template_deps()["dependencies"]["remotion"]
        for ready in sorted(self.store.parent.glob("*/.ok")):
            prev = ready.parent / "node_modules"
            if (prev.parent.is_symlink() or prev.is_symlink() or (prev / ".remotion").is_symlink()
                    or not self.has_chrome(prev)):
                continue
            try:
                if json.loads((prev / "remotion/package.json").read_text())["version"] != version:
                    continue
            except (OSError, ValueError, KeyError, TypeError):
                continue
            clone_tree(prev / ".remotion", staging / "node_modules/.remotion")
            self.say("复用同版本 Remotion 的 Chrome，随后核对浏览器版本")
            break

    def prepare_store(self, log=None):
        """助手和原生工程共用一套版本固定的依赖。只在隔离目录中运行 pnpm。"""
        key, lock = self.lock_info()
        self.store = self.state / "store" / key
        if self.store_ready():
            return True
        if not self.auto_install and not self.seed:
            return False
        self.store.parent.mkdir(parents=True, exist_ok=True)
        with (self.store.parent / (key + ".lock")).open("a") as mutex:
            fcntl.flock(mutex, fcntl.LOCK_EX)
            if self.store_ready():
                return True
            if os.path.lexists(self.store):
                raise Reject(f"依赖仓不完整，已保留原目录，请检查 {self.store}")
            with tempfile.TemporaryDirectory(prefix=".pnpm-", dir=self.store.parent) as scratch:
                work = Path(scratch)
                staging = work / "bundle"
                staging.mkdir()
                if not self.stage_store(staging, lock, log):
                    return False
                (staging / ".ok").write_text(json.dumps({"lock": key, "seed": str(self.seed) if self.seed else None,
                                                         "at": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
                staging.rename(self.store)
        self.say(f"pnpm 依赖仓就绪：{self.store}")
        return True

    def stage_store(self, staging, lock, log):
        package = {"name": "render-helper-store", "version": "1.0.0", "private": True, **self.template_deps()}
        (staging / "package.json").write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
        (staging / "pnpm-lock.yaml").write_bytes(lock)
        env = self.base_env(staging.parent)
        env.pop("NODE_OPTIONS")
        env["HOME"] = str(staging.parent)
        env["npm_config_offline"] = "false"
        env["CI"] = "true"
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy", "ALL_PROXY", "all_proxy"):
            value = os.environ.get(name, "")
            if value and "@" not in value:
                env[name] = value
        opts = dict(cwd=staging, env=env, stdin=subprocess.DEVNULL, stdout=log,
                    stderr=subprocess.STDOUT if log is not None else None, timeout=1700)
        if self.seed:
            problem = self.seed_problem(lock)
            if problem:
                raise Reject(f"--seed 不能用：{problem}")
            self.say(f"从可信 pnpm 工程复用依赖和浏览器：{self.seed}")
            clone_tree(self.seed, staging / "node_modules")
            shutil.rmtree(staging / "node_modules/.cache", ignore_errors=True)
        else:
            pnpm = shutil.which("pnpm", path=env["PATH"])
            if not pnpm:
                raise Reject("请先安装 pnpm 10。缺失时暂停，不使用其他包管理器")
            # Explicit user store: HOME points at a disposable directory; never create a project-local store.
            shared = self.real_home / ("Library/pnpm/store" if sys.platform == "darwin" else ".local/share/pnpm/store")
            self.say(f"pnpm 按锁文件安装，优先复用 {shared}")
            command = [pnpm, "install", "--frozen-lockfile", "--ignore-scripts", "--ignore-pnpmfile", "--ignore-workspace",
                       "--prefer-offline", "--store-dir", str(shared), "--config.node-linker=hoisted",
                       "--package-import-method=clone-or-copy"]
            result = subprocess.run(command, **opts)
            if result.returncode:
                self.say(f"❌ pnpm 安装失败（退出码 {result.returncode}）")
                return False
        if not self.pnpm_tree(staging, lock):
            self.say("❌ pnpm 安装结果与固定依赖不一致")
            return False
        if not self.seed:
            self.reuse_chrome(staging)
            # Remotion checks its own browser version before deciding whether any download is required.
            if subprocess.run(["node", REMOTION_CLI, "browser", "ensure"], **opts).returncode:
                self.say("❌ Remotion 浏览器准备失败")
                return False
        return self.has_chrome(staging / "node_modules")

    def prepare_python(self, log=None):
        """子进程用的 Python：仓库外的解释器建一个环境，装 PY_DEPS，放在状态目录里。仓库里的 .venv 不用（AI 能改）。"""
        problem = python_problem(self.root)
        if problem:
            raise SystemExit(f"❌ {problem}。在普通终端里用仓库外的 Python {PY_MIN[0]}.{PY_MIN[1]}+ 启动助手")
        self.py, self.pyenv = sys.executable, None
        key = hashlib.sha256(json.dumps([PY_DEPS, list(sys.version_info[:3]), sys.executable]).encode("utf-8")).hexdigest()[:12]
        target = self.state / "python" / key
        python = target / "bin/python"
        if not ((target / ".ok").is_file() and python_info(python)):
            if not self.auto_install:
                return False
            shutil.rmtree(target, ignore_errors=True)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.tmp / "python"
            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            env = {k: v for k, v in self.base_env(tmp).items() if k != "NODE_OPTIONS" and not k.startswith("npm_")}
            env.update(PIP_DISABLE_PIP_VERSION_CHECK="1", PIP_NO_INPUT="1")
            for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy", "ALL_PROXY", "all_proxy", "PIP_INDEX_URL"):
                value = os.environ.get(name, "")
                if value and "@" not in value:      # 带账号密码的不传
                    env[name] = value
            err = subprocess.STDOUT if log is not None else None
            steps = [[sys.executable, "-I", "-m", "venv", str(target)]]
            if PY_DEPS:
                # 只装现成的 wheel，不执行源码包里的安装脚本
                steps.append([str(python), "-I", "-m", "pip", "install", "--quiet", "--only-binary=:all:", *PY_DEPS])
            self.say(f"Python 环境：用 {sys.executable} 建在 {target}，装 {'、'.join(PY_DEPS) or '（无）'}（第一次要联网）")
            try:
                for argv in steps:
                    r = subprocess.run(argv, cwd=tmp, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=err, timeout=1700)
                    if r.returncode:
                        self.say(f"❌ {' '.join(argv[2:5])} 失败（退出码 {r.returncode}）")
                        shutil.rmtree(target, ignore_errors=True)
                        return False
                (target / ".ok").write_text(json.dumps({"deps": PY_DEPS, "base": sys.executable, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        self.py, self.pyenv = str(python), target
        self.say(f"Python 环境就绪：{target}")
        return True

    def seed_problem(self, lock):
        if self.seed.name != "node_modules" or not self.seed.is_dir() or self.seed.is_symlink():
            return "要指向一个真实的 node_modules 目录"
        if not self.pnpm_tree(self.seed.parent, lock) or not self.has_chrome(self.seed):
            return "需要由本版 pnpm 锁文件生成且已备好浏览器的依赖目录"
        for directory, names, files in os.walk(self.seed):
            for name in names + files:
                item = Path(directory) / name
                if item.is_symlink() and not inside(item.resolve(), self.seed):
                    return "依赖中有指向工程外的链接"
        return None

    def direct_install(self, project):
        """一次性原生安装。工程只提供可比对的数据，不能指定脚本、安装源或依赖版本。"""
        pdir = Path(project).expanduser().resolve(strict=True)
        if not pdir.is_dir() or inside(self.state, pdir) or inside(pdir, self.state):
            raise Reject("指定的目录不是独立工程")
        self.snap = self.root
        self.modules_install_checks(pdir)
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        for d in (self.marks, self.home):
            d.mkdir(parents=True, exist_ok=True)
        result, _, details = self.do_install(pdir, None)
        if result != "done":
            raise Reject(details["reason"])

    def modules_install_checks(self, pdir):
        pkg = pdir / "package.json"
        if pkg.is_symlink() or not pkg.is_file():
            raise Reject("缺少工程 package.json")
        data = json.loads(pkg.read_text(encoding="utf-8"))
        allowed = {"name", "version", "description", "repository", "license", "private", "scripts", "sideEffects",
                   "dependencies", "devDependencies"}
        if not isinstance(data, dict) or set(data) - allowed or any(data.get(k) != v for k, v in self.template_deps().items()):
            raise Reject("工程依赖与口播模板不同，未安装或改写任何依赖")
        problem = self.project_lock_problem(pdir)
        if problem:
            raise Reject(problem)

    def project_lock_problem(self, pdir):
        for rel in FOREIGN_LOCKS + (".pnpmfile.cjs", "pnpm-workspace.yaml", ".npmrc"):
            if os.path.lexists(pdir / rel):
                return f"工程内存在 {rel}。已保留原文件，请在干净的模板工程中安装"
        lock = pdir / "pnpm-lock.yaml"
        if os.path.lexists(lock) and (lock.is_symlink() or not lock.is_file() or lock.read_bytes() != self.lock_info()[1]):
            return "工程 pnpm 锁文件和模板不一致，已保留，请先核对"
        return None

    def start(self):
        for d in (self.kit, self.home, self.tmp, self.marks):
            d.mkdir(parents=True, exist_ok=True)
        os.chmod(self.state, 0o700)
        self._lock = open(self.kit / "lock", "w")
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("❌ 这个仓库已经有一个渲染助手在运行")
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp.mkdir(parents=True)
        self.build_snapshot()
        if not self.prepare_store():
            self.say("⚠️ 依赖仓还没装。渲染类请求会被拒绝；去掉 --no-install 重新启动，或用 --seed 指向一个可信的 node_modules")
        if not self.prepare_python():
            self.say(f"⚠️ 助手自己的 Python 环境还没装（{'、'.join(PY_DEPS)}）。先用 {sys.executable} 和它已有的包顶着，缺包时闸门、抠像检查、字体子集会失败；"
                     "去掉 --no-install 联网重启一次即可")
        self.queue.setup()
        for sub in ("results", "logs", "cancel"):
            self.queue.prune(sub, KEEP_DAYS)
        for name in self.queue.names("running"):
            job_id = name[:-5] if name.endswith(".json") else name
            if ID_RE.match(job_id):
                self.result(job_id, None, None, "lost", EXIT_LOST, "助手上次退出时这个任务还在跑，已丢弃，请重新提交")
            self.queue.remove("running", name)

    # ----- 完整性 -----

    def kit_problem(self):
        """仓库里的工具、脚本、模板、案例必须和快照（启动时的 HEAD）逐字节一致。"""
        bad = []
        for rel, digest in self.manifest.items():
            p = self.root / rel
            try:
                st = os.lstat(p)
            except OSError:
                bad.append(rel)
                continue
            if not stat.S_ISREG(st.st_mode):
                bad.append(rel)
                continue
            key = (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
            cached = self.stat_cache.get(rel)
            if not cached or cached[0] != key:
                cached = (key, sha256_file(p))
                self.stat_cache[rel] = cached
            if cached[1] != digest:
                bad.append(rel)
            if len(bad) >= 5:
                break
        if not bad:
            return None
        return (f"仓库里的工具和助手启动时的版本 {self.commit[:21]} 不一致：{'、'.join(bad)}。"
                f"恢复这些文件（git checkout -- {' '.join(bad)}）；如果是有意更新了工具包，请使用者提交后重启助手")

    def project_dir(self, project):
        name = PROJECT_RE.match(project).group(1)
        base = self.root / "projects"
        for p in (base, base / name):
            try:
                st = os.lstat(p)
            except OSError:
                raise Reject(f"工程不存在：{project}")
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
                raise Reject(f"{p.relative_to(self.root)} 不能是符号链接，必须是真实目录")
        real = Path(os.path.realpath(base / name))
        if real != base / name:
            raise Reject(f"工程路径解析后不在 projects/ 里：{project}")
        return real

    def style_of(self, pdir):
        return PIP if (pdir / "src/pipkit.tsx").is_file() else BEHIND

    def scan_symlinks(self, pdir):
        """工程里的符号链接只能指向工程内，防止脚本把文件写到或删到工程外面。node_modules 另外核对。"""
        for folder, dirs, files in os.walk(pdir, followlinks=False):
            if folder == str(pdir):
                dirs[:] = [d for d in dirs if d not in ("node_modules", ".git")]
            for name in dirs + files:
                p = os.path.join(folder, name)
                if os.path.islink(p) and not inside(os.path.realpath(p), pdir):
                    raise Reject(f"工程里有指向外面的符号链接：{os.path.relpath(p, pdir)}。换成真实文件（复制或硬链接）后重试")

    def mark_file(self, pdir):
        return self.marks / (hashlib.sha256(os.fsencode(pdir)).hexdigest()[:24] + ".txt")

    def modules_problem(self, pdir):
        if inside(pdir, self.root):
            fix = f"请为干净工程运行 python3 tools/render_request.py install {pdir.relative_to(self.root)}"
        else:
            fix = f"请为干净工程运行 python3 tools/render_helper.py --install-project {pdir}"
        if not self.store_ready():
            return "助手的依赖仓还没装好。请使用者重启助手：python3 tools/render_helper.py（不要加 --no-install）"
        nm = pdir / "node_modules"
        if os.path.islink(nm) or not nm.is_dir():
            return f"工程没有助手装的 node_modules。{fix}"
        shutil.rmtree(nm / ".cache", ignore_errors=True)
        try:
            want = self.mark_file(pdir).read_text(encoding="utf-8").strip()
        except OSError:
            return f"工程的 node_modules 不是助手装的（沙箱里装的依赖不可信）。{fix}"
        if self.lock_info()[0] + ":" + tree_fingerprint(nm) != want:
            return f"工程的 node_modules 在助手安装之后被改过。{fix}"
        return None

    def project_problem(self, pdir, style, need_modules):
        template = self.snap / PACK[style] / "assets/template"
        for rel in PINNED[style]:
            p = pdir / rel
            if not p.is_file() or sha256_file(p) != sha256_file(template / rel):
                return f"{rel} 和风格模板不一致（或不存在）。恢复：cp {PACK[style]}/assets/template/{rel} {pdir.relative_to(self.root)}/{rel}"
        if os.path.lexists(pdir / ".env"):
            return "工程目录内存在 .env，请使用干净的模板工程"
        if any(pdir.glob(".env.*")) or any(pdir.glob("remotion.config.*js")):
            return "工程里不能有 .env.* 或 remotion.config.js/mjs/cjs，删掉后重试"
        issue = self.project_lock_problem(pdir)
        if issue:
            return issue
        if need_modules and not (pdir / "pnpm-lock.yaml").is_file():
            return "工程缺少固定的 pnpm 锁文件"
        return self.modules_problem(pdir) if need_modules else None

    # ----- 闸门：必须先通过粗剪及包装选择，验收同意后才能导出 -----

    def gate_module(self):
        if self._gate is None:
            spec = importlib.util.spec_from_file_location("render_helper_gate", self.snap / "tools/gate.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self._gate = module
        return self._gate

    def export_problem(self, pdir):
        gate = self.gate_module()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            g = gate.Gate(pdir, "export")
            _, stamps = gate.check_chain(g)
            if stamps is not None:
                gate.check_delivery(g, stamps)
        if not g.failed:
            return None
        return "导出前须通过当前版本的精剪验收并同意高清交付：\n" + buf.getvalue().strip()

    # ----- 动作 → 命令行 -----

    def out_dir(self, pdir, raw):
        p = Path(raw).expanduser()
        if not p.is_absolute():
            p = self.root / p
        real = Path(os.path.realpath(p))
        if inside(real, pdir) and not inside(real, pdir / "node_modules"):
            return real
        if any(inside(real, a) for a in self.allow_output):
            return real
        allowed = "、".join(str(a) for a in self.allow_output) or "无"
        raise Reject(f"输出目录只能在工程里，或使用者启动助手时用 --allow-output 允许的目录里（现在允许：{allowed}）。"
                     f"要导到 {real}，请使用者重启助手并加上 --allow-output {real}")

    def plan(self, action, pdir, style, args):
        """返回 (argv, cwd, 额外环境变量)。命令行只在这里拼。"""
        snap, py, zsh = self.snap, self.py, "/bin/zsh"
        remotion = ["node", str(pdir / REMOTION_CLI)]
        behind, pip = snap / PACK[BEHIND] / "scripts", snap / PACK[PIP]
        if action == "still":
            out = args.get("out", f"out/stills/{args['comp']}-{args['frame']}.png")
            if not out.startswith(("out/", "_work/")) or not out.lower().endswith((".png", ".jpg", ".jpeg")):
                raise Reject("still 的 out 要在工程的 out/ 或 _work/ 下，扩展名 png 或 jpg")
            (pdir / out).parent.mkdir(parents=True, exist_ok=True)
            argv = [*remotion, "still", "src/index.ts", args["comp"], out, f"--frame={args['frame']}", f"--scale={args.get('scale', 1)}"]
            if not out.lower().endswith(".png"):
                argv.append("--image-format=jpeg")
            return argv, pdir, {}
        if action == "review":
            return [zsh, str(behind / "review.sh"), str(pdir), *args["specs"]], pdir, {}
        if action == "qa":
            # qa.mjs 要在工程目录里才找得到依赖；上面刚核对过它和模板逐字节一致
            tail = ["range", *(f"{x:g}" for x in args["range"])] if "range" in args else [f"{x:g}" for x in args["secs"]]
            return ["node", str(pdir / "qa.mjs"), *tail], pdir, ({"COMP": args["comp"]} if "comp" in args else {})
        if action == "export":
            env = {}
            if "conc" in args:
                env["CONC"] = str(args["conc"])
            if "frame_timeout_ms" in args:
                env["TIMEOUT"] = str(args["frame_timeout_ms"])
            if "jpeg_quality" in args:
                env["JPGQ"] = str(args["jpeg_quality"])
            return [zsh, str(behind / "export.sh"), str(pdir), str(self.out_dir(pdir, args["out_dir"])), *args["specs"]], pdir, env
        if action == "render-chunks":
            # 脚本靠 $0 找工程目录：$0 给工程里的路径，实际执行的是快照里的那一份
            env = {"CONCURRENCY": str(args["concurrency"])} if "concurrency" in args else {}
            return [zsh, "-c", 'setopt no_function_argzero; source "$1"', str(pdir / "render_chunks.sh"), str(pip / "assets/template/render_chunks.sh")], pdir, env
        if action == "matte":
            if not (pdir / f"public/aroll_{args['clip']}.mp4").is_file():
                raise Reject(f"没有 public/aroll_{args['clip']}.mp4")
            if args.get("windows"):
                return [py, str(behind / "person_windows.py"), str(pdir), args["clip"]], pdir, {}
            return [zsh, str(behind / "person.sh"), str(pdir), args["clip"]], pdir, {}
        if action == "pip-adopt":
            return [zsh, str(pip / "scripts/new_project.sh"), str(pdir), "--adopt"], pdir, {"PIP_BOARD_ASSETS": str(pip / "assets")}
        if action == "cover-seg":
            image, mask = args["image"], args["mask"]
            if not image.startswith("_work/") or not mask.startswith("_work/") or not mask.lower().endswith(".png") or not image.lower().endswith((".png", ".jpg", ".jpeg")):
                raise Reject("cover-seg 的图片和遮罩都要在工程的 _work/ 下，遮罩用 png")
            if not (pdir / image).is_file():
                raise Reject(f"没有 {image}")
            (pdir / mask).parent.mkdir(parents=True, exist_ok=True)
            return ["swift", str(behind / "cover/seg_still.swift"), str(pdir / image), str(pdir / mask)], pdir, {}
        if action == "to-sdr":
            source, out = args["input"], args["out"]
            if not source.startswith("/") or not os.path.isfile(source) or os.path.getsize(source) == 0:
                raise Reject("to-sdr 的 input 要是一个存在的视频文件的绝对路径")
            if not out.startswith("_work/") or not out.lower().endswith(".mp4"):
                raise Reject("to-sdr 的 out 要在工程的 _work/ 下，扩展名 mp4")
            if ("start" in args) != ("duration" in args):
                raise Reject("to-sdr 的 start 和 duration 要一起给")
            (pdir / out).parent.mkdir(parents=True, exist_ok=True)
            trim = [f"{args['start']:g}", f"{args['duration']:g}"] if "start" in args else []
            return [zsh, str(snap / "skills/remotion-cut/scripts/to_sdr.sh"), os.path.realpath(source), str(pdir / out), *trim], pdir, {}
        if action == "gate-package":
            return [py, str(snap / "tools/gate.py"), str(pdir), "package"], self.root, {}
        if action == "round-begin":
            return [py, str(snap / "tools/gate.py"), "round", str(pdir), "begin"] + (["--final"] if args.get("final") else []), self.root, {}
        raise Reject(f"没有实现的动作：{action}")

    # ----- 执行 -----

    @staticmethod
    def process_tree(root):
        """root 现在的全部后代：{pid: 启动时间}。Remotion 起的 Chromium 自成进程组，父进程退出后就成了孤儿，要边跑边记。"""
        try:
            out = subprocess.run(["/bin/ps", "-axo", "pid=,ppid=,lstart="], capture_output=True, text=True, timeout=10).stdout
        except (OSError, subprocess.TimeoutExpired):
            return {}
        started, children = {}, {}
        for line in out.splitlines():
            parts = line.split(None, 2)
            if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
                pid, ppid = int(parts[0]), int(parts[1])
                started[pid] = parts[2]
                children.setdefault(ppid, []).append(pid)
        found, todo = {}, [root]
        while todo:
            for child in children.get(todo.pop(), ()):
                if child not in found:
                    found[child] = started[child]
                    todo.append(child)
        return found

    def kill_seen(self, seen):
        """结束记录过的后代里还活着的（按启动时间核对，防止 pid 被别的进程复用）。"""
        for sig in (signal.SIGTERM, signal.SIGKILL):
            if not seen:
                return
            try:
                out = subprocess.run(["/bin/ps", "-axo", "pid=,lstart="], capture_output=True, text=True, timeout=10).stdout
            except (OSError, subprocess.TimeoutExpired):
                return
            alive = dict(line.split(None, 1) for line in out.splitlines() if len(line.split(None, 1)) == 2)
            left = [pid for pid, when in seen.items() if alive.get(str(pid)) == when and pid != os.getpid()]
            if not left:
                return
            for pid in left:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, sig)
            time.sleep(1.0)

    def kill_group(self, proc, grace=5.0):
        try:
            pgid = os.getpgid(proc.pid)
        except ProcessLookupError:
            pgid = proc.pid
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(pgid, sig)
            except (ProcessLookupError, PermissionError):
                return
            end = time.time() + grace
            while time.time() < end:
                proc.poll()
                try:
                    os.killpg(pgid, 0)
                except (ProcessLookupError, PermissionError):
                    return
                time.sleep(0.1)

    def run(self, job_id, argv, cwd, env, timeout, log_fd):
        """跑一条命令：独立进程组，超时或取消就杀整组。返回 (状态, 退出码)。"""
        tmp = self.tmp / job_id
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        full = self.base_env(tmp)
        full.update(env)
        os.write(log_fd, ("$ " + " ".join(argv) + "\n").encode("utf-8"))
        proc = subprocess.Popen(argv, cwd=cwd, env=full, stdin=subprocess.DEVNULL, stdout=log_fd, stderr=subprocess.STDOUT, start_new_session=True)
        self.child = proc
        deadline = time.time() + timeout
        state = "done"
        seen, tick = {}, 0
        try:
            while proc.poll() is None:
                if self.stopping:
                    state = "canceled"
                elif time.time() > deadline:
                    state = "timeout"
                elif self.queue.exists("cancel", job_id):
                    state = "canceled"
                if state != "done":
                    break
                if tick % 3 == 0:
                    seen.update(self.process_tree(proc.pid))
                tick += 1
                time.sleep(0.2)
        finally:
            seen.update(self.process_tree(proc.pid))
            self.kill_group(proc)        # 正常结束也清一遍：Chromium 之类的子进程不留
            proc.wait()
            self.kill_seen(seen)
            self.child = None
            shutil.rmtree(tmp, ignore_errors=True)
            self.queue.remove("cancel", job_id)
        if state == "timeout":
            os.write(log_fd, f"\n[render-helper] 超过 {timeout} 秒，已结束整个进程组\n".encode("utf-8"))
            return state, EXIT_TIMEOUT
        if state == "canceled":
            os.write(log_fd, "\n[render-helper] 已取消\n".encode("utf-8"))
            return state, EXIT_CANCELED
        code = proc.returncode
        if code < 0:
            code = 128 - code
        return ("done" if code == 0 else "failed"), code

    def result(self, job_id, action, project, state, code, reason="", **extra):
        record = {"id": job_id, "action": action, "project": project, "state": state, "exit_code": code, "reason": reason,
                  "finished": time.strftime("%Y-%m-%dT%H:%M:%S"), **extra}
        self.queue.write_json("results", f"{job_id}.json", record)
        return record

    def reject(self, job_id, action, project, reason):
        log = self.queue.open_log(f"{job_id}.log")
        os.write(log, f"[render-helper] 拒绝：{reason}\n".encode("utf-8"))
        os.close(log)
        self.say(f"拒绝 {action or '?'} {project or ''}：{reason.splitlines()[0][:160]}")
        return self.result(job_id, action, project, "rejected", EXIT_REJECTED, reason)

    def handle(self, name):
        """处理 requests/ 里的一个文件。"""
        job_id = name[:-5]
        if not name.endswith(".json") or not ID_RE.match(job_id):
            self.queue.remove("requests", name)
            return None
        action = project = None
        try:
            raw, mtime = self.queue.read("requests", name)
            self.queue.move("requests", "running", name)
        except (OSError, Reject):
            self.queue.remove("requests", name)
            return self.reject(job_id, None, None, "请求文件读不了（不是普通文件、太大或已被移走）")
        try:
            got_id, action, project, args, timeout = parse_request(raw)
            if got_id != job_id:
                raise Reject("请求里的 id 和文件名不一致")
            if time.time() - mtime > REQUEST_MAX_AGE:
                raise Reject("请求放了超过 10 分钟，已作废，请重新提交")
            problem = self.kit_problem()
            if problem:
                raise Reject(problem)
            self.current = {"id": job_id, "action": action, "project": project, "since": time.time()}
            started = time.time()
            if action == "studio-list":
                return self.finish_quick(job_id, action, None, self.studio_list())
            pdir = self.project_dir(project)
            if action == "studio-stop":
                return self.finish_quick(job_id, action, project, self.studio_stop(project))
            self.scan_symlinks(pdir)
            style = self.style_of(pdir)
            # style_of 只识别当前依赖模板。中性工程共用依赖，不代表已选择简单包装。
            gate = self.gate_module()
            if gate.deferred(pdir) and (action in STYLE_ONLY or action in ("round-begin", "gate-package")):
                if gate.project_style(pdir) != style:
                    raise Reject("先确认当前粗剪并选择简单或高级口播包装，再使用包装工具")
                if action in ("matte", "pip-adopt", "review", "qa", "cover-seg"):
                    with contextlib.redirect_stdout(io.StringIO()):
                        _, stamps = gate.check_chain(gate.Gate(pdir, "package"))
                    if stamps is None:
                        raise Reject("粗剪记录已过期，请先核对本次 preview")
            if STYLE_ONLY.get(action, style) != style:
                raise Reject(f"{action} 只用于{'简单口播包装' if STYLE_ONLY[action] == BEHIND else '高级口播包装'}工程")
            problem = self.project_problem(pdir, style, action in NEEDS_MODULES)
            if problem:
                raise Reject(problem)
            planned = None if action in ("install", "studio-start") else self.plan(action, pdir, style, args)
            if action in ("export", "render-chunks"):
                problem = self.export_problem(pdir)
                if problem:
                    raise Reject(problem)
            log = self.queue.open_log(f"{job_id}.log")
            try:
                self.say(f"开始 {action} {project}（{job_id}）")
                if action == "install":
                    state, code, extra = self.do_install(pdir, log)
                elif action == "studio-start":
                    state, code, extra = self.studio_start(project, pdir, args, timeout, log)
                else:
                    argv, cwd, env = planned
                    state, code = self.run(job_id, argv, str(cwd), env, timeout, log)
                    extra = {}
            finally:
                os.close(log)
            self.say(f"结束 {action} {project}：{state}，退出码 {code}，{time.time() - started:.0f}s")
            return self.result(job_id, action, project, state, code, extra.pop("reason", ""), seconds=round(time.time() - started, 1), **extra)
        except Reject as e:
            return self.reject(job_id, action, project, str(e))
        except Exception as e:      # 助手自己出错也要给请求方一个结果，不能让它干等
            return self.reject(job_id, action, project, f"助手内部错误：{type(e).__name__}: {e}")
        finally:
            self.current = None
            self.queue.remove("running", name)

    def finish_quick(self, job_id, action, project, payload):
        log = self.queue.open_log(f"{job_id}.log")
        os.write(log, (json.dumps(payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        os.close(log)
        return self.result(job_id, action, project, "done", 0, **payload)

    def do_install(self, pdir, log):
        if self.project_running(pdir):
            raise Reject("这个工程的 Studio 还开着，先 studio-stop 再 install")
        self.modules_install_checks(pdir)
        nm = pdir / "node_modules"
        lock = pdir / "pnpm-lock.yaml"
        key, raw = self.lock_info()
        mark = self.mark_file(pdir)
        if os.path.lexists(nm):
            if (nm.is_symlink() or not nm.is_dir() or not lock.is_file() or not mark.is_file()
                    or mark.read_text().strip() != key + ":" + tree_fingerprint(nm)):
                raise Reject("已有其他版本或修改过的 node_modules，未覆盖。请保留原工程，另建干净的模板工程安装")
            text = "本工程依赖与锁文件均未改变，直接复用"
        else:
            if not self.store_ready() and not self.prepare_store(log):
                return "failed", 1, {"reason": "未能准备 pnpm 依赖和浏览器，请检查 pnpm、存储权限和网络，或指定同版可信 --seed"}
            if not lock.exists():
                with lock.open("xb") as handle:
                    handle.write(raw)
            with tempfile.TemporaryDirectory(prefix=".deps-", dir=pdir) as scratch:
                dest = Path(scratch) / "node_modules"
                clone_tree(self.store / "node_modules", dest)
                shutil.rmtree(dest / ".cache", ignore_errors=True)
                if os.path.lexists(nm):
                    raise Reject("安装过程中出现了新的 node_modules，未覆盖")
                dest.rename(nm)
            mark.write_text(key + ":" + tree_fingerprint(nm) + "\n", encoding="utf-8")
            text = f"已从 pnpm 依赖仓克隆依赖和浏览器：{self.store}"
        if log is None:
            self.say(text)
        else:
            os.write(log, (text + "\n").encode("utf-8"))
        return "done", 0, {}

    # ----- Studio -----

    def project_running(self, pdir):
        return f"projects/{pdir.name}" in self.studios

    def free_port(self):
        used = {s["port"] for s in self.studios.values()}
        for port in STUDIO_PORTS:
            if port in used:
                continue
            ok = True
            for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
                with socket.socket(family, socket.SOCK_STREAM) as s:
                    try:
                        s.bind((host, port))
                    except OSError:
                        ok = False
            if ok:
                return port
        raise Reject("3300–3399 没有空闲端口")

    def reap_studios(self):
        for project, s in list(self.studios.items()):
            if s["proc"].poll() is not None:
                self.say(f"Studio 已退出：{project}")
                self.studio_cleanup(project)

    def studio_cleanup(self, project):
        s = self.studios.pop(project, None)
        if s:
            seen = self.process_tree(s["proc"].pid)
            self.kill_group(s["proc"], grace=3.0)
            self.kill_seen(seen)
            with contextlib.suppress(OSError):
                os.close(s["log"])
            shutil.rmtree(s["tmp"], ignore_errors=True)

    def studio_list(self):
        self.reap_studios()
        return {"studios": {p: {"url": s["url"], "port": s["port"], "pid": s["proc"].pid} for p, s in self.studios.items()}}

    def studio_stop(self, project):
        self.reap_studios()
        had = project in self.studios
        self.studio_cleanup(project)
        if had:
            self.say(f"Studio 已停：{project}")
        return {"stopped": had}

    def studio_start(self, project, pdir, args, timeout, log):
        self.reap_studios()
        if project in self.studios:
            s = self.studios[project]
            os.write(log, f"Studio 已在运行：{s['url']}\n".encode("utf-8"))
            return "done", 0, {"url": s["url"], "port": s["port"], "reused": True}
        if len(self.studios) >= STUDIO_MAX:
            raise Reject(f"已经开了 {STUDIO_MAX} 个 Studio，先用 studio-stop 关掉不用的")
        port = self.free_port()
        tmp = self.tmp / f"studio-{port}"
        tmp.mkdir(parents=True, exist_ok=True)
        argv = ["node", str(pdir / REMOTION_CLI), "studio", "src/index.ts", f"--port={port}", "--no-open"]
        if args.get("poll"):
            argv.append("--webpack-poll=1000")
        os.write(log, ("$ " + " ".join(argv) + "\n").encode("utf-8"))
        keep = os.dup(log)
        proc = subprocess.Popen(argv, cwd=pdir, env=self.base_env(tmp), stdin=subprocess.DEVNULL, stdout=keep, stderr=subprocess.STDOUT, start_new_session=True)
        self.studios[project] = {"proc": proc, "port": port, "url": f"http://localhost:{port}", "tmp": tmp, "log": keep}
        deadline = time.time() + min(timeout, STUDIO_READY)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while time.time() < deadline and proc.poll() is None and not self.stopping:
            try:
                with opener.open(f"http://localhost:{port}/", timeout=3) as r:
                    if r.status == 200:
                        os.write(log, f"\n[render-helper] Studio 就绪：http://localhost:{port}（只监听本机）\n".encode("utf-8"))
                        return "done", 0, {"url": f"http://localhost:{port}", "port": port, "pid": proc.pid}
            except OSError:
                time.sleep(0.5)
        code = proc.poll()
        self.studio_cleanup(project)
        return "failed", (code if code else 1), {"reason": "Studio 没能在限定时间内就绪，看日志"}

    # ----- 主循环 -----

    def heartbeat(self):
        while not self.stopping:
            try:
                self.queue.write_json("", "heartbeat.json", {
                    "pid": os.getpid(), "time": time.time(), "commit": self.commit, "running": self.current,
                    "store": self.store_ready(), "store_path": str(self.store) if self.store_ready() else None,
                    "studios": {p: s["url"] for p, s in self.studios.items()}, "allow_output": [str(p) for p in self.allow_output]})
            except OSError as e:
                self.say(f"⚠️ 写心跳失败：{e}")
            time.sleep(HEARTBEAT_EVERY)

    def shutdown(self):
        self.stopping = True
        if self.child is not None:
            self.kill_group(self.child)
        for project in list(self.studios):
            self.studio_cleanup(project)
        with contextlib.suppress(OSError):
            self.queue.remove("", "heartbeat.json")

    def serve(self):
        self.start()
        threading.Thread(target=self.heartbeat, daemon=True).start()

        def stop(signum, frame):
            self.stopping = True
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, stop)
        self.say(f"渲染助手已启动（pid {os.getpid()}）。仓库 {self.root}；状态目录 {self.state}")
        self.say("沙箱里用 python3 tools/render_request.py <动作> projects/<工程> … 提交；Ctrl-C 结束")
        self.say("提醒：工程里的 TS/TSX 会在沙箱外执行，只对你信任的工程开着它")
        try:
            while not self.stopping:
                try:
                    names = self.queue.names("requests")
                except OSError as e:
                    self.say(f"⚠️ 队列目录读不了：{e}")
                    names = []
                for name in names:
                    if self.stopping:
                        break
                    if name.startswith("."):
                        continue
                    self.handle(name)
                self.reap_studios()
                time.sleep(0.4)
        finally:
            self.shutdown()
            self.say("渲染助手已退出")


def main():
    ap = argparse.ArgumentParser(description="渲染助手：在沙箱外执行白名单里的渲染命令")
    ap.add_argument("--install-project", metavar="目录", help="只为一个原生口播工程安装或复用 pnpm 依赖")
    ap.add_argument("--allow-output", action="append", default=[], metavar="目录", help="允许 export 把成片写到工程以外的这个目录，可多次")
    ap.add_argument("--seed", metavar="node_modules", help="不联网：从一个可信的、版本一致的 node_modules 克隆依赖仓")
    ap.add_argument("--state", metavar="目录", help="状态目录，默认 ~/.render-helper，必须在仓库外")
    ap.add_argument("--no-install", action="store_true", help="依赖仓不存在时不自动安装")
    ap.add_argument("--trust-worktree", action="store_true", help="仓库不是 git 仓库时：以启动这一刻的 tools/ skills/ cases/ 为准（你自己担保没被改过）")
    a = ap.parse_args()
    if a.install_project:
        try:
            Helper(ROOT, a.state, seed=a.seed, auto_install=not a.no_install).direct_install(a.install_project)
        except (Reject, OSError, ValueError, subprocess.SubprocessError) as exc:
            print(f"pnpm 依赖未就绪：{exc}", file=sys.stderr)
            return 1
        return 0
    use_outside_python()
    if sys.platform != "darwin":
        print("⚠️ 只在 macOS 上验证过")
    Helper(ROOT, a.state, a.allow_output, a.seed, not a.no_install, trust_worktree=a.trust_worktree).serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
