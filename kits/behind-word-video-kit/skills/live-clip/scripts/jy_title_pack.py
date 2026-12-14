#!/usr/bin/env python3
"""
轻包装：照用户亲手包装的那条切片（模板草稿），把同一套包装套到其他切片上。

模板里取的东西（2026-10-11 用户包装「示例_题字模板」）：
  - 黑透：上下两条全程的黑色渐变矩形（sticker/shape），沉浸感 + 托住字幕。之后的切片固定要有。
  - 开头标题：两行猴尊宋体（第一行白字、第二行白→淡黄渐变），一个 Cherolina 英文词，入场「扭曲模糊」。
    默认放画面上方，只留开头几秒（2026-11-03 起：用户两次把常驻改成只到开头 3.6s/7.5s）；
    "title_end": 秒数（本草稿时间线上，默认 8.85 = 1.18 倍速后 7.5s），写 0 = 常驻到片尾；
    spec 或 target 里 "title_top": false 退回模板位置、只在开头出现。
  - 两声快门音效，卡在两行标题出现的时刻。
  - 主轨每段开剪映「降噪」（realtime_denoise）。

用法：
  python3 jy_title_pack.py spec.json [--dry-run] [--force]
spec.json：
{
 "template": "示例_题字模板",
 "targets": [
   {"draft": "示例_口播第二条", "line1": "为什么程序员", "line2": "太好被代替？", "en": "Replaceable"}
 ]
}
合集（多时间线）：target 里加 "timeline": "时间线名"，draft 写合集名，只改那条时间线。
只往目标草稿里**加层**（就地写，先备份到 .jy_backup_时间戳/），用户在剪映里的其他修改都保留。
目标草稿里已有黑透 / 标题（按模板素材名识别）时跳过，不会叠两层。写入前必须退出剪映。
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

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "jianying-draft/scripts"))
from jy import decrypt_text, encrypt_text, resolve  # noqa: E402
from jy_tighten import user_touched  # noqa: E402

FONT_TITLE = "猴尊宋体"
FONT_EN = "Cherolina"
TOP_L1, TOP_L2, TOP_EN_Y = (0.0, 0.756), (0.0, 0.596), 0.526   # 两行中心对齐在 x=0（2026-11-04 用户在 1103合集01、1030v2/02 里都改成 0；原 -0.052/-0.012）
TOP_EN_X0 = -0.012                                              # 英文位置仍按旧第二行中心算（用户 01 里没动英文）
TOP_EN_PER = 0.44 / 7                                                # 第二行 7 个字宽时英文在中心右边 .44


def width(text):
    return sum(0.5 if c.isascii() and c.isalnum() or c in ".-+%" else 1 for c in text)


def nid():
    return str(uuid.uuid4()).upper()


def load(name):
    f = resolve(name)
    return f, json.loads(decrypt_text(f.read_text(encoding="utf-8")))


def index(d):
    M = {}
    for k, v in d["materials"].items():
        if isinstance(v, list):
            for m in v:
                if isinstance(m, dict) and "id" in m:
                    M[m["id"]] = (k, m)
    return M


def load_target(tg):
    """返回 (要写的主文件, info, 草稿目录, 是否主时间线)。指定 timeline 时读 Timelines/<id>/draft_info.json。"""
    f, d = load(tg["draft"])
    if not tg.get("timeline"):
        return f, d, f.parent, True
    root = f.parent
    pj = json.loads((root / "Timelines" / "project.json").read_text(encoding="utf-8"))
    tid = next((t["id"] for t in pj["timelines"] if t["name"] == tg["timeline"]), None)
    if tid is None:
        sys.exit(f"{root.name} 里没有时间线「{tg['timeline']}」")
    tf = root / "Timelines" / tid / "draft_info.json"
    return tf, json.loads(decrypt_text(tf.read_text(encoding="utf-8"))), root, tid == pj.get("main_timeline_id")


def font_of(m):
    try:
        return json.loads(m["content"])["styles"][0]["font"]["path"]
    except Exception:
        return ""


def pick_template(d):
    """从模板草稿里找出：黑透 sticker 轨、两行标题 + 英文的文字轨、快门音效轨、降噪素材。"""
    M = index(d)
    shapes, titles, en, sfx = [], [], None, []
    for t in d["tracks"]:
        for s in t["segments"]:
            k, m = M.get(s["material_id"], (None, None))
            if k == "shapes":
                shapes.append((t, s))
            elif k == "texts" and FONT_EN in font_of(m):
                en = (t, s)
            elif k == "texts" and FONT_TITLE in font_of(m) and s["target_timerange"].get("start", 0) < 2_000_000:
                titles.append((t, s))
            elif t["type"] == "audio" and s["target_timerange"].get("start", 0) < 3_000_000:
                sfx.append((t, s))
    titles.sort(key=lambda x: x[1]["target_timerange"].get("start", 0))
    sfx.sort(key=lambda x: x[1]["target_timerange"].get("start", 0))
    den = d["materials"].get("realtime_denoises") or []
    if len(shapes) != 2 or len(titles) != 2 or not en:
        sys.exit(f"模板里没找齐：黑透 {len(shapes)}/2、标题 {len(titles)}/2、英文 {'有' if en else '无'}")
    return M, shapes, titles, en, sfx, (den[0] if den else None)


def set_text(m, text):
    c = json.loads(m["content"])
    c["text"] = text
    for st in c.get("styles", []):
        st["range"] = [0, len(text)]
    m["content"] = json.dumps(c, ensure_ascii=False, separators=(",", ":"))


def clone_seg(tM, d, seg, text=None):
    """深拷贝模板片段 + 它引用的素材（换新 id）放进目标草稿。"""
    s = copy.deepcopy(seg)
    s["id"] = nid()
    kind, m = tM[seg["material_id"]]
    m = copy.deepcopy(m)
    m["id"] = nid()
    if text is not None:
        set_text(m, text)
    d["materials"].setdefault(kind, []).append(m)
    s["material_id"] = m["id"]
    refs = []
    for r in seg.get("extra_material_refs", []):
        if r in tM:
            rk, rm = tM[r]
            rm = copy.deepcopy(rm)
            rm["id"] = nid()
            d["materials"].setdefault(rk, []).append(rm)
            refs.append(rm["id"])
    s["extra_material_refs"] = refs
    return s


def new_track(t, segs):
    nt = {k: copy.deepcopy(v) for k, v in t.items() if k != "segments"}
    nt["id"] = nid()
    nt["segments"] = segs
    return nt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="目标草稿被剪映保存过也照样写（只加层，不覆盖用户修改）")
    a = ap.parse_args()
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    if spec.get("template"):
        _, tpl = load(spec["template"])
    else:
        here = Path(__file__).resolve()
        tpl = json.loads((here.parents[1] / "presets/title_template.json").read_text(encoding="utf-8")
                         .replace("__HOME__", str(Path.home())).replace("__KIT_SFX__", str(here.parents[2] / "behind-word-viz/assets/sfx")))
    tM, shapes, titles, en, sfx, den = pick_template(tpl)
    print(f"模板：黑透 2 条、标题「{json.loads(tM[titles[0][1]['material_id']][1]['content'])['text']}／"
          f"{json.loads(tM[titles[1][1]['material_id']][1]['content'])['text']}」、英文、快门 {len(sfx)} 声、降噪 {'有' if den else '无'}")
    for tg in spec["targets"]:
        for k in ("line1", "line2"):   # 问号用英文的，方便两行居中对齐（2026-11-04 用户要求）
            tg[k] = tg[k].replace("？", "?").replace("！", "!")
        main_f, d, dst, is_main = load_target(tg)
        label = f"{dst.name} / {tg['timeline']}" if tg.get("timeline") else dst.name
        total = d["duration"]
        M = index(d)
        if any(k == "shapes" for k, _ in M.values()):
            print(f"· {label}：已有黑透/形状，跳过")
            continue
        new_tracks_v, new_tracks_t, new_tracks_a = [], [], []
        # 黑透：全程
        for t, s in shapes:
            c = clone_seg(tM, d, s)
            c["target_timerange"] = {"start": 0, "duration": total}
            new_tracks_v.append(new_track(t, [c]))
        # 标题两行 + 英文：放画面上方常驻到片尾（2026-10-22 用户要求「开头的标题字都放上面常驻」）；
        # 默认位置。spec 里 "title_top": false 退回模板位置、只在开头出现。
        top = tg.get("title_top", spec.get("title_top", True))
        t_end = tg.get("title_end", spec.get("title_end", 8.85))
        t_end = min(total, int(t_end * 1e6)) if t_end else total
        for (t, s), text, pos in zip(titles, (tg["line1"], tg["line2"]), (TOP_L1, TOP_L2)):
            c = clone_seg(tM, d, s, text)
            if top:
                c["clip"]["transform"] = {"x": pos[0], "y": pos[1]}
                a0 = c["target_timerange"].get("start", 0)
                c["target_timerange"] = {"start": a0, "duration": t_end - a0}
            else:
                n0 = len(json.loads(tM[s["material_id"]][1]["content"])["text"])
                if len(text) > n0 and c["clip"]["transform"]["x"] > 0:   # 字多了往左收，别出右边
                    c["clip"]["transform"]["x"] -= 0.06 * (len(text) - n0)
            new_tracks_t.append(new_track(t, [c]))
        t, s = en
        c = clone_seg(tM, d, s, tg.get("en", "").lower())
        if top:   # 英文压在第二行右下角：第二行越宽越往右
            c["clip"]["transform"] = {"x": round(TOP_EN_X0 + min(TOP_EN_PER * width(tg["line2"]), 0.45), 3), "y": TOP_EN_Y}
            a0 = c["target_timerange"].get("start", 0)
            c["target_timerange"] = {"start": a0, "duration": t_end - a0}
        new_tracks_t.append(new_track(t, [c]))
        for t, s in sfx:
            new_tracks_a.append(new_track(t, [clone_seg(tM, d, s)]))
        # 降噪：主轨每段
        nden = 0
        if den and tg.get("denoise", True):
            main_tr = next(t for t in d["tracks"] if t["type"] == "video")
            for s in main_tr["segments"]:
                if any(M.get(r, ("",))[0] == "realtime_denoises" for r in s.get("extra_material_refs", [])):
                    continue
                m = copy.deepcopy(den)
                m["id"] = nid()
                d["materials"].setdefault("realtime_denoises", []).append(m)
                s.setdefault("extra_material_refs", []).append(m["id"])
                nden += 1
        # 轨道顺序照模板：主视频 → 黑透 → 原有文字（字幕）→ 标题 → 原有音频 → 快门
        vids = [t for t in d["tracks"] if t["type"] == "video"]
        rest = [t for t in d["tracks"] if t["type"] not in ("video", "audio")]
        auds = [t for t in d["tracks"] if t["type"] == "audio"]
        d["tracks"] = vids + new_tracks_v + rest + new_tracks_t + auds + new_tracks_a
        print(f"· {label}：黑透 2 条全程 {total / 1e6:.1f}s、标题「{tg['line1']}／{tg['line2']}」+「{tg.get('en', '')}」、"
              f"快门 {len(sfx)} 声、降噪 {nden} 段")
        if a.dry_run:
            continue
        if user_touched(dst) and not a.force:
            print(f"  ⛔ 被剪映保存过（用户可能改过）。本脚本只加层、不覆盖修改，确认后加 --force")
            continue
        bak = dst / f".jy_backup_{time.strftime('%Y%m%d-%H%M%S')}" / (d["id"] if tg.get("timeline") else "")
        bak.mkdir(parents=True, exist_ok=True)
        shutil.copy2(main_f, bak / "draft_info.json")
        enc = encrypt_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
        for p in ([dst] if is_main else []) + [dst / "Timelines" / d["id"]]:
            for fn in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
                if (p / fn).exists():
                    (p / fn).write_text(enc, encoding="utf-8")
        json.loads(decrypt_text(main_f.read_text(encoding="utf-8")))
        (dst / ".jy_last_write").write_text(f"{main_f.stat().st_size}:{main_f.stat().st_mtime_ns}")
        print(f"  ✅ 已写入（原文件备份在 {bak.name}）")


if __name__ == "__main__":
    main()
