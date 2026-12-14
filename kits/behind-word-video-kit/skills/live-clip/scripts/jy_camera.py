#!/usr/bin/env python3
"""
切片运镜（2026-10-11 按用户在「示例_开头运镜」里亲手调的版本定下来的）：

1. 开头：把开头几个跳切建成**复合片段**，在复合片段上打缩放关键帧
     0s 1.21 →（缓入缓出 0.4s）→ 1.00 →（缓入缓出慢推）→ 开头结束 1.10；位置不动。
   开头范围：从 0 开始、起点早于 max(4s, 开头钩子结束-0.3s) 的那几段。
2. 正文：
   - punch：金句正好落在跳切上 → 这一段整体推近到 1.12（硬切推近，YouTuber 常用）；
   - ease：金句在一段中间 → 说到那句时 0.4s 缓入缓出推到 1.10，然后停住；
   - 其余 ≥4s 的长段：整段匀速慢推 1.00 → 1.05，避免长镜头发死。

用法：
  python3 jy_camera.py spec.json [--dry-run]
spec.json：
{"draft": "访谈_切片合集",          // 草稿名；多时间线草稿用 timeline 指定哪条
 "timelines": [
   {"timeline": "切1_模型永远不可能审美好", "hook_end": 2.13, "keys": ["审美好什么意思？", "所以我们认为后AI时代"]}
 ]}
keys 写这条时间线里字幕的开头文字（唯一匹配即可）。写入前先退出剪映；每条时间线写前备份。
主轨开头已经是复合片段的时间线会跳过开头那步。
主轨是**整条**复合片段（jy_finish 包的音量复合片段）时，运镜打在复合片段里面的跳切上，开头几段按同一条曲线接力，子草稿文件一起写。
hook_end 可写秒数或开头最后一句字幕的开头文字；"soft": true（spec 顶层或单条）用低码率档：开头 1.10→1.00→1.05、金句 1.08、长段 1.04。
金句只在 type=subtitle 的字幕里找（标题字不算），所有字幕轨都算。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import copy
import json
import re
import shutil
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "jianying-draft/scripts"))
from jy import decrypt_text, encrypt_text, resolve  # noqa: E402

US = 1_000_000
TEMPLATE = Path(__file__).resolve().parents[2] / "jianying-draft/presets/compound_template.json"
OPEN = dict(start=1.21, low=1.00, end=1.10, snap=0.4)
PUNCH, EASE, LONG_PUSH, LONG_MIN = 1.12, 1.10, 1.05, 4.0
OPEN0, PUNCH0, EASE0, LONG_PUSH0 = dict(OPEN), PUNCH, EASE, LONG_PUSH
CAM_PROPS = ("KFTypeScaleX", "KFTypeScaleY", "KFTypePositionX", "KFTypePositionY")


def nid():
    return str(uuid.uuid4()).upper()


def us(t):
    return int(round(t * US))


def kf(prop, pts):
    """pts: [(秒, 值, 曲线手柄比例 or None)]；有比例的点用剪映的缓入缓出（FreeCurveInOut）。"""
    out = {"id": nid(), "material_id": "", "property_type": prop, "keyframe_list": []}
    for i, (t, v, curve) in enumerate(pts):
        k = {"id": nid(), "values": [v], "left_control": {"x": 0.0, "y": 0.0}, "right_control": {"x": 0.0, "y": 0.0}}
        if t > 0:
            k["time_offset"] = us(t)
        if curve:
            k["curveType"] = "FreeCurveInOut"
            if i > 0:
                k["left_control"]["x"] = -curve * us(t - pts[i - 1][0])
            if i + 1 < len(pts):
                k["right_control"]["x"] = curve * us(pts[i + 1][0] - t)
        out["keyframe_list"].append(k)
    return out


def index(info):
    M = {}
    for k, v in info["materials"].items():
        if isinstance(v, list):
            for m in v:
                if isinstance(m, dict) and "id" in m:
                    M[m["id"]] = (k, m)
    return M


def span(s):
    a = s["target_timerange"].get("start", 0) / US
    return a, a + s["target_timerange"]["duration"] / US


def framing(segs):
    """主轨原有构图（用户把横屏放大铺满竖屏时的缩放 + 位置），取最多段用的那一组。
    运镜都乘在这个缩放上、位置不动；以前直接写 1.0/1.08 会把横转竖的放大冲掉。
    推近过的段（构图 × PUNCH）是少数，所以重跑时取众数还是原构图。"""
    from collections import Counter
    c = Counter()
    for s in segs:
        cl = s.get("clip") or {}
        sc, tr = cl.get("scale") or {}, cl.get("transform") or {}
        c[(round(sc.get("x", 1.0), 6), round(sc.get("y", sc.get("x", 1.0)), 6), round(tr.get("x", 0.0), 6), round(tr.get("y", 0.0), 6))] += 1
    sx, sy, tx, ty = c.most_common(1)[0][0] if c else (1.0, 1.0, 0.0, 0.0)
    return {"sx": sx, "sy": sy, "tx": tx, "ty": ty}


BASE = {"sx": 1.0, "sy": 1.0, "tx": 0.0, "ty": 0.0}


def set_zoom(s, z):
    """缩放 = 原构图 × z，位置保持原构图。"""
    s["clip"]["scale"] = {"x": BASE["sx"] * z, "y": BASE["sy"] * z}
    s["clip"]["transform"] = {"x": BASE["tx"], "y": BASE["ty"]}


def bkf(pts):
    """关键帧值按原构图缩放（剪映缩放关键帧存的是绝对值）。"""
    return kf("KFTypeScaleX", [(t, v * BASE["sx"], c) for t, v, c in pts])


def reset_cam(s):
    set_zoom(s, 1.0)
    s["common_keyframes"] = [k for k in s.get("common_keyframes") or [] if k["property_type"] not in CAM_PROPS]


def make_compound(info, root: Path, segs, name):
    """把主轨开头的 segs 包成复合片段（照 jy_loud.make_compound，只包一部分）。返回外层片段。"""
    tpl = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    tr = next(t for t in info["tracks"] if t["type"] == "video")
    M = index(info)
    total = us(span(segs[-1])[1])
    inner_ids = set()
    for s in segs:
        inner_ids.add(s["material_id"])
        inner_ids.update(s.get("extra_material_refs", []))
    other = set()
    for t in info["tracks"]:
        for s in t["segments"]:
            if any(s is x for x in segs):
                continue
            other.add(s["material_id"])
            other.update(s.get("extra_material_refs", []))
    sub_mats = copy.deepcopy(tpl["sub_materials"])
    for mid in inner_ids:
        typ, m = M.get(mid, (None, None))
        if typ is None:
            continue
        sub_mats.setdefault(typ, []).append(copy.deepcopy(m))
        if mid not in other:
            info["materials"][typ] = [x for x in info["materials"][typ] if x.get("id") != mid]
    sub_id = nid()
    sub = copy.deepcopy(tpl["sub"])
    sub_track = {**{k: copy.deepcopy(v) for k, v in tr.items() if k != "segments"}, "id": nid(),
                 "segments": copy.deepcopy(segs)}
    sub.update({"id": sub_id, "name": name, "duration": total, "canvas_config": copy.deepcopy(info.get("canvas_config")),
                "tracks": [sub_track], "materials": sub_mats})
    canvas = info.get("canvas_config") or {}
    vid = copy.deepcopy(tpl["video"])
    vid.update({"id": nid(), "duration": total, "material_name": name,
                "width": canvas.get("width", vid.get("width")), "height": canvas.get("height", vid.get("height"))})
    ph = re.match(r"(##_draftpath_placeholder_[^#]+_##)", tpl["drafts"]["draft_file_path"]).group(1)
    dr = copy.deepcopy(tpl["drafts"])
    dr.update({"id": nid(), "combination_id": nid(), "draft": sub,
               "draft_file_path": f"{ph}/subdraft/{sub_id}/draft_content.json",
               "draft_cover_path": f"{ph}/subdraft/{sub_id}/draft_cover.jpg",
               "draft_config_path": f"{ph}/subdraft/{sub_id}/sub_draft_config.json"})
    refs = []
    for r in segs[0].get("extra_material_refs", []):
        typ, m = M.get(r, (None, None))
        if typ is None or typ in ("drafts", "realtime_denoises"):   # 降噪留在里面的片段上，外层不再开
            continue
        m2 = copy.deepcopy(m)
        m2["id"] = nid()
        if typ == "speeds":
            m2["speed"] = 1.0
            m2.pop("curve_speed", None)
        if typ == "sound_channel_mappings":
            m2["audio_channel_mapping"], m2["is_config_open"] = 0, False
        info["materials"].setdefault(typ, []).append(m2)
        refs.append(m2["id"])
    info["materials"]["videos"].append(vid)
    info["materials"].setdefault("drafts", []).append(dr)
    outer = copy.deepcopy(segs[0])
    outer.update({"id": nid(), "material_id": vid["id"], "extra_material_refs": [dr["id"]] + refs,
                  "source_timerange": {"start": 0, "duration": total}, "target_timerange": {"start": 0, "duration": total},
                  "volume": 1.0, "last_nonzero_volume": 1.0, "speed": 1.0,
                  "clip": {"scale": {"x": 1.0, "y": 1.0}, "transform": {"x": 0.0, "y": 0.0}, "flip": {}},
                  "common_keyframes": [], "keyframe_refs": []})
    first = tr["segments"].index(segs[0])
    tr["segments"][first:first + len(segs)] = [outer]
    sd = root / "subdraft" / sub_id
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "draft_content.json").write_text(json.dumps(sub, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    cfg = dict(tpl["sub_config"])
    now = int(time.time())
    cfg.update({"id": sub_id, "project_id": sub_id, "name": name, "rough_cut_duration": total,
                "create_time": now, "import_time_ms": now * 1000})
    (sd / "sub_draft_config.json").write_text(json.dumps(cfg, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if (root / "draft_cover.jpg").exists():
        shutil.copy2(root / "draft_cover.jpg", sd / "draft_cover.jpg")
    return outer


def subtitles(info):
    """所有字幕轨的 (开始秒, 文字)。只认 type=subtitle：标题等包装字不算（「流量在哪」标题会和字幕撞）；
    用户在剪映里调速后字幕可能被拆到两条轨上（10-22 切4），所以不能只取最长那条。"""
    M = {m["id"]: m for m in info["materials"]["texts"]}
    out = [(span(s)[0], json.loads(M[s["material_id"]]["content"])["text"]) for t in info["tracks"] if t["type"] == "text"
           for s in t["segments"] if M.get(s["material_id"], {}).get("type", "subtitle") == "subtitle"]
    return sorted(out)


def hook_seconds(cfg, subs):
    """hook_end 可以写秒数，也可以写开头最后一句字幕的开头文字（取下一句开始的时刻）。"""
    h = cfg.get("hook_end", 0)
    if isinstance(h, str):
        hit = [t for t, x in subs if x.startswith(h)]
        if not hit:
            sys.exit(f"hook_end「{h}」没匹配到字幕")
        nxt = [t for t, _ in subs if t > hit[0] + 0.01]
        return nxt[0] if nxt else hit[0]
    return h


def set_soft(cfg):
    """低码率素材（如 1080p/3.5Mbps 竖拍）放大 >1.1 会糊：开头 1.10→1.00→1.05、金句 1.08、长段 1.04。"""
    global OPEN, PUNCH, EASE, LONG_PUSH
    if cfg.get("soft"):
        OPEN, PUNCH, EASE, LONG_PUSH = dict(start=1.10, low=1.00, end=1.05, snap=0.4), 1.08, 1.08, 1.04
    else:
        OPEN, PUNCH, EASE, LONG_PUSH = dict(OPEN0), PUNCH0, EASE0, LONG_PUSH0


def whole_compound(info, segs, M):
    """主轨就是一整条复合片段（jy_finish / jy_loud 包的音量复合片段）时返回子草稿，否则 None。"""
    if len(segs) != 1:
        return None
    dr = next((M[r][1] for r in segs[0].get("extra_material_refs", []) if M.get(r, ("",))[0] == "drafts"), None)
    if dr is None or span(segs[0])[1] < info["duration"] / US - 0.05:
        return None
    return dr["draft"]


def plan_inner(info, cfg, sub, outer):
    """运镜打在整条复合片段里面的跳切上（外层可能变速：外层时间 × speed = 里面时间）。
    开头不再另包复合片段，而是让开头几段按同一条曲线接力：第一段 start→snap 缓到 low，之后线性慢推到 end。"""
    sp = outer.get("speed") or 1.0
    segs = sorted(next(t for t in sub["tracks"] if t["type"] == "video")["segments"], key=lambda s: span(s)[0])
    subs = subtitles(info)
    BASE.update(framing(segs))
    for s in segs:
        reset_cam(s)
    log = []
    end = max(4.0, hook_seconds(cfg, subs)) * sp
    opening = [s for s in segs if span(s)[0] < end - 0.3 * sp]
    end = span(opening[-1])[1]

    def f(t):
        if t <= OPEN["snap"]:
            return OPEN["start"]
        return OPEN["low"] + (OPEN["end"] - OPEN["low"]) * (t - OPEN["snap"]) / max(end - OPEN["snap"], 0.01)
    for i, s in enumerate(opening):
        a, b = span(s)
        pts = [(0, OPEN["start"], 0.42), (OPEN["snap"], OPEN["low"], 0.4), (b - a, f(b), None)] \
            if i == 0 and b - a > OPEN["snap"] + 0.1 else [(0, f(a), None), (b - a, f(b), None)]
        set_zoom(s, pts[0][1])
        s["common_keyframes"].append(bkf(pts))
    log.append(f"整条复合片段，打在里面：开头 0–{end / sp:.1f}s（{len(opening)} 段）{OPEN['start']} → 0.4s {OPEN['low']} → {OPEN['end']}")
    rest = [s for s in segs if s not in opening]
    done = set()
    for key in cfg.get("keys", []):
        hit = [t for t, x in subs if x.startswith(key)]
        if len(hit) != 1:
            sys.exit(f"金句「{key}」匹配到 {len(hit)} 条字幕")
        t = hit[0] * sp
        s = next((x for x in rest if abs(span(x)[0] - t) <= 0.25 * sp), None) \
            or next((x for x in rest if span(x)[0] <= t < span(x)[1] - 0.3), None)
        if s is None:
            log.append(f"⚠ 「{key}」在开头里，跳过")
            continue
        a, b = span(s)
        if abs(t - a) <= 0.25 * sp:
            set_zoom(s, PUNCH)
            log.append(f"{a / sp:6.2f}s 跳切推近 {PUNCH}「{key}」")
        else:
            r = t - a
            s["common_keyframes"].append(bkf([(0, 1.0, None), (r, 1.0, 0.42), (min(r + 0.4, b - a), EASE, 0.42)]
                                            + ([(b - a, EASE, None)] if r + 0.4 < b - a else [])))
            log.append(f"{t / sp:6.2f}s 段内缓推 {EASE}「{key}」")
        done.add(id(s))
    n = 0
    for s in rest:
        a, b = span(s)
        if id(s) not in done and b - a >= LONG_MIN:
            s["common_keyframes"].append(bkf([(0, 1.0, None), (b - a, LONG_PUSH, None)]))
            n += 1
    log.append(f"长段慢推 {n} 段 → {LONG_PUSH}")
    return log


def plan(info, cfg, root, dry):
    tr = next(t for t in info["tracks"] if t["type"] == "video")
    segs = sorted(tr["segments"], key=lambda s: span(s)[0])
    M = index(info)
    sub = whole_compound(info, segs, M)
    if sub is not None:
        return plan_inner(info, cfg, sub, segs[0]), sub
    log = []
    first_is_compound = any(M.get(r, ("",))[0] == "drafts" for r in segs[0].get("extra_material_refs", []))
    lim = max(4.0, hook_seconds(cfg, subtitles(info)) - 0.3)
    opening = [s for s in segs if span(s)[0] < lim]
    rest = [s for s in segs if span(s)[0] >= lim]
    BASE.update(framing([s for s in segs if not any(M.get(r, ("",))[0] == "drafts" for r in s.get("extra_material_refs", []))]))
    for s in segs:
        if not first_is_compound or s is not segs[0]:
            reset_cam(s)
    end = span(opening[-1])[1]
    if first_is_compound:
        log.append("开头已是复合片段，重打关键帧")
        outer = segs[0]
        end = span(outer)[1]
    elif not dry:
        outer = make_compound(info, root, opening, "开头运镜")
    else:
        outer = None
    pts = [(0, OPEN["start"], 0.42), (OPEN["snap"], OPEN["low"], 0.4), (end, OPEN["end"], None)]
    if outer is not None:   # 复合片段是整画布，里面的片段保留原构图，外层缩放按 1 算
        outer["clip"]["scale"] = {"x": OPEN["start"], "y": OPEN["start"]}
        outer["clip"]["transform"] = {"x": 0.0, "y": 0.0}
        outer["common_keyframes"] = [k for k in outer.get("common_keyframes") or [] if k["property_type"] not in CAM_PROPS]
        outer["common_keyframes"].append(kf("KFTypeScaleX", pts))
    log.append(f"开头 0–{end:.2f}s（{len(opening)} 段）复合片段：{OPEN['start']} → 0.4s {OPEN['low']} → {end:.1f}s {OPEN['end']}")
    subs = subtitles(info)
    done = set()
    for key in cfg.get("keys", []):
        hit = [t for t, x in subs if x.startswith(key)]
        if len(hit) != 1:
            sys.exit(f"金句「{key}」匹配到 {len(hit)} 条字幕")
        t = hit[0]
        s = next((x for x in rest if abs(span(x)[0] - t) <= 0.25), None) \
            or next((x for x in rest if span(x)[0] <= t < span(x)[1] - 0.3), None)   # 先找正好落在跳切上的段
        if s is None:
            log.append(f"⚠ 「{key}」在开头复合片段里，跳过")
            continue
        a, b = span(s)
        if abs(t - a) <= 0.25:
            set_zoom(s, PUNCH)
            log.append(f"{a:6.2f}s 跳切推近 {PUNCH}「{key}」")
        else:
            r = t - a
            s["common_keyframes"].append(bkf([(0, 1.0, None), (r, 1.0, 0.42), (min(r + 0.4, b - a), EASE, 0.42)]
                                            + ([(b - a, EASE, None)] if r + 0.4 < b - a else [])))
            log.append(f"{t:6.2f}s 段内缓推 {EASE}「{key}」")
        done.add(id(s))
    for s in rest:
        a, b = span(s)
        if id(s) not in done and b - a >= LONG_MIN:
            s["common_keyframes"].append(bkf([(0, 1.0, None), (b - a, LONG_PUSH, None)]))
            log.append(f"{a:6.2f}s 长段慢推 {b - a:.1f}s → {LONG_PUSH}")
    return log, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    root = resolve(spec["draft"]).parent
    pf = root / "Timelines" / "project.json"
    tls = {t["name"]: t["id"] for t in json.loads(pf.read_text(encoding="utf-8"))["timelines"]} if pf.exists() else {}
    main_id = json.loads(decrypt_text((root / "draft_info.json").read_text(encoding="utf-8")))["id"]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for cfg in spec["timelines"]:
        tid = tls[cfg["timeline"]] if cfg.get("timeline") else main_id
        f = root / "Timelines" / tid / "draft_info.json"
        info = json.loads(decrypt_text(f.read_text(encoding="utf-8")))
        print(f"▶ {cfg.get('timeline', root.name)}")
        set_soft({**spec, **cfg})
        log, sub = plan(info, cfg, root, a.dry_run)
        for line in log:
            print("   " + line)
        if a.dry_run:
            continue
        bak = root / f".jy_backup_{stamp}" / tid
        bak.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, bak / "draft_info.json")
        enc = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
        for fn in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
            if (f.parent / fn).exists():
                (f.parent / fn).write_text(enc, encoding="utf-8")
        if tid == main_id:   # 主时间线在根目录还有一份
            for fn in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
                if (root / fn).exists():
                    (root / fn).write_text(enc, encoding="utf-8")
        if sub is not None:   # 运镜打在复合片段里面：子草稿文件也要写
            sf = root / "subdraft" / sub["id"] / "draft_content.json"
            if sf.exists():
                shutil.copy2(sf, bak / f"sub_{sub['id']}.json")
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text(json.dumps(sub, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        json.loads(decrypt_text(f.read_text(encoding="utf-8")))
        print(f"   ✅ 已写入（备份 .jy_backup_{stamp}/{tid}）")


if __name__ == "__main__":
    main()
