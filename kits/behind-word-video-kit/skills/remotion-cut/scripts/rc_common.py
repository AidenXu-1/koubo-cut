#!/usr/bin/env python3
"""remotion-cut 的转写和断行工具，不依赖剪映草稿或 pycryptodome。"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

ASCII = re.compile(r"[A-Za-z0-9][A-Za-z0-9.,%+]*")
MAX_WIDTH = 11
LONG_GAP = 0.45
NO_LINE_START = set("的了着地得吗呢吧啊呀")
SENTENCE_END = set("。！？!?；;")
PUNCT = set("，,。！？!?；;：:、…—“”\"'‘’（）()《》")
SMALL_PUNCT = str.maketrans("﹐﹑﹒﹔﹕﹖﹗", "，、。；：？！")   # whisper 偶尔吐小写标点


def portrait_crop(width, height):
    """Use the source display aspect ratio to fill a square-pixel canvas."""
    wide = f"gte(dar,{width}/{height})"
    return (
        f"scale=w='if({wide},2*ceil({height}*dar/2),{width})':"
        f"h='if({wide},{height},2*ceil({width}/dar/2))',"
        f"setsar=1,crop={width}:{height}"
    )


def tokenize(text):
    toks, i = [], 0
    while i < len(text):
        m = ASCII.match(text, i)
        if m:
            toks.append(m.group().rstrip(".,"))   # 词尾的 . , 丢掉
            i = m.end()
            continue
        if not text[i].isspace():
            toks.append(text[i])
        i += 1
    return toks


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"命令失败：{' '.join(map(str, cmd[:4]))}…\n{r.stderr[-800:]}")
    return r.stdout


def parse_ratio(value):
    if not value or value in ("N/A", "0:1"):
        return None
    a, b = re.split("[:/]", value)
    return Fraction(int(a), int(b)) if int(b) else None


def probe(video):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]))
    streams = data.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    if not v:
        sys.exit("这个文件没有视频轨")
    if not audio:
        sys.exit("这个文件没有音轨，无法转写")

    width, height = int(v["width"]), int(v["height"])
    sar = parse_ratio(v.get("sample_aspect_ratio")) or Fraction(1)
    if sar != 1:
        width = round(height * Fraction(width, height) * sar / 2) * 2
    rotation = 0
    for side in v.get("side_data_list", []):
        if "rotation" in side:
            rotation = int(side["rotation"])
    if abs(rotation) % 180 == 90:
        width, height = height, width

    duration = float(v.get("duration") or data["format"]["duration"])
    transfer = v.get("color_transfer", "")
    return {
        "width": width, "height": height, "rotation": rotation,
        "stored": [int(v["width"]), int(v["height"])], "sample_aspect_ratio": str(sar),
        "fps": v.get("r_frame_rate"), "duration": duration, "codec": v.get("codec_name"),
        "bit_rate": v.get("bit_rate") or data["format"].get("bit_rate"),
        "color_transfer": transfer, "hdr": transfer in ("arib-std-b67", "smpte2084"),
        "audio_tracks": [{"index": s["index"], "codec": s.get("codec_name"), "channels": s.get("channels")} for s in audio],
    }


def load_audio(video):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:a:0", "-ac", "1", "-ar", "16000",
                          "-f", "s16le", "-"], capture_output=True)
    if raw.returncode or not raw.stdout:
        sys.exit("第一条音轨解不出来：" + raw.stderr.decode(errors="ignore")[-400:])
    return np.frombuffer(raw.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(video, model_name, language, threads):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("缺少 faster-whisper：在仓库根目录重新运行 ./setup.sh（装进 .venv）")
    audio = load_audio(video)
    try:     # 已缓存就完全离线加载
        model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=threads, local_files_only=True)
    except Exception:
        model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=threads)
    segments, _ = model.transcribe(audio, language=language, word_timestamps=True, vad_filter=True,
                                   vad_parameters={"min_silence_duration_ms": 300},
                                   initial_prompt="以下是普通话的句子，使用简体中文。", condition_on_previous_text=False)
    words = []
    total = len(audio) / 16000
    for seg in segments:
        for w in seg.words or []:
            words.append({"text": w.word, "start": round(float(w.start), 3), "end": round(float(w.end), 3)})
        print(f"\r  转写 {min(seg.end, total):.0f}/{total:.0f}s", end="", flush=True)
    print()
    if not words:
        sys.exit("没有识别出语音")
    return words


def simplifier():
    """whisper 偶尔吐繁体，统一转简体；只接受字数不变的转换，逐字时间才不会错位。"""
    try:
        from opencc import OpenCC
    except ImportError:
        print("⚠️ 没装 opencc-python-reimplemented，繁体字不会自动转简体")
        return lambda text: text
    cc = OpenCC("t2s")

    def convert(text):
        out = cc.convert(text)
        return out if len(out) == len(text) else text
    return convert


def to_tokens(words):
    """whisper 的词拆成剪映习惯的分词：英文数字一个词，其余逐字。"""
    tokens = []
    simplify = simplifier()
    for wid, w in enumerate(words):
        raw = simplify(w["text"].strip()).translate(SMALL_PUNCT)
        ending = next((c for c in reversed(raw) if c in PUNCT), "")
        parts = tokenize("".join(c for c in raw if c not in PUNCT))
        if not parts:
            if tokens and ending:
                tokens[-1]["punct"] = ending
            continue
        weights = [max(len(p), 1) for p in parts]
        span = max(w["end"] - w["start"], 0.04 * len(parts))
        at = w["start"]
        for i, part in enumerate(parts):
            step = span * weights[i] / sum(weights)
            tokens.append({"t": part, "s": at, "e": at + step, "w": wid, "punct": ending if i == len(parts) - 1 else ""})
            at += step
    for a, b in zip(tokens, tokens[1:]):
        a["e"] = min(a["e"], b["s"])
    tokens = [t for t in tokens if t["e"] > t["s"]]
    mark_word_groups(tokens)
    return tokens


def mark_word_groups(tokens):
    """按中文词给分词编组，断行时不把「剧本」「策划」拆到两行。"""
    try:
        import jieba
    except ImportError:
        return
    jieba.setLogLevel(60)
    text = "".join(t["t"] for t in tokens)
    owner, at = [], 0
    for i, t in enumerate(tokens):
        owner += [i] * len(t["t"])
    for gid, word in enumerate(jieba.cut(text, HMM=True)):
        for i in sorted(set(owner[at:at + len(word)])):
            tokens[i]["w"] = gid
        at += len(word)


GLOSSARY = Path(__file__).resolve().parents[1] / "glossary.tsv"


def load_glossary(path=GLOSSARY):
    """术语表：[(错词, 正词, 英文译法)]。每行用 Tab 分隔，# 后是注释；没有文件就是空表。"""
    rows = []
    if not Path(path).is_file():
        return rows
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("#", 1)[0].split("\t")]
        if len(cells) >= 2 and cells[0] and cells[1] and cells[0] != cells[1]:
            rows.append((cells[0], cells[1], cells[2] if len(cells) > 2 else ""))
    return rows


def glossary_shows(tokens, glossary=None):
    """按术语表算每个分词的字幕写法：{分词下标: 显示文字}。只改显示，分词本身和时间不动。

    错词必须正好落在分词边界上。字数相同就逐字替换；字数不同时正词放在第一个分词上，其余藏掉。
    """
    glossary = load_glossary() if glossary is None else glossary
    text, owner = "", []
    for i, tok in enumerate(tokens):
        owner += [i] * len(tok["t"])
        text += tok["t"]
    shows = {}
    for wrong, right, _ in glossary:
        at = text.find(wrong)
        while at >= 0:
            end = at + len(wrong)
            first, last = owner[at], owner[end - 1]
            aligned = (at == 0 or owner[at - 1] != first) and (end == len(text) or owner[end] != last)
            if aligned and not any(i in shows for i in range(first, last + 1)):
                group = tokens[first:last + 1]
                if len(wrong) == len(right) and all(len(t["t"]) == 1 for t in group):
                    for i, ch in zip(range(first, last + 1), right):
                        if ch != tokens[i]["t"]:
                            shows[i] = ch
                else:
                    shows[first] = right
                    for i in range(first + 1, last + 1):
                        shows[i] = ""
            at = text.find(wrong, end)
    return shows


def apply_glossary_text(text, glossary=None):
    for wrong, right, _ in (load_glossary() if glossary is None else glossary):
        text = text.replace(wrong, right)
    return text


def width(tokens):
    return sum(0.55 * len(t["t"]) if t["t"].isascii() else len(t["t"]) for t in tokens)


def split_lines(tokens):
    lines, current = [], []

    def flush():
        nonlocal current
        if current:
            lines.append(current)
            current = []

    for tok in tokens:
        if current and tok["s"] - current[-1]["e"] >= LONG_GAP:
            flush()
        if current and width(current + [tok]) > MAX_WIDTH:
            cut = len(current)
            if current[-1]["w"] == tok["w"]:      # 不把同一个词拆到两行
                while cut > 0 and current[cut - 1]["w"] == tok["w"]:
                    cut -= 1
                if cut < 3:
                    cut = len(current)
            if tok["t"] in NO_LINE_START and cut == len(current) and cut > 2:
                cut -= 1
            carry = current[cut:]
            current = current[:cut]
            flush()
            current = carry
        current.append(tok)
        if tok.get("punct") in SENTENCE_END and width(current) >= 3:
            flush()
    flush()

    merged = []
    for line in lines:
        short = width(line) <= 2
        close = merged and line[0]["s"] - merged[-1][-1]["e"] < LONG_GAP
        if short and close and width(merged[-1] + line) <= MAX_WIDTH:
            merged[-1] = merged[-1] + line
        else:
            merged.append(line)
    return merged


def line_text(tokens):
    out = ""
    for tok in tokens:
        if out and out[-1].isascii() and out[-1].isalnum() and tok["t"][0].isascii() and tok["t"][0].isalnum():
            out += " "
        out += tok["t"]
    return out
