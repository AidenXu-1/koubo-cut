#!/usr/bin/env python3
"""
把多个单时间线草稿合并成一个多时间线草稿：每个源草稿变成新草稿里的一条时间线，时间线名自定。
源草稿不动。新草稿以第一个源草稿为底复制，第一条时间线作为主时间线。

用法：
  python3 jy_merge.py 合集名 草稿1 草稿2 ... [--names 名1 名2 ...] [--dry-run]

结构（剪映 6+ 多时间线）：
  Timelines/project.json        登记所有时间线（id / name），main_timeline_id 指主时间线
  Timelines/<id>/draft_info.json 每条时间线自己的主文件，文件内 "id" 必须等于目录名
  timeline_layout.json          时间线标签页的顺序与当前激活的时间线
  根目录 draft_info.json         主时间线的副本
写入前关闭剪映。

只换合集里的某几条时间线（用户在合集里改过别的时间线时用，不整个重建）：
  python3 jy_merge.py 合集名 --swap 时间线名=草稿 [时间线名=草稿 ...] [--dry-run]
  python3 jy_merge.py 合集名 --add 新时间线名=草稿 [...] [--dry-run]   （追加，已有时间线不动）
  被换的时间线先备份到 合集/.jy_backup_swap_时间戳/<时间线id>/，其他时间线原样不动。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jy import decrypt_text, encrypt_text, resolve  # noqa: E402
from jy_cut import new_id, register, is_encrypted, backup_root  # noqa: E402

US = 1_000_000
TL_FILES = ("draft_info.json", "draft_info.json.bak", "template-2.tmp")


def load(p: Path):
    raw = p.read_text(encoding="utf-8")
    return json.loads(decrypt_text(raw) if is_encrypted(p) else raw)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("drafts", nargs="*")
    ap.add_argument("--swap", nargs="+", metavar="时间线名=草稿", help="只替换合集里同名的时间线")
    ap.add_argument("--names", nargs="*", help="每条时间线的名字，默认用源草稿名")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replace", action="store_true", help="同名合集已存在时，先挪到 .jy_backup_合集名_时间戳 再重建")
    ap.add_argument("--add", nargs="+", metavar="时间线名=草稿", help="往现有合集里追加新时间线，已有时间线不动")
    a = ap.parse_args()
    if a.swap:
        return swap(a)
    if a.add:
        return add(a)

    srcs = [resolve(x).parent.resolve() for x in a.drafts]  # 绝对路径：登记和 draft_fold_path 都要用
    names = a.names or [s.name for s in srcs]
    if len(names) != len(srcs):
        sys.exit("--names 数量要和草稿数量一致")
    root = srcs[0].parent
    dst = root / a.name
    if dst.exists() and not a.replace:
        sys.exit(f"已存在同名草稿：{dst}（重建加 --replace）")

    infos = [load(s / "draft_info.json") for s in srcs]
    for s, n, i in zip(srcs, names, infos):
        print(f"  {n:<40} {i['duration'] / US:7.1f}s  ← {s.name}")
    if a.dry_run:
        return

    if dst.exists():
        bak = root / f".jy_backup_{a.name}_{time.strftime('%Y%m%d-%H%M%S')}"
        dst.rename(bak)
        rf = root / "root_meta_info.json"
        if rf.exists():  # 去掉旧合集的登记，避免草稿列表里出现两条
            backup_root(rf)
            rm = json.loads(rf.read_text(encoding="utf-8"))
            rm["all_draft_store"] = [x for x in rm.get("all_draft_store", []) if x.get("draft_fold_path") != str(dst)]
            rf.write_text(json.dumps(rm, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"旧合集已挪到 {bak.name}")
    shutil.copytree(srcs[0], dst, ignore=shutil.ignore_patterns(".backup", ".jy_backup_*"))
    tl_root = dst / "Timelines"
    for p in tl_root.iterdir():          # 清掉底稿自带的时间线目录，下面按新 id 重建
        if p.is_dir():
            shutil.rmtree(p)

    now_us = int(time.time() * US)
    tls = []
    for s, n, info in zip(srcs, names, infos):
        tid = new_id()
        info["id"] = tid
        enc = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        src_tl = s / "Timelines" / load(s / "draft_info.json")["id"]
        tdir = tl_root / tid
        if src_tl.is_dir():
            shutil.copytree(src_tl, tdir)
        else:
            tdir.mkdir()
        for fn in TL_FILES:
            if fn == "draft_info.json" or (tdir / fn).exists():
                (tdir / fn).write_text(enc, encoding="utf-8")
        tls.append({"create_time": now_us, "id": tid, "is_marked_delete": False, "name": n, "update_time": now_us})

    main_id = tls[0]["id"]
    main_enc = (tl_root / main_id / "draft_info.json").read_text(encoding="utf-8")
    for fn in TL_FILES:
        if fn == "draft_info.json" or (dst / fn).exists():
            (dst / fn).write_text(main_enc, encoding="utf-8")

    pf = tl_root / "project.json"
    pj = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else {"config": {}, "version": 0}
    pj.update(id=new_id(), create_time=now_us, update_time=now_us, main_timeline_id=main_id, timelines=tls)
    s = json.dumps(pj, ensure_ascii=False, separators=(",", ":"))
    pf.write_text(s, encoding="utf-8")
    (tl_root / "project.json.bak").write_text(s, encoding="utf-8")

    layout = {"activeTimeline": main_id,
              "dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [t["id"] for t in tls],
                             "timelineNames": [t["name"] for t in tls]}],
              "layoutOrientation": 1}
    (dst / "timeline_layout.json").write_text(json.dumps(layout, ensure_ascii=False, separators=(",", ":")),
                                              encoding="utf-8")

    meta_f = dst / "draft_meta_info.json"
    draft_id = new_id()
    enc_meta = is_encrypted(meta_f)
    meta = load(meta_f)
    meta.update(draft_id=draft_id, draft_name=a.name, draft_fold_path=str(dst),
                tm_duration=infos[0]["duration"], tm_draft_create=now_us, tm_draft_modified=now_us)
    plain = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
    meta_f.write_text(encrypt_text(plain) if enc_meta else plain, encoding="utf-8")

    for t in tls:  # 自检：每条时间线能解密、id 与目录一致
        assert load(tl_root / t["id"] / "draft_info.json")["id"] == t["id"]
    register(root, [(srcs[0].name, dst, draft_id, meta)])
    # 新建的合集是我们写的：更新写入指纹，否则后续脚本（jy_title_pack 等）会误报「被剪映保存过」
    mf = dst / "draft_info.json"
    (dst / ".jy_last_write").write_text(f"{mf.stat().st_size}:{mf.stat().st_mtime_ns}")
    print(f"✅ {dst}  共 {len(tls)} 条时间线")


def swap(a):
    dst = resolve(a.name).parent.resolve()
    tl_root = dst / "Timelines"
    pj = json.loads((tl_root / "project.json").read_text(encoding="utf-8"))
    by_name = {t["name"]: t for t in pj["timelines"] if not t.get("is_marked_delete")}
    jobs = []
    for item in a.swap:
        n, _, src = item.partition("=")
        if n not in by_name:
            sys.exit(f"合集里没有时间线「{n}」，现有：{list(by_name)}")
        s = resolve(src).parent.resolve()
        info = load(s / "draft_info.json")
        old = load(tl_root / by_name[n]["id"] / "draft_info.json")
        print(f"  {n:<40} {old['duration'] / US:7.1f}s → {info['duration'] / US:7.1f}s  ← {s.name}")
        jobs.append((by_name[n], s, info))
    if a.dry_run:
        return
    bak = dst / f".jy_backup_swap_{time.strftime('%Y%m%d-%H%M%S')}"
    now_us = int(time.time() * US)
    for t, s, info in jobs:
        tdir = tl_root / t["id"]
        shutil.copytree(tdir, bak / t["id"])
        info["id"] = t["id"]
        enc = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        for fn in TL_FILES:
            if fn == "draft_info.json" or (tdir / fn).exists():
                (tdir / fn).write_text(enc, encoding="utf-8")
        if t["id"] == pj.get("main_timeline_id"):
            for fn in TL_FILES:
                if fn == "draft_info.json" or (dst / fn).exists():
                    (dst / fn).write_text(enc, encoding="utf-8")
        t["update_time"] = now_us
        assert load(tdir / "draft_info.json")["id"] == t["id"]
    pj["update_time"] = now_us
    out = json.dumps(pj, ensure_ascii=False, separators=(",", ":"))
    (tl_root / "project.json").write_text(out, encoding="utf-8")
    (tl_root / "project.json.bak").write_text(out, encoding="utf-8")
    print(f"✅ 已替换 {len(jobs)} 条时间线（旧版备份在 {bak.name}）")


def add(a):
    dst = resolve(a.name).parent.resolve()
    tl_root = dst / "Timelines"
    pj = json.loads((tl_root / "project.json").read_text(encoding="utf-8"))
    names = {t["name"] for t in pj["timelines"] if not t.get("is_marked_delete")}
    jobs = []
    for item in a.add:
        n, _, src = item.partition("=")
        if n in names:
            sys.exit(f"合集里已有时间线「{n}」，要替换用 --swap")
        s = resolve(src).parent.resolve()
        info = load(s / "draft_info.json")
        print(f"  + {n:<40} {info['duration'] / US:7.1f}s  ← {s.name}")
        jobs.append((n, s, info))
    if a.dry_run:
        return
    bak = dst / f".jy_backup_add_{time.strftime('%Y%m%d-%H%M%S')}"
    bak.mkdir()
    for fn in ("project.json", "project.json.bak"):
        if (tl_root / fn).exists():
            shutil.copy2(tl_root / fn, bak / fn)
    lf = dst / "timeline_layout.json"
    if lf.exists():
        shutil.copy2(lf, bak / lf.name)
    tmpl = tl_root / pj["main_timeline_id"]  # 目录结构照抄主时间线，主文件换成新内容
    now_us = int(time.time() * US)
    for n, s, info in jobs:
        tid = new_id()
        info["id"] = tid
        enc = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        tdir = tl_root / tid
        shutil.copytree(tmpl, tdir, ignore=shutil.ignore_patterns(".backup", ".jy_backup_*"))
        for fn in TL_FILES:
            if fn == "draft_info.json" or (tdir / fn).exists():
                (tdir / fn).write_text(enc, encoding="utf-8")
        assert load(tdir / "draft_info.json")["id"] == tid
        pj["timelines"].append({"create_time": now_us, "id": tid, "is_marked_delete": False, "name": n,
                                "update_time": now_us})
        if lf.exists():
            lay = json.loads(lf.read_text(encoding="utf-8"))
            dock = lay["dockItems"][0]
            dock["timelineIds"].append(tid)
            dock["timelineNames"].append(n)
            lf.write_text(json.dumps(lay, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    pj["update_time"] = now_us
    out = json.dumps(pj, ensure_ascii=False, separators=(",", ":"))
    (tl_root / "project.json").write_text(out, encoding="utf-8")
    (tl_root / "project.json.bak").write_text(out, encoding="utf-8")
    print(f"✅ 已追加 {len(jobs)} 条时间线（改前的 project.json / layout 备份在 {bak.name}）")


if __name__ == "__main__":
    main()
