#!/usr/bin/env python3
"""检查气口剪辑：复听文字、刀口波峰、响度、音画帧数。用法: rc_qa.py <工程> [--model small]"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).parent))
from rc_common import apply_glossary_text, simplifier, transcribe  # noqa: E402
from rc_cut import Env, FPS, SPF  # noqa: E402
from gate import sha256  # noqa: E402

CLEAN = re.compile(r"[^\w]|_")


def normalize(text):
    return CLEAN.sub("", text).lower()


def ebur(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", err)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", err)[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    ap.add_argument("--model", default="small")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    project = a.project.resolve()
    cut = project / "_cut"
    edl = json.loads((cut / "edl.json").read_text(encoding="utf-8"))
    subs = json.loads((cut / "subs.json").read_text(encoding="utf-8"))
    audio = project / "public/cut_audio.wav"
    files = [audio, cut / "edl.json", cut / "subs.json", cut / "words_out.json"]
    before = {str(p.relative_to(project)): sha256(p) for p in files}
    integrated, peak = ebur(audio)
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
        "stream=duration_ts,sample_rate", "-of", "json", str(audio)], text=True))["streams"][0]
    samples = int(info["duration_ts"])
    if int(info["sample_rate"]) != SPF * FPS or samples != edl["frames"] * SPF:
        raise SystemExit("粗剪音频与画面帧数不一致，先核实切点和手剪源文件，再运行 rc_cut.py")
    env = Env(cut / "master.mp4")
    flagged = []
    for s in edl["segs"]:
        for name, frame in (("出点", s["to"]), ("入点", s["from"])):
            if name == "入点" and frame == 0:     # 素材本身从半句开始：这是片头，不是本次剪出来的刀口
                continue
            t = frame / FPS
            i = env.idx(t)
            local = env.db[max(0, i - 8):i + 9]
            if len(local) and env.db[i] > env.floor + 14 and env.db[i] > float(local.min()) + 8:
                flagged.append((round(s["at"] / FPS, 2), name, round(t, 2), round(float(env.db[i] - local.min()), 1)))
    wanted = normalize("".join(x[2] for x in subs))
    words = transcribe(audio, a.model, "zh", a.threads)
    simplify = simplifier()
    heard = normalize(apply_glossary_text(simplify("".join(w["text"] for w in words))))     # 复听也会听成术语表里的错词，按同一张表改回再比
    matcher = difflib.SequenceMatcher(None, wanted, heard, autojunk=False)
    missing, extra = [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("delete", "replace"):
            missing.append(wanted[max(0, i1 - 4):i1] + "【" + wanted[i1:i2] + "】" + wanted[i2:i2 + 4])
        if tag in ("insert", "replace"):
            extra.append(heard[max(0, j1 - 4):j1] + "【" + heard[j1:j2] + "】" + heard[j2:j2 + 4])
    if any(sha256(p) != before[str(p.relative_to(project))] for p in files):
        raise SystemExit("复听期间粗剪内容发生变化，请重新运行 rc_qa.py")
    report = {"inputs": before, "audio_frames_measured": samples, "frames": edl["frames"], "seconds": round(edl["frames"] / FPS, 3), "segments": len(edl["segs"]), "audio_frames_expected": edl["frames"] * SPF,
              "lufs": integrated, "true_peak_dbfs": peak, "text_ratio": round(matcher.ratio(), 4), "peak_cut_flags": flagged, "missing_or_changed": missing, "heard_extra": extra}
    (cut / "qa.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
