#!/usr/bin/env python3
"""
整条草稿统一变速，生成一个新草稿（原草稿不动）。

用法：
  python3 jy_speed.py <源草稿> <新草稿名> 1.2 [--dry-run]

所有轨道（主轨、画中画/多机位叠加轨、字幕、文字）的时间都 ÷ 倍速，再吸附到 30fps 帧格。
每条轨道用的是同一套换算，原来对齐的叠加轨变速后照样对齐；片段起点吸附挪了多少，
素材入点就跟着挪多少，所以画面和声音不会因为吸附错开（误差 ≤ 1 帧）。
- 视频/音频片段：segment.speed 和 materials.speeds[].speed 都乘倍速，源区间不变（只按吸附微调）。
  不设 is_tone_modify，剪映默认「声音变调」关闭，即保持原音高。
- 吸附后长度为 0 的片段丢掉（原来不到 1 帧的碎片）；写完自查相邻片段之间有没有 ≤70ms 的空隙。
- 关键帧 time_offset 是片段内的时间，也一起 ÷ 倍速。
写入前请先关闭剪映。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import jy_cut  # noqa: E402
from jy import decrypt_text, resolve  # noqa: E402

FRAME = 1_000_000 / 30


def speed_up(d: dict, sp: float):
    jy_cut.MIN_SEG = 1000  # 复制时保留 1 帧的小段，吸附后再决定去留
    d = jy_cut.build(d, [(0, d["duration"])])
    lk = {m["id"]: (k, m) for k, v in d["materials"].items() if isinstance(v, list)
          for m in v if isinstance(m, dict) and "id" in m}
    snap = lambda t: int(round(t / sp / FRAME) * FRAME)  # noqa: E731
    dropped = 0
    for t in d["tracks"]:
        keep = []
        for s in t["segments"]:
            tr = s["target_timerange"]
            s0 = tr.get("start", 0)
            a, b = snap(s0), snap(s0 + tr["duration"])
            if b <= a:
                dropped += 1
                continue
            if s.get("source_timerange") and t["type"] != "text":
                old = s.get("speed") or 1.0
                src = s["source_timerange"].get("start", 0)
                src2 = max(0, src + round((a * sp - s0) * old))
                dur2 = round((b - a) * sp * old)
                mdur = lk[s["material_id"]][1].get("duration")
                if mdur and src2 + dur2 > mdur:
                    dur2 = mdur - src2
                s["source_timerange"] = {"start": src2, "duration": dur2}
                s["speed"] = old * sp
                for r in s.get("extra_material_refs", []):
                    k, m = lk[r]
                    if k == "speeds":
                        m["speed"] = old * sp
                        m["mode"] = 0
            for kf in s.get("common_keyframes") or []:
                for p in kf.get("keyframe_list", []):
                    p["time_offset"] = round(p.get("time_offset", 0) / sp)
            s["target_timerange"] = {"start": a, "duration": b - a}
            keep.append(s)
        t["segments"] = keep
    d["duration"] = snap(d["duration"])
    return d, dropped


def tiny_gaps(d: dict):
    n = 0
    for t in d["tracks"]:
        if t["type"] == "text":
            continue
        ss = sorted(t["segments"], key=lambda s: s["target_timerange"].get("start", 0))
        for x, y in zip(ss, ss[1:]):
            g = y["target_timerange"].get("start", 0) - x["target_timerange"].get("start", 0) - x["target_timerange"]["duration"]
            n += 0 < g <= 70_000
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("name")
    ap.add_argument("speed", type=float)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    src_file = resolve(a.source)
    raw = src_file.read_text(encoding="utf-8")
    d0 = json.loads(decrypt_text(raw))
    d, dropped = speed_up(d0, a.speed)
    print(f"{d0['duration'] / 1e6:.1f}s → {d['duration'] / 1e6:.1f}s  丢掉不到 1 帧的碎片 {dropped} 段  "
          f"≤70ms 空隙 {tiny_gaps(d)} 处  片段 " + " ".join(f"{t['type']}×{len(t['segments'])}" for t in d["tracks"]))
    if a.dry_run:
        return
    dst, did, meta = jy_cut.write_draft(src_file.parent, d, a.name, raw)
    for p in dst.glob(".jy_backup_*"):  # 别把源草稿的备份一起复制过去
        import shutil
        shutil.rmtree(p, ignore_errors=True)
    jy_cut.register(src_file.parent.parent, [(src_file.parent.name, dst, did, meta)])
    print(f"✅ {dst}")


if __name__ == "__main__":
    main()
