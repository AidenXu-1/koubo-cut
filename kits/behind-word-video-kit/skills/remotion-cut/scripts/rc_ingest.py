#!/usr/bin/env python3
"""把一条视频接入 Remotion 工程：统一母版、转写逐字时间、生成可编辑断句稿和气口预览入口。

用法: rc_ingest.py <视频> <新 Remotion 工程> [--start 秒 --end 秒 | --assembled] [--model small] [--threads 4]
--assembled 读取 rc_sources.py 生成的 source.mp4 及配套来源映射。
产出: <工程>/_cut/{probe.json,master.mp4,tokens.json,script.raw.txt,script.txt,lines.tsv}、public/cut_source.mp4
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import fcntl
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = HERE.parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import preview_root  # noqa: E402
from rc_common import glossary_shows, line_text, portrait_crop, probe, split_lines, to_tokens, transcribe  # noqa: E402
from rc_sources import SourceRange, number, parse_ranges, require_ranges, sha256, verified_source_map  # noqa: E402

FILLERS = {"呃", "嗯", "额"}
INGEST_FILES = (
    "_cut/probe.json", "_cut/master.mp4", "_cut/source-map.json", "_cut/ingest.json",
    "_cut/tokens.json", "_cut/script.raw.txt", "_cut/script.txt", "_cut/lines.tsv",
    "_cut/edl.json", "_cut/subs.json", "_cut/words_out.json", "_cut/qa.json",
    "public/cut_source.mp4", "public/cut_audio.wav", "src/EdlPreview.tsx", "src/edl_preview.ts",
    "_gate/user_confirmed_cut.txt", "_gate/user_confirmed_export.txt",
)


def run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True)


def loudness(path):
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-map", "0:a:0", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", err)
    if not found:
        raise SystemExit("无法测量响度")
    return float(found[-1])


def make_master(video, cut, start, end, facts):
    master = cut / "master.mp4"
    begin = start or Decimal(0)
    length = (end if end is not None else Decimal(str(facts["duration"]))) - begin
    begin_arg, length_arg = format(begin, "f"), format(length, "f")
    if facts["hdr"]:
        trim = [begin_arg, length_arg] if start is not None or end is not None else []
        run("zsh", HERE / "to_sdr.sh", video, master, *trim)
    else:     # -ss 放 -i 前并重编码：帧精确，音画同起点（流复制会从关键帧起，音画错开）
        run("ffmpeg", "-v", "error", "-y", "-ss", begin_arg, "-i", video, "-t", length_arg, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "libx264", "-preset", "medium", "-crf", "12",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", master)
    return master


def make_proxy(master, project):
    gain = -13 - loudness(master)
    run("ffmpeg", "-v", "error", "-y", "-i", master, "-map", "0:v:0", "-an",
        "-vf", f"{portrait_crop(720, 1280)},fps=30",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-g", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", project / "public/cut_source.mp4")
    return gain


def skeleton(lines, shows=None, keep_timing=False):
    """shows：术语表给出的字幕写法 {分词下标: 显示文字}，写成 字{改字}，音频不动。"""
    rows = ["# 改这份断句稿后运行 rc_cut.py。[字]=删音频和字幕；字{改字}=只改字幕；字{}=藏字幕；行首 ~ =整行删；行尾 ，。？！控制停顿。"]
    previous = None
    index = 0
    shows = shows or {}
    for line in lines:
        cells = []
        for t in line:
            if t["t"] in FILLERS and not keep_timing:
                cells.append(f"[{t['t']}]")
            elif index in shows:
                cells.append(f"{t['t']}{{{shows[index]}}}")
            else:
                cells.append(t["t"])
            index += 1
        punct = line[-1].get("punct") or "，"
        gap = "" if previous is None else f"  # 前停 {max(0, line[0]['s'] - previous):.2f}s"
        rows.append("|".join(cells) + punct + gap)
        previous = line[-1]["e"]
    return "\n".join(rows) + "\n"


def lines_tsv(lines, shows):
    """给人读的逐字稿。按分词套术语表的写法，错词被断到两行时也能改对。"""
    rows, index = [], 0
    for line in lines:
        shown = []
        for tok in line:
            text = shows.get(index, tok["t"])
            if text:
                shown.append({**tok, "t": text})
            index += 1
        rows.append(f"{line[0]['s']:.3f}\t{line[-1]['e']:.3f}\t{line_text(shown)}\n")
    return "".join(rows)


def prepare_preview(project, staging):
    src = staging / "src"
    shutil.copy2(HERE.parent / "assets/EdlPreview.tsx", src / "EdlPreview.tsx")
    (src / "edl_preview.ts").write_text('export const EDL = { fps: 30, frames: 30, audio: "cut_audio.wav", segs: [{ at: 0, from: 0, to: 30 }] };\nexport const EDL_SUBS: [number, number, string][] = [];\n', encoding="utf-8")
    original = (project / "src/Root.tsx").read_text(encoding="utf-8")
    if "EdlPreview" not in original:
        (src / "Root.tsx").write_text(preview_root(original), encoding="utf-8")
    return original


def require_new_ingest(project):
    for name in ("_cut", "public", "src"):
        path = project / name
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError(f"工程内的 {name} 需是普通目录，请使用新工程接入")
    for relative in INGEST_FILES:
        path = project / relative
        if path.exists() or path.is_symlink():
            raise ValueError(f"工程已有 {relative}，原有剪辑会保留；请用新工程重新接入")


def episode_bytes(project):
    path = project / "_gate/episode.json"
    return path.read_bytes() if path.exists() or path.is_symlink() else None


def publish_ingest(project, staging, original_root, binding):
    require_new_ingest(project)
    if episode_bytes(project) != binding:
        raise ValueError("接入期间绑定计划已经改变，请重新核对已确认的版本")
    root = project / "src/Root.tsx"
    if root.read_text(encoding="utf-8") != original_root:
        raise ValueError("接入期间工程入口已经被修改，原有改动会保留；请重新接入")
    cut = project / "_cut"
    new_cut = not cut.exists()
    cut.mkdir(exist_ok=True)
    written = []
    try:
        for origin in staging.glob("*/*"):
            relative = origin.relative_to(staging)
            if relative == Path("src/Root.tsx"):
                continue
            target = project / relative
            os.link(origin, target)
            written.append(target)
        revised_root = staging / "src/Root.tsx"
        if revised_root.exists():
            os.replace(revised_root, root)
    except BaseException:
        for target in written:
            target.unlink(missing_ok=True)
        if new_cut and not any(cut.iterdir()):
            cut.rmdir()
        raise


def ingest(a, project, staging):
    for name in ("_cut", "public", "src"):
        (staging / name).mkdir()
    original_root = prepare_preview(project, staging)
    cut = staging / "_cut"
    video = a.video.expanduser().resolve()
    binding = episode_bytes(project)
    expected = None
    if binding is not None:
        episode = json.loads(binding.decode("utf-8-sig"), parse_float=Decimal)
        if episode.get("route") not in (None, "remotion"):
            raise ValueError("本条没有选择 Remotion 路线，勿跨路线接入素材")
        for path, version in episode.get("inputs", {}).items():
            st = Path(path).stat()
            if [st.st_size, st.st_mtime_ns] != version:
                raise ValueError("原片已变，请先核对最新素材并重新确认本条计划")
        rows = episode.get("segments") if isinstance(episode, dict) else None
        expected = parse_ranges(rows, project / "_gate", "已确认计划")
        if not a.assembled:
            if a.start is None or a.end is None:
                raise ValueError("绑定工程接入单段时须给 --start 和 --end，或用 --assembled 接入多段")
            require_ranges(expected, [SourceRange(video, a.start, a.end)])
    facts = probe(video)
    (cut / "probe.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1), encoding="utf-8")
    mapping = None
    if a.assembled:
        master = cut / "master.mp4"
        mapping, actual = verified_source_map(video, master, expected)
        (cut / "source-map.json").write_text(mapping, encoding="utf-8")
    else:
        start = a.start if a.start is not None else Decimal(0)
        end = a.end if a.end is not None else Decimal(str(facts["duration"]))
        if expected is not None and end > Decimal(str(facts["duration"])) + Decimal("0.000001"):
            raise ValueError("已确认区间超出原片实际长度，请核对素材并确认新的区间")
        master = make_master(video, cut, a.start, a.end, facts)
        actual = [SourceRange(video, start, end)]
    gain = make_proxy(master, staging)
    tokens = to_tokens(transcribe(master, a.model, a.language, a.threads))
    lines = split_lines(tokens)
    (cut / "tokens.json").write_text(json.dumps(tokens, ensure_ascii=False), encoding="utf-8")
    shows = glossary_shows(tokens)
    raw_script = skeleton(lines, shows, keep_timing=(project / "_gate/manual-edit.txt").exists())
    (cut / "script.raw.txt").write_text(raw_script, encoding="utf-8")
    (cut / "script.txt").write_text(raw_script, encoding="utf-8")
    # lines.tsv 是给人读的逐字稿：术语表里的错词直接显示成正词，和断句稿的 字{改字} 一致
    (cut / "lines.tsv").write_text(lines_tsv(lines, shows), encoding="utf-8")
    receipt = {
        "version": 1, "mode": "assembled" if a.assembled else "single",
        "episode_sha256": hashlib.sha256(binding).hexdigest() if binding is not None else None,
        "input": str(video), "segments": [row.record() for row in actual],
        "master_sha256": sha256(master),
        "source_map_sha256": sha256(cut / "source-map.json") if mapping is not None else None,
    }
    (cut / "ingest.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    publish_ingest(project, staging, original_root, binding)
    if shows:
        fixed = sorted({f"{tokens[i]['s']:.2f}s" for i in shows})
        print(f"术语表改了 {len(fixed)} 处字幕写法（{'、'.join(fixed[:8])}），音频没动；校对时逐处确认并登记到 _gate/proofread.md")
    print(f"✅ {len(tokens)} 个词，{len(lines)} 行；代理响度补偿 {gain:+.1f} dB；下一步改 {project / '_cut/script.txt'}，再跑 rc_cut.py")


def seconds(text):
    value = number(text)
    if value is None:
        raise argparse.ArgumentTypeError("请用有限的数字表示秒数")
    return value


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", type=Path)
    ap.add_argument("project", type=Path)
    ap.add_argument("--start", type=seconds)
    ap.add_argument("--end", type=seconds)
    ap.add_argument("--assembled", action="store_true", help="原样使用 rc_sources.py 生成的口播源与配套映射")
    ap.add_argument("--model", default="small")
    ap.add_argument("--language", default="zh")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    if a.assembled and (a.start is not None or a.end is not None):
        ap.error("--assembled 不能搭配 --start 或 --end；区间已经写在拼接计划里")
    project = a.project.expanduser().resolve()
    if not (project / "src/Root.tsx").exists():
        raise SystemExit("请先完成路线选择，再用 batch.py bind 建粗剪工程")
    try:
        descriptor = os.open(project, os.O_RDONLY)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError("这个工程正在接入素材，等当前接入结束再检查结果") from exc
            require_new_ingest(project)
            with tempfile.TemporaryDirectory(prefix=".rc-ingest-", dir=project) as directory:
                ingest(a, project, Path(directory))
        finally:
            os.close(descriptor)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        ap.exit(1, f"未接入：{exc}\n")


if __name__ == "__main__":
    main()
