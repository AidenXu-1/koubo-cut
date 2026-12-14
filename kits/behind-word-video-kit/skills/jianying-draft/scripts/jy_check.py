#!/usr/bin/env python3
"""
写入后自检：按草稿切点把主轨音频拼出来（含倍速、复合片段），重新识别，和字幕逐条对照。

用法：
  python3 jy_check.py <草稿名或目录> [...] [-o 输出目录]

输出每条的识别全文和字幕全文，并列出差异片段（多出来的 = 可能漏进了区间外的声音；少了的 = 可能切掉了字）。
重点看每段区间的首尾：区间外紧挨着的话会被带进来（见 jy_tighten 的 edge_pre / edge_post）。
识别本身有错字（操盘手→操完手），差异里同音错字可以忽略，只看多出 / 缺失的整词。

复用本地 faster-whisper small，已有 whisper-cli 和 ggml-small.bin 时也可用独立引擎复听。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import difflib
import shutil
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jy import decrypt_text, resolve  # noqa: E402
import jy_audio  # noqa: E402

MODELS = [Path.home() / ".cache/hyperframes/whisper/models/ggml-small.bin",
          Path.home() / "Library/Application Support/Screen Studio/models/ggml-small.bin"]


def main_track(info):
    """返回 (片段列表, 素材索引)；主轨是复合片段时进到子草稿里取。外层复合片段的变速按 1 倍处理。"""
    tr = next(t for t in info["tracks"] if t["type"] == "video" and t["segments"])
    idx = {m["id"]: (k, m) for k, l in info["materials"].items() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m}
    segs = tr["segments"]
    if len(segs) == 1:
        for r in segs[0].get("extra_material_refs", []):
            if idx.get(r, ("",))[0] == "drafts":
                sub = idx[r][1]["draft"]
                idx.update({m["id"]: (k, m) for k, l in sub["materials"].items() if isinstance(l, list) for m in l if isinstance(m, dict) and "id" in m})
                segs = next(t for t in sub["tracks"] if t["type"] == "video")["segments"]
    return sorted(segs, key=lambda s: s["target_timerange"].get("start", 0)), idx


def render(info, out_wav, draft_dir=None):
    """按主轨切点拼音频（16k 单声道，只用于识别）。逐段用 -ss 定位读取再拼接：
    几百段都从同一个长文件里 atrim 会每段从头解码，长片要卡很久。"""
    segs, idx = main_track(info)
    pcm = bytearray()
    for s in segs:
        # 占位符路径、混在主轨里的复合片段都走 jy_audio
        path = jy_audio.seg_audio_path(info, s, draft_dir, idx) or idx[s["material_id"]][1]["path"]
        a = s["source_timerange"].get("start", 0) / 1e6
        dur = s["source_timerange"]["duration"] / 1e6
        n = int(round(dur * 16000))
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.4f}", "-t", f"{dur:.4f}", "-i", path, "-vn", "-map", "0:a:0",
                              "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], check=True, capture_output=True).stdout
        raw = raw[:n * 2] + b"\0" * max(0, n * 2 - len(raw))   # 每段按理论长度对齐，免得误差累积
        pcm += raw
    # 拼完再统一变速（逐段 atempo 会累积误差）；草稿里倍速一致时取第一段的
    sp0 = next((idx[r][1].get("speed", 1.0) for r in segs[0].get("extra_material_refs", []) if idx.get(r, ("",))[0] == "speeds"), 1.0)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", "16000", "-ac", "1", "-i", "-"]
    if abs(sp0 - 1) > 1e-6:
        cmd += ["-af", f"atempo={sp0}"]
    subprocess.run(cmd + ["-ar", "16000", "-ac", "1", str(out_wav)], input=bytes(pcm), check=True)   # 只用于识别；量响度别这么做


def subtitles(info):
    tx = {m["id"]: json.loads(m["content"])["text"] for m in info["materials"].get("texts", [])}
    segs = [s for t in info["tracks"] if t["type"] == "text" for s in t["segments"] if s["material_id"] in tx]
    return "".join(tx[s["material_id"]] for s in sorted(segs, key=lambda s: s["target_timerange"].get("start", 0)))


def norm(s):
    return re.sub(r"[\s,，。.?？!！、:：;；\"'“”]", "", s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("drafts", nargs="+")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    model = next((m for m in MODELS if m.exists()), None)
    cli = shutil.which("whisper-cli")
    if not (model and cli):
        from faster_whisper import WhisperModel
        from opencc import OpenCC
        convert = OpenCC("t2s")
        engine = WhisperModel("small", device="cpu", compute_type="int8", local_files_only=True)
        print("使用已有的本地 small 模型复听。转写相似度不能代替人工确认剪切点。")
    out = Path(a.out or tempfile.mkdtemp(prefix="jy_check_"))
    out.mkdir(parents=True, exist_ok=True)
    for name in a.drafts:
        f = resolve(name)
        info = json.loads(decrypt_text(f.read_text(encoding="utf-8")))
        wav = out / f"{f.parent.name}.wav"
        render(info, wav, f.parent)
        txt = wav.with_suffix(".txt")
        if model and cli:
            subprocess.run([cli, "-m", str(model), "-l", "zh", "-t", "8", "-np", "--prompt", "以下是普通话的句子。",
                            "-f", str(wav), "-otxt", "-of", str(wav.with_suffix(""))], check=True, capture_output=True)
            asr = txt.read_text(encoding="utf-8", errors="replace").replace("\n", "")
        else:
            parts, _ = engine.transcribe(str(wav), language="zh", beam_size=5, condition_on_previous_text=False)
            asr = convert.convert("".join(seg.text for seg in parts))
            txt.write_text(asr, encoding="utf-8")
        if not norm(asr):
            sys.exit("回听没有识别到口播，先检查草稿音轨与素材")
        sub = subtitles(info)
        print(f"\n▶ {f.parent.name}\n  识别：{asr}\n  字幕：{sub}")
        sm = difflib.SequenceMatcher(None, norm(sub), norm(asr), autojunk=False)
        print(f"  字幕与复听相似度 {sm.ratio():.1%}")
        diffs = [(norm(sub)[i1:i2], norm(asr)[j1:j2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]
        extra = [d for d in diffs if not d[0] and len(d[1]) >= 2]
        miss = [d for d in diffs if d[0] and not d[1] and len(d[0]) >= 2]
        print(f"  识别多出（查漏音）：{[d[1] for d in extra]}")
        print(f"  字幕有、识别没有（查切字）：{[d[0] for d in miss]}")
    print(f"\n音频和识别稿在 {out}")


if __name__ == "__main__":
    main()
