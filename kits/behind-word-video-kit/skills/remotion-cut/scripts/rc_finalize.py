#!/usr/bin/env python3
"""用户确认气口后，从母版按 EDL 生成高清口播（从母版直接输出 1080×1920），并写包装工程需要的文件。

用法: rc_finalize.py <工程> <id，如 c1> [--target behind|pip] [--crf 14]
behind: public/aroll_<id>.mp4、_work/<id>_subs.json、_work/<id>_segs.json
pip:    public/aroll.mp4、_work/tokens.txt（词|秒）、_work/subtitles.json，并打印 DURATION_FRAMES
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import PIP_STYLE, require_previous, deferred, sha256  # noqa: E402
from rc_common import portrait_crop  # noqa: E402
from rc_cut import TARGET_TP, ebur  # noqa: E402

FPS = 30


def carry_english(old, subs):
    """重跑时保留中文没变的行已经写好的英文；中文变了的行清空，英文必须对着新中文重翻。返回 (新行, 清空行数)。"""
    kept = {}
    for i, row in enumerate(old if isinstance(old, list) else []):
        if isinstance(row, dict) and row.get("en"):
            kept[i] = (row.get("zh"), row["en"])
    rows = [{"start": s, "end": e, "zh": text, "en": kept[i][1] if i in kept and kept[i][0] == text else ""} for i, (s, e, text) in enumerate(subs)]
    cleared = sum(1 for i, (zh, _) in kept.items() if i >= len(rows) or rows[i]["zh"] != zh)
    return rows, cleared


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    ap.add_argument("clip")
    ap.add_argument("--target", choices=["behind", "pip"], help="按已选包装自动匹配；显式指定时必须与已选风格一致")
    ap.add_argument("--crf", type=int, default=14)
    a = ap.parse_args()
    project = a.project.resolve()
    selected = require_previous(project, "package")
    target = "pip" if selected == PIP_STYLE else "behind"
    if a.target and a.target != target:
        raise SystemExit(f"本条包装选择对应 --target {target}，不要跨风格写入")
    a.target = target
    if not a.clip.isalnum():
        raise SystemExit("切片标识只用字母和数字，如 c1")
    if (project / "_gate/package.json").exists():
        raise SystemExit("当前包装已送审，请用 batch.py revise 登记修改后再重新生成")
    if deferred(project) and a.clip != "c1":
        raise SystemExit("每个新工程只对应一条成片，请使用切片标识 c1")
    cut = project / "_cut"
    edl = json.loads((cut / "edl.json").read_text(encoding="utf-8"))
    subs = json.loads((cut / "subs.json").read_text(encoding="utf-8"))
    output = project / ("public/aroll.mp4" if a.target == "pip" else f"public/aroll_{a.clip}.mp4")
    tmp = output.with_suffix(".tmp.mp4")
    picks = "+".join(f"between(n\\,{s['from']}\\,{s['to'] - 1})" for s in edl["segs"])
    script = cut / "select.filter"
    script.write_text(f"fps={FPS},select='{picks}',setpts=N/{FPS}/TB,{portrait_crop(1080, 1920)},format=yuv420p", encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(cut / "master.mp4"), "-i", str(project / "public/cut_audio.wav"),
                    "-filter_script:v", str(script), "-map", "0:v:0", "-map", "1:a:0", "-frames:v", str(edl["frames"]),
                    "-c:v", "libx264", "-preset", "medium", "-crf", str(a.crf), "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                    "-bsf:v", "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                    "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", str(tmp)], check=True)
    counted = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(tmp)],
                                 capture_output=True, text=True, check=True).stdout.strip().split(",")[0])
    if counted != edl["frames"]:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"❌ 帧数不符：EDL {edl['frames']}，输出 {counted}")
    level, peak = ebur(tmp)
    if peak > TARGET_TP:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"❌ 口播音频真峰值 {peak:.2f} dBTP，超过 {TARGET_TP} dBTP；重跑 rc_cut.py 后再 finalize")
    print(f"音频实测：{level:.1f} LUFS，真峰值 {peak:.2f} dBTP")
    if selected != require_previous(project, "package"):
        tmp.unlink(missing_ok=True)
        raise SystemExit("生成口播期间包装选择发生变化，请按最新版重新生成")
    tmp.replace(output)
    work = project / "_work"
    work.mkdir(exist_ok=True)
    duration = edl["frames"] / FPS
    if a.target == "behind":
        (work / f"{a.clip}_subs.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
        segs = [[s["at"] / FPS, (s["to"] - s["from"]) / FPS, s["from"] / FPS] for s in edl["segs"]]
        (work / f"{a.clip}_segs.json").write_text(json.dumps({"duration": duration, "segs": segs, "source": "_cut/master.mp4"}, ensure_ascii=False), encoding="utf-8")
        print(f"✅ {output.name}：{counted} 帧，{duration:.3f}s；下一步抠像和写分镜")
    else:
        words = json.loads((cut / "words_out.json").read_text(encoding="utf-8"))
        (work / "tokens.txt").write_text("".join(f"{w}|{t}\n" for w, t in words), encoding="utf-8")
        target = work / "subtitles.json"
        try:
            old = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else []
        except ValueError:
            old = []
        rows, cleared = carry_english(old, subs)
        target.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        if cleared:
            print(f"⚠ 中文改过，{cleared} 行旧英文已清空：对着当前中文重翻 _work/subtitles.json 的 en")
        print(f"✅ aroll.mp4：DURATION_FRAMES={counted}。高级口播包装走此路线时，字幕、黑透和标题也要在 Remotion 里做。")

    if deferred(project):
        record = {"style": selected, "preview": sha256(project / "_gate/preview.json"),
                  "aroll": sha256(output)}
        (work / "finalized.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
