#!/usr/bin/env python3
"""
切片收尾三件套，在草稿上就地改，合集的每条时间线都做：

1. 变速：整条统一 --speed 倍（jy_speed.speed_up，字幕跟着缩、吸附到帧格、保持原音高）。
   主轨已经不是 1 倍（用户自己在剪映里调过）的时间线跳过。
2. 美颜：给每个画面片段挂上用户的美颜预设。剪映的「我的预设」在本机找不到文件，只存在草稿里，
   所以照搬用户最近一次套过美颜的草稿（自动找：草稿里 video 素材有 beauty_face_preset_infos 的、最新改过的那个），
   也可以 --beauty-from <草稿名> 指定。每段一份 figure/makeup_root 效果，video 素材设 beauty 字段，
   algorithm_artifact_path 指向 <占位符>/video/figure_algorithm/<video素材id>（建空目录，剪映打开时自己识别人脸）。
3. 音量：主轨片段 +20 dB（--inner），整条包成复合片段再 --outer dB（用户做法：+20 后新建复合片段再 +6，合计 26）。
   降噪（用户开过的 0.85 那份）、美颜都挂在复合片段里面的片段上；外层只挂音量，不再复制美颜/降噪。
   已经是复合片段的（用户自己建的）外层不动，只把里面的片段拉到 --inner、补降噪和美颜。

用法：
  python3 jy_finish.py <草稿或合集名> [--timeline 名…] [--speed 1.18] [--no-beauty] [--beauty-from 草稿]
                       [--inner 20] [--outer 6] [--no-denoise] [--dry-run]
不给 --timeline 就做全部时间线；--speed 1 不变速；--outer 0 不建复合片段。
顺序：先 jy_title_pack（加 "denoise": false，降噪交给这里挂在里面），再 jy_finish，最后 jy_camera（会打在复合片段里面）。
写入前先退出剪映；每条时间线写前备份到 .jy_backup_finish_时间戳/。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import copy
import json
import math
import shutil
import sys
import time
from pathlib import Path

JY = Path(__file__).resolve().parents[2] / "jianying-draft/scripts"
sys.path.insert(0, str(JY))
from jy import decrypt_text, encrypt_text, resolve  # noqa: E402
import jy_loud  # noqa: E402
import jy_speed  # noqa: E402

PROJECTS = Path.home() / "Movies/JianyingPro/User Data/Projects/com.lveditor.draft"
PH = "##_draftpath_placeholder_0E685133-18CE-45ED-8CB8-2904A212EC80_##"   # 所有草稿通用的草稿目录占位符
TL_FILES = ("draft_info.json", "draft_info.json.bak", "template-2.tmp")
DENOISE = {"type": "realtime_denoise", "is_denoise": True, "denoise_rate": 0.85, "sami_type": 2,
           "path": "/Applications/VideoFusion-macOS.app/Contents/MacOS/../Resources/audiosami/unet_denoise_44k_music_model_v1.0.model"}
VFIELDS = ("is_unified_beauty_mode", "is_set_beauty_mode", "beauty_face_preset_infos", "beauty_face_auto_preset")


def load(f):
    raw = Path(f).read_text(encoding="utf-8")
    try:
        return json.loads(raw)
    except ValueError:
        return json.loads(decrypt_text(raw))


def mats(c):
    return {m["id"]: (k, m) for k, v in c["materials"].items() if isinstance(v, list)
            for m in v if isinstance(m, dict) and "id" in m}


def is_beauty(kind, m):
    return kind == "effects" and m.get("type") in ("figure", "makeup_root")


def draft_files(p: Path):
    return [p / "draft_info.json", *p.glob("Timelines/*/draft_info.json")]


def beauty_template(name=None):
    """返回 (美颜效果列表, video 字段, 来源说明)。"""
    if name:
        cands = [resolve(name).parent]
    else:
        cands = sorted((p for p in PROJECTS.iterdir() if (p / "draft_info.json").exists()),
                       key=lambda p: -(p / "draft_info.json").stat().st_mtime)[:80]
    for p in cands:
        for f in draft_files(p):
            try:
                d = load(f)
            except Exception:
                continue
            for c in [d] + [x["draft"] for x in d["materials"].get("drafts", []) if x.get("draft")]:
                M = mats(c)
                for t in c.get("tracks", []):
                    for s in t.get("segments", []) if t.get("type") == "video" else []:
                        v = M.get(s["material_id"], (None, {}))[1]
                        fx = [M[r][1] for r in s.get("extra_material_refs", []) if r in M and is_beauty(*M[r])]
                        if fx and v.get("beauty_face_preset_infos"):
                            return fx, {k: v[k] for k in VFIELDS if k in v}, f"{p.name}（{len(fx)} 项）"
    sys.exit("没找到套过美颜预设的草稿：先在剪映里给任意一段套一次「我的预设」，或用 --beauty-from 指定")


def add_beauty(container, segs, tpl, vfields, root: Path, dry):
    M = mats(container)
    fx = container["materials"].setdefault("effects", [])
    n = 0
    for s in segs:
        v = M.get(s["material_id"], (None, {}))[1]
        if v.get("type") != "video" or any(r in M and is_beauty(*M[r]) for r in s["extra_material_refs"]):
            continue
        refs = []
        for e in tpl:
            c = copy.deepcopy(e)
            c["id"] = jy_loud.new_id()
            c["algorithm_artifact_path"] = f"{PH}/video/figure_algorithm/{v['id']}"
            fx.append(c)
            refs.append(c["id"])
        ex = s["extra_material_refs"]
        scm = {m["id"] for m in container["materials"].get("sound_channel_mappings", [])}
        i = next((k for k, r in enumerate(ex) if r in scm), len(ex))
        s["extra_material_refs"] = ex[:i] + refs + ex[i:]
        v.update(copy.deepcopy(vfields))
        if not dry:
            (root / "video/figure_algorithm" / v["id"]).mkdir(parents=True, exist_ok=True)
        n += 1
    return n


def prep_inner(container, segs, inner_db, denoise):
    """片段音量设成 inner_db、补降噪。返回补了降噪的段数。"""
    M = mats(container)
    n = 0
    for s in segs:
        s["volume"] = s["last_nonzero_volume"] = jy_loud.db2vol(inner_db)
        if denoise and not any(M.get(r, ("",))[0] == "realtime_denoises" for r in s["extra_material_refs"]):
            m = dict(DENOISE, id=jy_loud.new_id())
            container["materials"].setdefault("realtime_denoises", []).append(m)
            s["extra_material_refs"].append(m["id"])
            n += 1
    return n


def finish(info, root: Path, a, beauty):
    log = []
    tr = jy_loud.main_video_track(info)
    M = mats(info)
    # 1) 变速
    if a.speed != 1:
        sps = {round(s.get("speed") or 1, 3) for s in tr["segments"]}
        if jy_loud.is_compound(info):
            dr = next(M[r][1] for r in tr["segments"][0]["extra_material_refs"] if M.get(r, ("",))[0] == "drafts")
            sps |= {round(s.get("speed") or 1, 3) for t in dr["draft"]["tracks"] if t["type"] == "video" for s in t["segments"]}
        if sps == {1.0}:
            d0 = info["duration"]
            tid = info["id"]
            new, dropped = jy_speed.speed_up(info, a.speed)
            info.clear()
            info.update(new)
            info["id"] = tid
            log.append(f"变速 {a.speed}：{d0 / 1e6:.1f}s → {info['duration'] / 1e6:.1f}s"
                       + (f"（丢 {dropped} 段不到 1 帧的碎片）" if dropped else ""))
            tr = jy_loud.main_video_track(info)
            M = mats(info)
        else:
            log.append(f"已是 {sorted(sps)} 倍，不变速")
    # 2)+3) 美颜、音量、复合片段
    sub = None
    if jy_loud.is_compound(info):
        outer = tr["segments"][0]
        dr = next(M[r][1] for r in outer["extra_material_refs"] if M.get(r, ("",))[0] == "drafts")
        sub = dr["draft"]
        segs = [s for t in sub["tracks"] if t["type"] == "video" for s in t["segments"]]
        nb = add_beauty(sub, segs, *beauty, root, a.dry_run) if beauty else 0
        nd = prep_inner(sub, segs, a.inner, a.denoise)
        log.append(f"已是复合片段（外层 {20 * math.log10(max(outer['volume'], 1e-6)):+.1f} dB 不动），"
                   f"里面 {len(segs)} 段 → {a.inner:+.0f} dB，美颜 {nb} 段，降噪 {nd} 段")
    else:
        segs = tr["segments"]
        nb = add_beauty(info, segs, *beauty, root, a.dry_run) if beauty else 0
        nd = prep_inner(info, segs, a.inner, a.denoise)
        msg = f"{len(segs)} 段 → {a.inner:+.0f} dB，美颜 {nb} 段，降噪 {nd} 段"
        if a.outer > 0:
            if not a.dry_run:
                jy_loud.make_compound(info, root, a.outer)   # 外层不复制美颜/降噪（jy_loud 10-22 已修）
                tr = jy_loud.main_video_track(info)
                M = mats(info)
                dr = next(M[r][1] for r in tr["segments"][0]["extra_material_refs"] if M.get(r, ("",))[0] == "drafts")
                sub = dr["draft"]
            msg += f" → 复合片段 {a.outer:+.0f} dB（合计 {a.inner + a.outer:+.0f}）"
        log.append(msg)
    return log, sub


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--timeline", nargs="*", help="只做这几条（时间线名或名字开头）")
    ap.add_argument("--speed", type=float, default=1.18)
    ap.add_argument("--no-beauty", dest="beauty", action="store_false")
    ap.add_argument("--beauty-from")
    ap.add_argument("--inner", type=float, default=20.0)
    ap.add_argument("--outer", type=float, default=6.0)
    ap.add_argument("--no-denoise", dest="denoise", action="store_false")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    root = resolve(a.draft).parent
    beauty = None
    if a.beauty:
        tpl, vf, src = beauty_template(a.beauty_from)
        beauty = (tpl, vf)
        print(f"美颜模板：{src}")
    pf = root / "Timelines" / "project.json"
    pj = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else None
    main_id = load(root / "draft_info.json")["id"]
    tls = [(t["name"], t["id"]) for t in pj["timelines"]] if pj else [(root.name, main_id)]
    if a.timeline:
        tls = [x for x in tls if any(x[0].startswith(n) for n in a.timeline)]
    bak = root / f".jy_backup_finish_{time.strftime('%Y%m%d-%H%M%S')}"
    now = int(time.time() * 1e6)
    for name, tid in tls:
        tdir = root / "Timelines" / tid if pj else root
        info = load(tdir / "draft_info.json")
        log, sub = finish(info, root, a, beauty)
        print(f"▶ {name}\n   " + "\n   ".join(log))
        if a.dry_run:
            continue
        (bak / tid).mkdir(parents=True, exist_ok=True)
        enc = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        dirs = [tdir] + ([root] if pj and tid == pj.get("main_timeline_id", main_id) else [])
        for i, p in enumerate(dirs):
            for fn in TL_FILES:
                if fn == "draft_info.json" or (p / fn).exists():
                    if (p / fn).exists():
                        shutil.copy2(p / fn, bak / tid / (fn if i == 0 else f"root_{fn}"))
                    (p / fn).write_text(enc, encoding="utf-8")
        if sub is not None:
            sf = root / "subdraft" / sub["id"] / "draft_content.json"
            if sf.exists():
                shutil.copy2(sf, bak / tid / f"sub_{sub['id']}.json")
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text(json.dumps(sub, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        if pj:
            next(t for t in pj["timelines"] if t["id"] == tid)["update_time"] = now
        load(tdir / "draft_info.json")
    if pj and not a.dry_run:
        pj["update_time"] = now
        out = json.dumps(pj, ensure_ascii=False, separators=(",", ":"))
        pf.write_text(out, encoding="utf-8")
        (root / "Timelines" / "project.json.bak").write_text(out, encoding="utf-8")
    if not a.dry_run:
        print(f"✅ 备份 {bak.name}")


if __name__ == "__main__":
    main()
