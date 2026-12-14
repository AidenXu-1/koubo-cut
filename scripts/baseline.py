#!/usr/bin/env python3
"""为包内的口播包装工具建立本地版本记录，供渲染助手比对。"""
import ctypes
import fcntl
import hashlib
import shutil
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "kits" / "behind-word-video-kit"
MANIFEST = ROOT / "scripts" / "behind-files.json"
MARKER = "koubo-cut-baseline-v1"

# Git 配置、属性、工作目录和已有索引都不从调用者的环境继承。
ENV = {
    "PATH": os.environ.get("PATH", os.defpath),
    "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_ATTR_NOSYSTEM": "1",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_AUTHOR_NAME": "Koubo Cut",
    "GIT_AUTHOR_EMAIL": "koubo-cut@localhost",
    "GIT_COMMITTER_NAME": "Koubo Cut",
    "GIT_COMMITTER_EMAIL": "koubo-cut@localhost",
}


def git(*args, repo=None, data=None, index=None):
    cmd = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false"]
    if repo is not None:
        cmd.extend(["--git-dir=" + str(repo), "--work-tree=" + str(KIT)])
    proc = subprocess.run([*cmd, *args], input=data, cwd=KIT,
                          env=ENV if index is None else dict(ENV, GIT_INDEX_FILE=str(index)),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if proc.returncode:
        raise ValueError("Git 未能完成 " + str(args[0]) + "，请检查本机 Git 和工具目录。")
    return proc.stdout


def read_manifest():
    doc = json.loads(MANIFEST.read_text(encoding="utf-8"))
    tree, files = doc["tree"], doc["files"]
    if not isinstance(tree, str) or not re.fullmatch(r"[0-9a-f]{40}", tree):
        raise ValueError("发行清单的版本标记无效。")
    if not isinstance(files, list) or not files:
        raise ValueError("发行文件清单为空或格式不正确。")
    for rel in files:
        if (not isinstance(rel, str) or "\0" in rel or
                any(part.casefold() in ("", ".", "..", ".git") for part in rel.split("/"))):
            raise ValueError("发行清单含无效文件名。")
    if len(set(files)) != len(files):
        raise ValueError("发行清单有重复文件名。")
    return tree, files


def worktree_entries(repo, files, write=False):
    # hash-object 的 --no-filters 读取原始字节。只把清单列出的普通文件交给 Git。
    dirs = set()
    entries = {}
    for start in range(0, len(files), 80):
        batch = files[start:start + 80]
        modes = []
        for rel in batch:
            path = KIT / rel
            parent = path.parent
            while parent != KIT and parent not in dirs:
                if not stat.S_ISDIR(parent.lstat().st_mode):
                    raise ValueError("工具目录不再是普通目录：" + rel)
                dirs.add(parent)
                parent = parent.parent
            mode = path.lstat().st_mode
            if not stat.S_ISREG(mode):
                raise ValueError("工具文件不再是普通文件：" + rel)
            modes.append(b"100755" if mode & stat.S_IXUSR else b"100644")
        options = ["-w"] if write else []
        hashes = git("hash-object", "--no-filters", *options, "--", *batch, repo=repo).splitlines()
        if len(hashes) != len(batch):
            raise ValueError("Git 没有读完清单里的文件。")
        for rel, mode, digest in zip(batch, modes, hashes):
            entries[rel] = mode + b" blob " + digest
    return entries


def local_fonts(files):
    return [f for f in files if f.endswith("/fonts/Cherolina.otf")
            and f.startswith(("skills/", "cases/"))]


def install_handwriting(files, work):
    """只读本机字体。在临时目录中检查后放入两个风格和相应案例。"""
    source = Path.home() / "Library/Fonts/Cherolina.otf"
    if not source.is_file() or not 1024 < source.stat().st_size < 32 * 1024 * 1024:
        raise ValueError("请用字体册将 Cherolina.otf 安装到个人字体库，再运行准备命令。")
    data = source.read_bytes()
    if data[:4] not in (b"OTTO", b"\x00\x01\x00\x00") or not (
            b"Cherolina" in data or "Cherolina".encode("utf-16-be") in data):
        raise ValueError("未识别到 Cherolina 手写字体，请核对安装的字体文件。")
    for name in local_fonts(files):
        path = KIT / name
        parent = KIT
        for part in Path(name).parts[:-1]:
            parent /= part
            if os.path.lexists(parent) and not stat.S_ISDIR(parent.lstat().st_mode):
                raise ValueError("字体父目录无效：" + name)
        if os.path.lexists(path):
            if not stat.S_ISREG(path.lstat().st_mode) or path.read_bytes() != data:
                raise ValueError("已有字体不同，已保留：" + name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = work / "handwriting"
        tmp.write_bytes(data)
        publish(tmp, path)


def shipped_tree(repo, files, revision):
    # 在单独的临时索引中核对全部发行文件。七处来自本机的字体随本地快照逐次比对。
    with tempfile.TemporaryDirectory(prefix=".verify-", dir=KIT) as folder:
        index = Path(folder) / "index"
        git("read-tree", revision, repo=repo, index=index)
        git("update-index", "--force-remove", "--", *local_fonts(files), repo=repo, index=index)
        return git("write-tree", repo=repo, index=index).strip().decode()


def check(repo, tree, files):
    marker = repo / MARKER
    if (repo.is_symlink() or not repo.is_dir() or marker.is_symlink()
            or not marker.is_file() or marker.read_bytes() != b"version 1\n"):
        raise ValueError("工具目录已有其他 Git 记录，已保留。请在干净的 Skill 副本中准备。")
    if shipped_tree(repo, files, "HEAD") != tree:
        raise ValueError("已有的本地版本与发行清单不一致，已保留原有记录。")
    # 单独检查暂存区，避免把用户已暂存的修改误认为原版。
    git("diff", "--cached", "--quiet", "--no-ext-diff", "HEAD", "--", repo=repo)
    committed = {}
    for row in git("ls-tree", "-rz", "HEAD", repo=repo).split(b"\0"):
        if row:
            meta, name = row.split(b"\t", 1)
            committed[name.decode("utf-8")] = meta
    if set(committed) != set(files):
        raise ValueError("当前发行清单与本地版本记录的文件名不一致。")
    for path, current in worktree_entries(repo, files).items():
        if current != committed[path]:
            raise ValueError("工具文件的内容或执行权限有变动，已保留：" + path)


def publish(repo, target):
    # 发布前不占用 .git；进程中断可直接重试。原子改名保留同时出现的任何其他 .git。
    lib = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        result = lib.renamex_np(os.fsencode(repo), os.fsencode(target), 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux") and hasattr(lib, "renameat2"):
        result = lib.renameat2(-100, os.fsencode(repo), -100, os.fsencode(target), 1)  # RENAME_NOREPLACE
    else:
        raise ValueError("这套工具需要 macOS。")
    if result:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(target))


def restore_shared_assets(files, work):
    """精简包只带一份相同的静态素材。首次准备补齐路径，保留已有文件。"""
    groups = json.loads(MANIFEST.read_text(encoding="utf-8")).get("shared_assets", {})
    if not isinstance(groups, dict):
        raise ValueError("共享素材清单格式无效。")
    allowed = set(files)
    pending = []
    for digest, names in groups.items():
        if (not isinstance(names, list) or len(names) < 2 or
                not all(isinstance(name, str) and name in allowed for name in names)):
            raise ValueError("共享素材必须在发行清单中。")
        source = KIT / names[0]
        for name in names:
            path = KIT / name
            if (path.suffix.lower() not in {".ttf", ".otf", ".woff2", ".wav", ".png", ".jpg"}
                    or path.name != source.name or not name.startswith(("cases/", "skills/"))):
                raise ValueError("共享素材类型或文件名不符：" + name)
            parent = KIT
            for part in Path(name).parts[:-1]:
                parent = parent / part
                if os.path.lexists(parent) and not stat.S_ISDIR(parent.lstat().st_mode):
                    raise ValueError("素材父目录无效：" + name)
            if os.path.lexists(path):
                if not stat.S_ISREG(path.lstat().st_mode) or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                    raise ValueError("已有素材内容不符，已保留：" + name)
            elif path == source:
                raise ValueError("缺少原始共享素材：" + name)
            else:
                pending.append((source, path))
    clone = getattr(ctypes.CDLL(None, use_errno=True), "clonefile", None) if sys.platform == "darwin" else None
    for src, dst in pending:
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = work / "asset"
        # APFS 写时复制。此后改动一个案例不会连带改动其他案例。
        if not clone or clone(os.fsencode(src), os.fsencode(tmp), 0) != 0:
            shutil.copyfile(src, tmp)
        publish(tmp, dst)




def prepare():
    tree, files = read_manifest()
    if KIT.is_symlink() or KIT.parent.is_symlink() or not KIT.is_dir():
        raise ValueError("没有找到包内完整的口播包装工具目录。")
    lock = os.open(KIT, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        target = KIT / ".git"
        if os.path.lexists(target):
            check(target, tree, files)
        else:
            with tempfile.TemporaryDirectory(prefix=".baseline-", dir=KIT) as temp:
                install_handwriting(files, Path(temp))
                restore_shared_assets(files, Path(temp))
                git("init", "--quiet", "--template=", temp)
                repo = Path(temp) / ".git"
                entries = worktree_entries(repo, files, write=True)
                index = b"".join(meta + b"\t" + path.encode("utf-8") + b"\0"
                                 for path, meta in entries.items())
                git("update-index", "-z", "--index-info", repo=repo, data=index)
                snapshot = git("write-tree", repo=repo).strip().decode()
                if shipped_tree(repo, files, snapshot) != tree:
                    raise ValueError("包内文件的内容或执行权限与发行版有差异，请重新解压完整的 Skill。")
                commit = git("commit-tree", snapshot, "-m", "Packaged editing kit", repo=repo).strip().decode()
                git("update-ref", "HEAD", commit, repo=repo)
                (repo / MARKER).write_bytes(b"version 1\n")
                publish(repo, target)
    finally:
        os.close(lock)
    print("口播包装工具已核对（%d 个发行文件）。" % len(files))


if __name__ == "__main__":
    try:
        prepare()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit("准备本地版本记录失败：" + str(exc))
