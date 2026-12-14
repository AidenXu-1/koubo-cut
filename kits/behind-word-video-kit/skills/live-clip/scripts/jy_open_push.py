#!/usr/bin/env python3
"""
开头运镜：YouTuber 式的开头慢推——前几秒人物画面连续轻微放大（跨跳切连续，不回弹），缓出停住，
放大中心对准人脸（人脸位置不动，四周往外推）。正片从开头结束处起回到原大小。

用法：
  python3 jy_open_push.py <草稿> [--dur 4.2] [--amount 0.10] [--face -0.18,0.20] [--copy-as 新草稿名] [--force]
  --dur     推多长（秒），默认跟开头标题一样 4.2 秒
  --amount  推到多大：1.0 → 1+amount
  --face    人脸中心（剪映坐标：中心 0，右/上为正，边缘 ±1）
  --copy-as 不改原草稿，复制成新草稿再加（试看用）
写入前必须退出剪映。主轨开头片段已有缩放/位置关键帧的会覆盖这几项。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import shutil
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "jianying-draft/scripts"))
from jy import decrypt_text, encrypt_text, resolve  # noqa: E402
from jy_cut import write_draft, register  # noqa: E402
from jy_tighten import user_touched  # noqa: E402

US = 1_000_000
STEP = 0.25   # 关键帧间隔（秒）：剪映关键帧是线性的，用密一点的点拼出缓出曲线


def nid():
    return str(uuid.uuid4()).upper()


def kf(prop, pts):
    out = {"id": nid(), "material_id": "", "property_type": prop, "keyframe_list": []}
    for t, v in pts:
        k = {"id": nid(), "left_control": {"x": 0.0, "y": 0.0}, "right_control": {"x": 0.0, "y": 0.0}, "values": [v]}
        if t > 0:
            k["time_offset"] = int(round(t * US))
        out["keyframe_list"].append(k)
    return out


def ease_out(u):
    return 1 - (1 - u) ** 3


def apply(d, dur, amount, fx, fy):
    main = next(t for t in d["tracks"] if t["type"] == "video")
    n = 0
    for s in main["segments"]:
        a = s["target_timerange"].get("start", 0) / US
        L = s["target_timerange"]["duration"] / US
        if a >= dur:
            break
        b = min(a + L, dur)
        ts = [a]
        while ts[-1] + STEP < b:
            ts.append(ts[-1] + STEP)
        ts.append(b)
        sc = [1 + amount * ease_out(t / dur) for t in ts]
        if b < a + L:          # 推完停住，片段剩下的部分保持最大
            ts.append(a + L)
            sc.append(sc[-1])
        rel = [t - a for t in ts]
        s0 = sc[0]
        s["clip"]["scale"] = {"x": s0, "y": s0}
        s["clip"]["transform"] = {"x": -(s0 - 1) * fx, "y": -(s0 - 1) * fy}
        keep = [k for k in s.get("common_keyframes") or []
                if k["property_type"] not in ("KFTypeScaleX", "KFTypeScaleY", "KFTypePositionX", "KFTypePositionY")]
        s["common_keyframes"] = keep + [
            kf("KFTypeScaleX", list(zip(rel, sc))),
            kf("KFTypePositionX", [(r, -(v - 1) * fx) for r, v in zip(rel, sc)]),
            kf("KFTypePositionY", [(r, -(v - 1) * fy) for r, v in zip(rel, sc)]),
        ]
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--dur", type=float, default=4.2)
    ap.add_argument("--amount", type=float, default=0.10)
    ap.add_argument("--face", default="-0.18,0.20")
    ap.add_argument("--copy-as")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    fx, fy = (float(x) for x in a.face.split(","))
    main_f = resolve(a.draft)
    raw = main_f.read_text(encoding="utf-8")
    d = json.loads(decrypt_text(raw))
    n = apply(d, a.dur, a.amount, fx, fy)
    if a.copy_as:
        dst, draft_id, meta = write_draft(main_f.parent, d, a.copy_as, raw)
        register(main_f.parent.parent, [(main_f.parent.name, dst, draft_id, meta)])
        print(f"✅ 新草稿 {dst.name}：开头 {a.dur}s 推到 {1 + a.amount:.2f}，{n} 段加了关键帧，人脸中心 ({fx}, {fy})")
        return
    dst = main_f.parent
    if user_touched(dst) and not a.force:
        sys.exit(f"⛔ {dst.name} 被剪映保存过，确认后加 --force（只改开头几段的缩放/位置）")
    bak = dst / f".jy_backup_{time.strftime('%Y%m%d-%H%M%S')}"
    bak.mkdir(exist_ok=True)
    shutil.copy2(main_f, bak / "draft_info.json")
    enc = encrypt_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    for p in [dst, dst / "Timelines" / d["id"]]:
        for fn in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
            if (p / fn).exists():
                (p / fn).write_text(enc, encoding="utf-8")
    (dst / ".jy_last_write").write_text(f"{main_f.stat().st_size}:{main_f.stat().st_mtime_ns}")
    print(f"✅ {dst.name}：开头 {a.dur}s 推到 {1 + a.amount:.2f}，{n} 段（备份 {bak.name}）")


if __name__ == "__main__":
    main()
