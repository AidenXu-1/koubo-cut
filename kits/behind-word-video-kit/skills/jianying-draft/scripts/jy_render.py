#!/usr/bin/env python3
"""
按时间线渲染一段声音（所有有声的视频/音频轨混在一起，按变速播放），给接口回听用。

用法：
  python3 jy_render.py <草稿> 起秒 止秒 out.wav [--timeline 时间线名] [--asr]

和 jy_check 的区别：jy_check 只渲染第 0 条轨；多机位草稿后半段主机位常在叠加轨上，叠加的有声片段
（比如插进来的演示视频）也要算进去，就用这个。每段按时间线长度补齐/截断，窗口内不累积误差；
音量为 0 的片段不出声。--asr 顺手用 whisper-cli 识别一遍。
whisper 的两个坑：窗口开头几秒常被跳过、句尾「吧。」之后常直接停；听不到某句时先看波形有没有声，别急着判切字。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import os
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from jy import resolve  # noqa: E402
from jy_gaps import load, timeline_dir  # noqa: E402
import jy_audio  # noqa: E402

SR = 16000        # 回听/ASR 够用；做成片预览音轨时传 --sr 48000 --headroom
HEADROOM = False
MODEL = os.path.expanduser("~/.cache/hyperframes/whisper/models/ggml-small.bin")


def atempo(sp):
    f = []
    while sp > 2.0:
        f.append("atempo=2.0")
        sp /= 2.0
    while sp < 0.5:
        f.append("atempo=0.5")
        sp /= 0.5
    f.append(f"atempo={sp:.6f}")
    return ",".join(f)


def render(d, draft: Path, t0, t1):
    mats = {m["id"]: m for k in ("videos", "audios") for m in d["materials"].get(k, [])}
    out = np.zeros(int(round((t1 - t0) * SR)), dtype=np.float32)
    for t in d["tracks"]:
        if t["type"] not in ("video", "audio"):
            continue
        for s in t.get("segments", []):
            vol = s.get("volume", 1)
            m = mats.get(s["material_id"])
            if not vol or not m or not s.get("source_timerange"):
                continue
            a = s["target_timerange"].get("start", 0) / 1e6
            b = a + s["target_timerange"]["duration"] / 1e6
            a2, b2 = max(a, t0), min(b, t1)
            if b2 <= a2:
                continue
            path = jy_audio.real_path(m.get("path", ""), draft)
            if not m.get("path"):  # 复合片段：素材 path 为空，把子草稿声音混成 wav 再读（2026-10-26 补，之前当静音）
                path = jy_audio.seg_audio_path(d, s, draft) or ""
            if not path or not Path(path).exists():
                print(f"  ⚠ 找不到素材 {path}", file=sys.stderr)
                continue
            sp = s.get("speed") or 1.0
            ss = s["source_timerange"].get("start", 0) / 1e6 + (a2 - a) * sp
            r = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{ss:.4f}", "-t", f"{(b2 - a2) * sp + 0.2:.4f}",
                                "-i", path, "-vn", "-map", "0:a:0", "-af", atempo(sp), "-ar", str(SR), "-ac", "1", "-f", "s16le", "-"],
                               capture_output=True)
            x = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) * float(vol)
            i, n = int(round((a2 - t0) * SR)), int(round((b2 - a2) * SR))
            x = x[:max(0, min(n, len(out) - i))]   # 末段四舍五入可能比缓冲多 1 个采样
            out[i:i + len(x)] += x
    if HEADROOM and np.abs(out).max() > 32767:  # 整体压低，不硬削波（预览音轨用）
        out *= 32767 / np.abs(out).max()
    return np.clip(out, -32768, 32767).astype(np.int16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("draft")
    ap.add_argument("t0", type=float)
    ap.add_argument("t1", type=float)
    ap.add_argument("out")
    ap.add_argument("--timeline")
    ap.add_argument("--asr", action="store_true")
    ap.add_argument("--sr", type=int, default=16000)
    ap.add_argument("--headroom", action="store_true", help="超满幅就整体压低而不是削波")
    a = ap.parse_args()
    global SR, HEADROOM
    SR, HEADROOM = a.sr, a.headroom
    p = Path(a.draft)
    if p.suffix == ".json" and p.exists():  # 直接给解密后的 json
        d, draft = json.loads(p.read_text(encoding="utf-8")), p.parent
    else:
        draft = resolve(a.draft).parent.resolve()
        tdir, _ = timeline_dir(draft, a.timeline)
        d = load((tdir or draft) / "draft_info.json")
    y = render(d, draft, a.t0, a.t1)
    with wave.open(a.out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(y.tobytes())
    if a.asr:
        r = subprocess.run(["whisper-cli", "-m", MODEL, "-l", "zh", "-np", "-nt", "--prompt", "以下是普通话的句子。", a.out],
                           capture_output=True, text=True)
        print(r.stdout.strip().replace("\n", ""))


if __name__ == "__main__":
    main()
