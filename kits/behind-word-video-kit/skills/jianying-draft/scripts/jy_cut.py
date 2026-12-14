#!/usr/bin/env python3
"""
按时间段把一个剪映草稿切成多个新草稿（原草稿不动）。

用法：
  python3 jy_cut.py spec.json [--dry-run]

spec.json：
{
  "source": "0926直播",                       // 草稿名或草稿目录
  "clips": [
    {"name": "0926切1_标题", "ranges": [[718.35, 721.733], [662.2, 783.0]]},
    ...
  ]
}
ranges 用源草稿时间线上的秒数，按列表顺序首尾拼接（可以用来做「金句前置」）。
非文字轨（视频/音频/贴纸…）按区间裁剪；文字轨只保留完整落在区间内的条目，
所以区间端点最好对齐字幕的起止时间。

写入前请先关闭剪映。每个新草稿会：复制原目录（不含 .backup）→ 换新 draft_id / 时间线 id →
写入裁剪后的 draft_info → 登记到 root_meta_info.json（自动备份）。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import copy
import json
import shutil
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jy import decrypt_text, encrypt_text, resolve  # noqa: E402

US = 1_000_000
MIN_SEG = 30_000  # 小于 1 帧（30fps=33_333）的碎片丢掉；别设到 34_000，会把主轨上 1 帧的刀口小段也丢掉，叠加轨一闪一闪


def new_id():
    return str(uuid.uuid4()).upper()


def is_encrypted(p: Path):
    return p.read_text(encoding="utf-8").lstrip("﻿ \n")[:1] not in ("{", "[")


def build(d: dict, ranges):
    """返回裁剪后的新 draft_info dict。"""
    lookup = {}
    for kind, items in d["materials"].items():
        if isinstance(items, list):
            for m in items:
                if isinstance(m, dict) and "id" in m:
                    lookup[m["id"]] = (kind, m)
    seg_refs = {r for t in d["tracks"] for s in t.get("segments", [])
                for r in [s["material_id"], *s.get("extra_material_refs", [])]}

    out = copy.deepcopy({k: v for k, v in d.items() if k not in ("tracks", "materials")})
    mats = {k: ([m for m in v if not (isinstance(m, dict) and m.get("id") in seg_refs)]
                if isinstance(v, list) else copy.deepcopy(v))
            for k, v in d["materials"].items()}

    def clone_mat(mid):
        kind, m = lookup[mid]
        c = copy.deepcopy(m)
        c["id"] = new_id()
        mats[kind].append(c)
        return c["id"]

    def clone_seg(seg, start, dur, src_offset=None):
        s = copy.deepcopy(seg)
        s["id"] = new_id()
        s["material_id"] = clone_mat(seg["material_id"])
        s["extra_material_refs"] = [clone_mat(r) for r in seg.get("extra_material_refs", [])]
        s["target_timerange"] = {"start": start, "duration": dur}
        if src_offset is not None and s.get("source_timerange"):
            sp = seg.get("speed") or 1.0  # 变速片段：源文件上的偏移和时长都要乘倍速
            s["source_timerange"] = {"start": s["source_timerange"].get("start", 0) + round(src_offset * sp),
                                     "duration": round(dur * sp)}
        return s

    tracks = []
    for t in d["tracks"]:
        nt = copy.deepcopy({k: v for k, v in t.items() if k != "segments"})
        nt["id"] = new_id()
        nt["segments"] = []
        cursor = 0
        for a, b in ranges:
            for seg in t.get("segments", []):
                tr = seg["target_timerange"]
                s, e = tr.get("start", 0), tr.get("start", 0) + tr["duration"]
                if t["type"] == "text":
                    if s >= a - 10_000 and e <= b + 10_000:
                        ns = max(s, a)
                        nt["segments"].append(clone_seg(seg, cursor + ns - a, min(e, b) - ns))
                else:
                    ns, ne = max(s, a), min(e, b)
                    if ne - ns >= MIN_SEG:
                        nt["segments"].append(clone_seg(seg, cursor + ns - a, ne - ns, src_offset=ns - s))
            cursor += b - a
        nt["segments"].sort(key=lambda x: x["target_timerange"]["start"])
        tracks.append(nt)

    out["tracks"] = tracks
    out["materials"] = mats
    out["duration"] = sum(b - a for a, b in ranges)
    if isinstance(out.get("extra_info"), dict):
        out["extra_info"]["subtitle_fragment_info_list"] = []  # 旧时间线上的识别缓存，位置已失效
    return out


def write_draft(src_dir: Path, info: dict, name: str, raw_info: str, root: Path = None):
    root = Path(root) if root else src_dir.parent   # 源草稿在临时目录时，用 root 指定剪映草稿目录
    dst = root / name
    if dst.exists():
        sys.exit(f"已存在同名草稿：{dst}")
    shutil.copytree(src_dir, dst, ignore=shutil.ignore_patterns(".backup"))

    old_tl, new_tl = info["id"], new_id()
    info["id"] = new_tl
    enc = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))

    tl_dir = dst / "Timelines" / old_tl
    if tl_dir.exists():
        tl_dir.rename(dst / "Timelines" / new_tl)
    # 与原主文件内容相同的副本（主文件 / .bak / template-2.tmp，根目录与 Timelines 下各一份）全部替换
    for p in [dst, dst / "Timelines" / new_tl]:
        for fn in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
            f = p / fn
            if f.exists() and (fn != "template-2.tmp" or f.read_text(encoding="utf-8", errors="ignore") == raw_info):
                f.write_text(enc, encoding="utf-8")

    now_us = int(time.time() * US)
    proj_id = new_id()  # project.json 与其 .bak 用同一个新 id
    for fn in ("Timelines/project.json", "Timelines/project.json.bak", "timeline_layout.json"):
        f = dst / fn
        if f.exists():
            s = f.read_text(encoding="utf-8").replace(old_tl, new_tl)
            if fn.startswith("Timelines/project"):
                pj = json.loads(s)
                pj["id"] = proj_id
                pj["create_time"] = pj["update_time"] = now_us
                for tl in pj.get("timelines", []):
                    tl["create_time"] = tl["update_time"] = now_us
                s = json.dumps(pj, ensure_ascii=False, separators=(",", ":"))
            f.write_text(s, encoding="utf-8")

    meta_f = dst / "draft_meta_info.json"
    draft_id = new_id()
    meta = json.loads(decrypt_text(meta_f.read_text(encoding="utf-8")))
    meta.update(draft_id=draft_id, draft_name=name, draft_fold_path=str(dst),
                tm_duration=info["duration"], tm_draft_create=now_us, tm_draft_modified=now_us)
    plain = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
    meta_f.write_text(encrypt_text(plain) if is_encrypted(src_dir / "draft_meta_info.json") else plain, encoding="utf-8")

    # 自检：新草稿能解密、时长一致
    back = json.loads(decrypt_text((dst / "draft_info.json").read_text(encoding="utf-8")))
    assert back["duration"] == info["duration"] and back["id"] == new_tl
    return dst, draft_id, meta


ROOT_BAK_KEEP = 5   # root_meta_info.json 的备份最多留几份（每次写草稿都备份会越攒越多，2026-10-14 攒到 68 份 83MB）


def backup_root(f: Path, keep: int = ROOT_BAK_KEEP):
    """改剪映草稿清单 root_meta_info.json 前备份一份：和最新一份备份内容相同就不再备份；只留最新 keep 份。返回备份文件（或 None）。"""
    baks = sorted(f.parent.glob(f.name + ".*.bak"), key=lambda p: p.stat().st_mtime)
    cur = f.read_bytes()
    if baks and baks[-1].read_bytes() == cur:
        bak = baks[-1]
    elif not cur:   # 剪映有时会把它清空，空文件没必要备份
        bak = None
    else:
        bak = f.with_name(f.name + time.strftime(".%Y%m%d-%H%M%S.bak"))
        if not bak.exists():
            shutil.copy2(f, bak)
            baks.append(bak)
    for old in baks[:-keep]:
        old.unlink(missing_ok=True)
    return bak


def register(root: Path, entries):
    f = root / "root_meta_info.json"
    if not f.exists():
        print("⚠️ 没有 root_meta_info.json，跳过登记（剪映可能需要手动导入）")
        return
    bak = backup_root(f)
    try:
        rm = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        print("⚠️ root_meta_info.json 为空或损坏（新版剪映可能不再用它），跳过登记")
        return
    store = rm.setdefault("all_draft_store", [])
    for src_name, dst, draft_id, meta in entries:
        tpl = next((x for x in store if x.get("draft_name") == src_name), None) or (store[0] if store else {})
        e = copy.deepcopy(tpl)
        e.update(draft_id=draft_id, draft_name=meta["draft_name"], draft_fold_path=str(dst),
                 draft_cover=str(dst / "draft_cover.jpg"), draft_json_file=str(dst / "draft_info.json"),
                 tm_duration=meta["tm_duration"], tm_draft_create=meta["tm_draft_create"],
                 tm_draft_modified=meta["tm_draft_modified"], draft_root_path=str(root))
        store.insert(0, e)
        if isinstance(rm.get("draft_ids"), int):
            rm["draft_ids"] += 1
    f.write_text(json.dumps(rm, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"已登记 {len(entries)} 个草稿到 root_meta_info.json（备份：{bak.name if bak else '无'}）")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--dry-run", action="store_true", help="只打印每条的片段和字幕，不写文件")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    src_file = resolve(spec["source"])
    src_dir = src_file.parent
    raw = src_file.read_text(encoding="utf-8")
    d = json.loads(decrypt_text(raw))

    made = []
    for c in spec["clips"]:
        ranges = [(int(x * US), int(y * US)) for x, y in c["ranges"]]
        info = build(d, ranges)
        texts = [json.loads(m["content"]).get("text", "") for t in info["tracks"] if t["type"] == "text"
                 for s in t.get("segments", []) for m in info["materials"]["texts"] if m["id"] == s["material_id"]]
        nseg = " ".join(f"{t['type']}×{len(t.get('segments', []))}" for t in info["tracks"] if t.get("segments"))
        print(f"\n▶ {c['name']}  {info['duration'] / US:.1f}s  片段 {nseg}")
        print("  首：" + " / ".join(texts[:3]))
        print("  尾：" + " / ".join(texts[-3:]))
        if not a.dry_run:
            dst, draft_id, meta = write_draft(src_dir, info, c["name"], raw)
            made.append((src_dir.name, dst, draft_id, meta))
            print(f"  ✅ {dst}")
    if made:
        register(src_dir.parent, made)


if __name__ == "__main__":
    main()
