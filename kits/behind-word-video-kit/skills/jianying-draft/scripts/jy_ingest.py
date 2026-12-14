#!/usr/bin/env python3
"""
把一个视频或多个按计划选定的原片区间接入剪映，生成带逐字时间的源草稿。

用法：
  python3 skills/jianying-draft/scripts/jy_ingest.py <视频> [--name 草稿名] [--dry-run]
  python3 skills/jianying-draft/scripts/jy_ingest.py --plan <已选片段.json> --name <新草稿>

产出：
  work/<草稿名>/probe.json       画面、音轨、HDR 信息
  work/<草稿名>/words.json       逐字时间（只复用签名匹配的输入）
  work/<草稿名>/words.source.json 转写对应的原片、区间和版本
  work/<草稿名>/source-map.json  多段模式的原片与草稿时间线映射
  work/<草稿名>/transcript.srt   带时间码的字幕
  work/<草稿名>/transcript.txt   纯文本逐字稿
  work/<草稿名>/lines.tsv        开始秒、结束秒、字幕，写 cut.json 时查它
  work/<草稿名>/minute_map.md    按分钟整理的内容地图原料，标出长停顿
  剪映草稿目录/<草稿名>           源草稿，已登记

写入前关闭剪映。同名草稿已存在时不覆盖。第一次运行会下载 faster-whisper 模型。
"""

import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from jy import DRAFT_ROOTS, encrypt_text  # noqa: E402
from jy_cut import new_id, register  # noqa: E402
from jy_sources import input_record, read_plan, render_audio, sha256  # noqa: E402
from jy_words import tokenize  # noqa: E402

US = 1_000_000
FRAME = US / 30
KIT = Path(__file__).resolve().parents[3]
TEMPLATE = Path(__file__).resolve().parents[1] / "presets/ingest_template.json"
MAX_WIDTH = 11
LONG_GAP = 0.45
NO_LINE_START = set("的了着地得吗呢吧啊呀")
SENTENCE_END = set("。！？!?；;")
PUNCT = set("，,。！？!?；;：:、…—“”\"'‘’（）()《》")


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
        raw = simplify(w["text"].strip())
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


def timecode(sec, sep=","):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def write_transcripts(work, lines):
    rows = [(ln[0]["s"], ln[-1]["e"], line_text(ln)) for ln in lines]
    (work / "transcript.txt").write_text("\n".join(r[2] for r in rows) + "\n", encoding="utf-8")
    (work / "lines.tsv").write_text("start\tend\ttext\n" + "".join(f"{a:.3f}\t{b:.3f}\t{t}\n" for a, b, t in rows), encoding="utf-8")
    (work / "transcript.srt").write_text(
        "".join(f"{i}\n{timecode(a)} --> {timecode(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(rows, 1)), encoding="utf-8")
    out, minute, previous = ["# 按分钟内容地图原料", ""], -1, None
    for a, b, text in rows:
        if int(a // 60) != minute:
            minute = int(a // 60)
            out += ["", f"## {minute:02d}:00"]
        if previous is not None and a - previous >= 3:
            out.append(f"（停顿 {a - previous:.1f}s）")
        out.append(f"- [{a:.2f}] {text}")
        previous = b
    (work / "minute_map.md").write_text("\n".join(out) + "\n", encoding="utf-8")


def build_info(template, video, facts, lines, clips=None):
    info = copy.deepcopy(template)
    info["id"] = new_id()
    duration = clips[-1].target_start + clips[-1].duration if clips else int(facts["duration"] * US)
    info["duration"] = duration
    info["canvas_config"].update(width=facts["width"], height=facts["height"])
    materials = info["materials"]
    index = {m["id"]: (kind, m) for kind, items in materials.items() if isinstance(items, list)
             for m in items if isinstance(m, dict) and "id" in m}
    video_track = next(t for t in info["tracks"] if t["type"] == "video")
    text_track = next(t for t in info["tracks"] if t["type"] == "text")
    video_seg_tpl, text_seg_tpl = video_track["segments"][0], text_track["segments"][0]
    for items in materials.values():
        if isinstance(items, list):
            items.clear()

    def clone(mid):
        kind, m = index[mid]
        c = copy.deepcopy(m)
        c["id"] = new_id()
        materials[kind].append(c)
        return c

    video_track["segments"] = []
    source_media = {}
    spans = [(clip.path, clip.facts, clip.start_us, clip.target_start, clip.duration) for clip in clips] if clips else [
        (video, facts, 0, 0, duration)
    ]
    for path, source_facts, source_start, target_start, length in spans:
        if path not in source_media:
            vm = clone(video_seg_tpl["material_id"])
            vm.update(path=str(path), material_name=path.name, duration=int(source_facts["duration"] * US),
                      width=source_facts["width"], height=source_facts["height"])
            source_media[path] = vm["id"]
        vs = copy.deepcopy(video_seg_tpl)
        vs.update(id=new_id(), material_id=source_media[path],
                  extra_material_refs=[clone(r)["id"] for r in video_seg_tpl["extra_material_refs"]])
        vs["source_timerange"] = {"start": source_start, "duration": length}
        vs["target_timerange"] = {"start": target_start, "duration": length}
        vs["hdr_settings"] = {"mode": 4 if source_facts["hdr"] else 1}
        video_track["segments"].append(vs)
    video_track["id"], text_track["id"] = new_id(), new_id()

    segments = []
    for i, line in enumerate(lines):
        start = int(line[0]["s"] * US)
        next_start = int(lines[i + 1][0]["s"] * US) if i + 1 < len(lines) else duration
        end = min(max(int(line[-1]["e"] * US), start + int(FRAME * 3)), next_start, duration)
        if end <= start:
            continue
        text = line_text(line)
        tm = clone(text_seg_tpl["material_id"])
        for key in ("content", "base_content"):
            content = json.loads(tm[key])
            content["text"] = text
            content["styles"][0]["range"] = [0, len(text)]
            tm[key] = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
        tm["recognize_text"] = text
        tm["words"] = {
            "start_time": [max(0, int((t["s"] * US - start) / 1000)) for t in line],
            "end_time": [max(1, int((t["e"] * US - start) / 1000)) for t in line],
            "text": [t["t"] for t in line],
        }
        seg = copy.deepcopy(text_seg_tpl)
        seg.update(id=new_id(), material_id=tm["id"], render_index=14000 + i,
                   extra_material_refs=[clone(r)["id"] for r in text_seg_tpl["extra_material_refs"]])
        seg["target_timerange"] = {"start": start, "duration": end - start}
        segments.append(seg)
    text_track["segments"] = segments
    return info


def write_draft(root, name, info, meta_tpl, video, facts, cover_start=0):
    final = root / name
    tmp = Path(tempfile.mkdtemp(prefix=f".{name}.ingest-", dir=root))
    timeline = tmp / "Timelines" / info["id"]
    timeline.mkdir(parents=True)
    now = int(time.time() * US)
    encrypted = encrypt_text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))
    for folder in (tmp, timeline):
        for fn in ("draft_info.json", "draft_info.json.bak", "template-2.tmp"):
            (folder / fn).write_text(encrypted, encoding="utf-8")

    draft_id = new_id()
    meta = copy.deepcopy(meta_tpl)
    meta.update(draft_id=draft_id, draft_name=name, draft_fold_path=str(final), draft_root_path=str(root),
                draft_json_file=str(final / "draft_info.json"), tm_duration=info["duration"],
                tm_draft_create=now, tm_draft_modified=now)
    (tmp / "draft_meta_info.json").write_text(encrypt_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":"))), encoding="utf-8")

    project = {"config": {"color_space": -1, "hdr_vivid": False, "mixed_track_mode_on": False,
                          "render_index_track_mode_on": False, "use_float_render": False},
               "create_time": now, "id": new_id(), "main_timeline_id": info["id"],
               "timelines": [{"create_time": now, "id": info["id"], "is_marked_delete": False, "name": "时间线01", "update_time": now}],
               "update_time": now, "version": 0}
    text = json.dumps(project, ensure_ascii=False, separators=(",", ":"))
    (tmp / "Timelines/project.json").write_text(text, encoding="utf-8")
    (tmp / "Timelines/project.json.bak").write_text(text, encoding="utf-8")
    (tmp / "timeline_layout.json").write_text(json.dumps({
        "activeTimeline": info["id"],
        "dockItems": [{"dockIndex": 0, "ratio": 1, "timelineIds": [info["id"]], "timelineNames": ["时间线01"]}],
        "layoutOrientation": 1}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (tmp / "draft_settings").write_text(
        f"[General]\ncloud_last_modify_platform=mac\ndraft_create_time={now // US}\ndraft_last_edit_time={now // US}\n"
        "enable10bit=false\nreal_edit_keys=0\nreal_edit_seconds=0\n", encoding="utf-8")
    cover = tmp / "draft_cover.jpg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{cover_start + min(1.0, facts['duration'] / 2):.3f}", "-i", str(video),
                    "-frames:v", "1", "-vf", "scale=360:-2", str(cover)], check=False)
    if cover.exists():
        shutil.copy2(cover, timeline / "draft_cover.jpg")
    if final.exists() or final.is_symlink():
        raise ValueError(f"已存在同名剪映草稿：{final}。临时草稿留在 {tmp}")
    tmp.rename(final)
    meta["draft_fold_path"] = str(final)
    return final, draft_id, meta


def main():
    ap = argparse.ArgumentParser(description="原视频或多原片片段 → 逐字稿 + 剪映源草稿")
    ap.add_argument("video", nargs="?")
    ap.add_argument("--plan", type=Path, help="多段原片计划 JSON，保留实际视频片段分别可编辑")
    ap.add_argument("--name", help="草稿名，默认用文件名")
    ap.add_argument("--model", default="small", help="faster-whisper 模型，默认 small")
    ap.add_argument("--language", default="zh")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--draft-root", help="剪映草稿目录，默认自动查找")
    ap.add_argument("--work", help="工作目录，默认 work/<草稿名>")
    ap.add_argument("--dry-run", action="store_true", help="只出逐字稿，不写草稿")
    a = ap.parse_args()

    if bool(a.video) == bool(a.plan):
        ap.error("请在视频路径与 --plan 二选一")
    clips = read_plan(a.plan.expanduser().resolve(), probe) if a.plan else None
    video = clips[0].path if clips else Path(a.video).expanduser().resolve()
    if not video.is_file():
        sys.exit(f"找不到视频：{video}")
    if clips and not a.name:
        ap.error("多原片草稿请用 --name 指定唯一名称")
    name = a.name or video.stem
    if "/" in name or name.startswith("."):
        sys.exit("草稿名不能包含 / 或以 . 开头")
    root = Path(a.draft_root).expanduser() if a.draft_root else next((r for r in DRAFT_ROOTS if r.is_dir()), None)
    if not a.dry_run:
        if not root or not root.is_dir():
            sys.exit("没找到剪映草稿目录：先打开一次剪映专业版，或用 --draft-root 指定")
        if (root / name).exists():
            sys.exit(f"已存在同名草稿，不覆盖：{root / name}")

    work = Path(a.work).expanduser() if a.work else KIT / "work" / name
    work.mkdir(parents=True, exist_ok=True)
    facts = clips[0].facts if clips else probe(video)
    identity = input_record(video, clips, a.model, a.language)
    print(f"画面 {facts['width']}×{facts['height']} · {facts['duration']:.1f}s · 音轨 {len(facts['audio_tracks'])} 条（用第 1 条）"
          + (" · HDR，进包装前要转 SDR" if facts["hdr"] else ""))

    words_file = work / "words.json"
    proof_file = work / "words.source.json"
    if words_file.exists():
        proof = json.loads(proof_file.read_text(encoding="utf-8")) if proof_file.is_file() else {}
        if proof.get("input") != identity or proof.get("words_sha256") != sha256(words_file):
            sys.exit(f"已有逐字稿无法确认对应本次素材，原文件已保留，请指定新的 --work 目录：{work}")
        words = json.loads(words_file.read_text(encoding="utf-8"))
        print(f"复用已有转写：{len(words)} 个词")
    else:
        if proof_file.exists():
            sys.exit(f"工作目录已有转写记录但缺少逐字稿，请指定新的 --work 目录：{work}")
        with tempfile.TemporaryDirectory(prefix="jy-ingest-audio-") as temp:
            audio_input = video
            if clips:
                audio_input = Path(temp) / "selected.wav"
                render_audio(clips, audio_input)
            words = transcribe(audio_input, a.model, a.language, a.threads)
        if input_record(video, clips, a.model, a.language) != identity:
            sys.exit("转写期间原素材改变，未写入逐字稿")
        with words_file.open("x", encoding="utf-8") as file:
            json.dump(words, file, ensure_ascii=False)
        with proof_file.open("x", encoding="utf-8") as file:
            json.dump({"input": identity, "words_sha256": sha256(words_file)}, file, ensure_ascii=False, indent=2)

    (work / "probe.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    if clips:
        (work / "source-map.json").write_text(json.dumps({"fps": 30, "segments": identity["segments"]},
                                                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = split_lines(to_tokens(words))
    write_transcripts(work, lines)
    print(f"字幕 {len(lines)} 条 → {work}")
    if a.dry_run:
        return

    tpl = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    info = build_info(tpl["info"], video, facts, lines, clips)
    dst, draft_id, meta = write_draft(root, name, info, tpl["meta"], video, facts,
                                      cover_start=clips[0].start_us / US if clips else 0)
    register(root, [(name, dst, draft_id, meta)])
    print(f"✅ 源草稿：{dst}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"未完成剪映接入：{error}")
