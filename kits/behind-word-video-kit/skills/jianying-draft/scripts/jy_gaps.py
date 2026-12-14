#!/usr/bin/env python3
"""
查（并补）主画面的黑屏空隙：用户在剪映里关着「主轨磁吸」删东西、或者删的是叠加轨上的主机位内容时，
后面的片段不会往前补，留下黑屏无声的洞，字幕可能还挂在洞里。

用法：
  python3 jy_gaps.py <草稿> [--timeline 时间线名] [--fix] [--min 0.04]

- 主画面 = 第 0 条视频轨 + 其他「素材全部和第 0 轨同文件夹、同扩展名」、且多数片段有声音的视频轨（多机位草稿常把后半段主机位挪到叠加轨；静音的其他机位不算）。
- 报告：主画面空隙（≥ --min 秒）、主画面重叠（两段主机位同时出声）、挂在空隙里的字幕、叠加轨 0<间隔≤70ms 的小空隙（闪烁）。
- --fix：所有轨道一起波纹补位（空隙里的叠加片段/字幕删掉，跨边界的裁掉），再把 ≤2µs 的取整缝合上。
  写回前备份到 草稿/.jy_backup_gaps_时间戳/，多时间线草稿只改指定那条（主时间线同时更新根目录副本和 tm_duration）。
  重叠不自动处理（要判断留哪段），只报告。
写入前请先关闭剪映。补完务必在接口处回听（jy_render.py）。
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
from jy_cut import is_encrypted  # noqa: E402

US = 1_000_000
TL_FILES = ("draft_info.json", "draft_info.json.bak", "template-2.tmp")
st = lambda s: s["target_timerange"].get("start", 0)  # noqa: E731
en = lambda s: st(s) + s["target_timerange"]["duration"]  # noqa: E731


def load(p: Path):
    raw = p.read_text(encoding="utf-8")
    return json.loads(decrypt_text(raw) if is_encrypted(p) else raw)


def timeline_dir(draft: Path, name):
    pf = draft / "Timelines" / "project.json"
    if not pf.exists():
        return None, True
    pj = json.loads(pf.read_text(encoding="utf-8"))
    tls = [t for t in pj["timelines"] if not t.get("is_marked_delete")]
    if name is None:
        t = next(t for t in tls if t["id"] == pj["main_timeline_id"])
    else:
        hit = [t for t in tls if t["name"] == name]
        if not hit:
            sys.exit(f"没有时间线「{name}」，现有：{[t['name'] for t in tls]}")
        t = hit[0]
    return draft / "Timelines" / t["id"], t["id"] == pj["main_timeline_id"]


def base_tracks(d):
    vids = {m["id"]: m.get("path", "") for m in d["materials"].get("videos", [])}
    tr = [t for t in d["tracks"] if t["type"] == "video"]
    if not tr:
        return []
    # 主机位按「文件夹 + 扩展名」认：大疆分段录制的后几个文件常只出现在叠加轨上
    key = lambda mid: (str(Path(vids.get(mid, "")).parent), Path(vids.get(mid, "")).suffix.lower())  # noqa: E731
    main = {key(s["material_id"]) for s in tr[0]["segments"]}
    # 再要求这条轨大多数片段有声音：静音叠在上面的其他机位（近景常和主机位放同一个文件夹）不算主画面
    loud = lambda t: sum((s.get("volume", 1) or 0) > 0 for s in t["segments"]) * 2 >= len(t["segments"])  # noqa: E731
    return [i for i, t in enumerate(d["tracks"]) if t["type"] == "video" and t.get("segments")
            and all(key(s["material_id"]) in main for s in t["segments"]) and (i == 0 or loud(t))]


def analyse(d, min_gap):
    bi = base_tracks(d)
    segs = sorted((st(s), en(s)) for i in bi for s in d["tracks"][i]["segments"])
    gaps, overlaps, cur = [], [], 0
    for a, b in segs:
        if a - cur >= min_gap * US:
            gaps.append((cur, a))
        elif cur - a > 40_000:
            overlaps.append((a, min(cur, b)))
        cur = max(cur, b)
    orphans = []
    for t in d["tracks"]:
        if t["type"] != "text":
            continue
        for s in t.get("segments", []):
            m = (st(s) + en(s)) / 2
            if any(a <= m < b for a, b in gaps):
                orphans.append(s)
    tiny = 0
    for i, t in enumerate(d["tracks"]):
        if t["type"] != "video" or i in bi:
            continue
        ss = sorted(t["segments"], key=st)
        tiny += sum(0 < st(y) - en(x) <= 70_000 for x, y in zip(ss, ss[1:]))
    return bi, gaps, overlaps, orphans, tiny


def ripple(d, a, b):
    """删掉目标区间 [a,b)，所有轨道往前补位。"""
    L = b - a
    for t in d["tracks"]:
        new = []
        for s in t.get("segments", []):
            s0, s1 = st(s), en(s)
            if s1 <= a:
                new.append(s)
            elif s0 >= b:
                s["target_timerange"]["start"] = s0 - L
                new.append(s)
            elif s0 >= a and s1 <= b:
                continue
            elif s0 < a and s1 > b:  # 跨过整个空隙：只缩短（空隙里本来就是同一段的中间，按删除处理会错位，这种情况不该出现在主画面）
                s["target_timerange"]["duration"] = s1 - s0 - L
                if s.get("source_timerange") and t["type"] != "text":
                    s["source_timerange"]["duration"] = round((s1 - s0 - L) * (s.get("speed") or 1.0))
                new.append(s)
            elif s0 < a:  # 尾巴伸进空隙：裁掉尾巴
                s["target_timerange"]["duration"] = a - s0
                if s.get("source_timerange") and t["type"] != "text":
                    s["source_timerange"]["duration"] = round((a - s0) * (s.get("speed") or 1.0))
                new.append(s)
            else:  # 头伸进空隙：裁掉头，挪到 a
                cut = b - s0
                if s.get("source_timerange") and t["type"] != "text":
                    sr = s["source_timerange"]
                    sp = s.get("speed") or 1.0
                    sr["start"] = sr.get("start", 0) + round(cut * sp)
                    sr["duration"] = round((s1 - b) * sp)
                s["target_timerange"] = {"start": a, "duration": s1 - b}
                new.append(s)
        t["segments"] = [x for x in new if x["target_timerange"]["duration"] >= 2000]
        t["segments"].sort(key=st)
    d["duration"] -= L


def seal(d):
    n = 0
    for t in d["tracks"]:
        ss = sorted(t.get("segments", []), key=st)
        for x, y in zip(ss, ss[1:]):
            g = st(y) - en(x)
            if 0 < g <= 2:
                x["target_timerange"]["duration"] += g
                n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("--timeline")
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--min", type=float, default=0.04, help="主画面空隙至少多少秒才算（默认 0.04）")
    a = ap.parse_args()
    draft = resolve(a.draft).parent.resolve()
    tdir, is_main = timeline_dir(draft, a.timeline)
    src = (tdir or draft) / "draft_info.json"
    d = load(src)
    bi, gaps, overlaps, orphans, tiny = analyse(d, a.min)
    tc = lambda t: f"{int(t / US // 60)}:{t / US % 60:05.2f}"  # noqa: E731
    print(f"{draft.name} / {a.timeline or '主时间线'}  {d['duration'] / US:.1f}s  主画面轨 {bi}")
    for x, y in gaps:
        print(f"  黑屏 {tc(x)}–{tc(y)}  {(y - x) / US:.2f}s")
    for x, y in overlaps:
        print(f"  ⚠ 重叠 {tc(x)}–{tc(y)}  {(y - x) / US:.2f}s（两段主机位同时出声，需人工判断）")
    tm = {m["id"]: m for m in d["materials"].get("texts", [])}
    for s in orphans:
        print(f"  空隙里的字幕 {tc(st(s))} {json.loads(tm[s['material_id']]['content']).get('text', '')}")
    print(f"  黑屏 {len(gaps)} 处  重叠 {len(overlaps)} 处  叠加轨 ≤70ms 小空隙 {tiny} 处")
    if not a.fix or not gaps:
        return
    for x, y in reversed(gaps):
        ripple(d, x, y)
    sealed = seal(d)
    bak = draft / f".jy_backup_gaps_{time.strftime('%Y%m%d-%H%M%S')}"
    bak.mkdir()
    targets = [(tdir or draft) / f for f in TL_FILES]
    if is_main and tdir:
        targets += [draft / f for f in TL_FILES]
    targets = [p for p in targets if p.exists()]
    for p in targets + [draft / "draft_meta_info.json"]:
        if p.exists():
            shutil.copy2(p, bak / f"{p.parent.name[:8]}_{p.name}")
    enc = encrypt_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    for p in targets:
        p.write_text(enc, encoding="utf-8")
    mf = draft / "draft_meta_info.json"
    if is_main and mf.exists():
        em = is_encrypted(mf)
        meta = load(mf)
        meta["tm_duration"] = d["duration"]
        s = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        mf.write_text(encrypt_text(s) if em else s, encoding="utf-8")
    assert load(targets[0])["duration"] == d["duration"]
    print(f"✅ 已补 {len(gaps)} 处，合上取整缝 {sealed} 处 → {d['duration'] / US:.1f}s（备份 {bak.name}）")


if __name__ == "__main__":
    main()
