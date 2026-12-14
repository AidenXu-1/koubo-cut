"""按真实时间与位置分别抽查中英文字幕笔画。可疑帧需人工复看，本工具不识字。"""
import kit_python  # select the prepared local interpreter
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/jianying-draft/scripts"))

WIDTH, HEIGHT = 540, 960
LABELS = {"zh": "中文", "en": "英文"}


def _cues(draft, ids):
    import jy
    path, info = jy.load(str(draft))
    material = jy.material_index(info)
    report = path.parent / ".koubo-visual.json"
    bilingual = json.loads(report.read_text(encoding="utf-8")).get("bilingual", {}) if report.is_file() else {}
    # 粗剪轨道清单不含精剪新建的英文轨。用户改过轨道名仍应按原标识定位。
    english = set(bilingual.get("en_track_ids", ()))
    chinese = set(bilingual.get("zh_track_ids", ()))
    for track in info["tracks"]:
        if track["type"] != "text":
            continue
        is_en = track["id"] in english if english else track.get("name") == "口播英文字幕"
        if not is_en and ((chinese and track["id"] not in chinese) or
                          (ids is not None and track["id"] not in ids)):
            continue
        for seg in track["segments"]:
            txt = material[seg["material_id"]][1]
            if not is_en and txt.get("type") != "subtitle":
                continue
            text = jy.text_of(txt).strip()
            if not text:
                continue
            transform = (seg.get("clip") or {}).get("transform") or {}
            x = round((1 + transform.get("x", 0))*WIDTH/2)
            y = round((1 - transform.get("y", -.628 if is_en else -.56))*HEIGHT/2)
            span = seg["target_timerange"]
            start = span.get("start", 0)/1e6
            yield ("en" if is_en else "zh", start, start + span["duration"]/1e6, x, y, len(text))


def _strokes(frame, lang, x, y, length):
    # 在 540×960 上，默认中文笔画约 29 像素高，英文约 13，中心相隔约 33。
    # 只看各自中心区域；在同一行找两侧都较暗的细亮笔画，避免把底框边缘当成字。
    radius, step = (8, 3) if lang == "en" else (13, 5)
    if not (radius <= y < frame.shape[0] - radius and 0 <= x < WIDTH):
        return False
    half = min(220, 20 + length * (6 if lang == "en" else 17))
    block = frame[y-radius:y+radius+1, max(0,x-half):x+half].astype(np.int16)
    center = block[:, step:-step]
    strokes = (center >= 145) & (center - np.maximum(block[:, :-2*step], block[:, 2*step:]) >= 45)
    # 数每行独立的亮段，短语“OK”等也要能通过。单条横线或竖框不能当作长句。
    runs = (strokes[:, 1:] & ~strokes[:, :-1]).sum(axis=1)
    return np.count_nonzero(runs >= min(8, 1 + length//2)) >= 3


def inspect(file, draft, ids=None):
    checks = {k: {"cues": 0, "checked": 0, "suspect": []} for k in LABELS}
    cues = list(_cues(draft, ids))
    if not cues:
        return {"checked":0, "warning":"没有可定位的中英文字幕，请逐条查看实际成片",
                "suspect":[], "by_language":checks}
    # 单次顺序解码，仅输出覆盖两行字幕的灰度条带，在成片帧率下定位短句。
    rate = subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
                                    "stream=avg_frame_rate","-of","csv=p=0",str(file)],text=True).strip().split(",")[0]
    fps = float(Fraction(rate))
    if not 1 <= fps <= 240:
        raise ValueError("成片帧率异常")
    points = {}
    for lang, a, b, x, y, length in cues:
        checks[lang]["cues"] += 1
        for phase in ((.22,.5,.78) if b-a >= .75 else (.5,)):
            i = round((a+(b-a)*phase)*fps)
            if i/fps < a:
                i += 1
            if i/fps >= b:
                i = max(0, i-1)
            points.setdefault(i,[]).append((lang,a,b,x,y,length))
    rows = [max(0, min(HEIGHT-1, c[4])) for c in cues]
    top = max(0, min(rows)-16)
    height = min(HEIGHT, max(rows)+17) - top
    cmd = ["ffmpeg","-nostdin","-v","error","-xerror","-i",str(file),"-an","-vf",
           f"scale={WIDTH}:{HEIGHT}:flags=area,format=gray,crop={WIDTH}:{height}:0:{top}",
           "-fps_mode","passthrough","-f","rawvideo","-"]
    size = WIDTH*height
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as stream:
        n = 0
        while raw := stream.stdout.read(size):
            if len(raw) != size:
                raise ValueError("验片解码中断")
            samples = points.pop(n, ())
            if samples:
                frame = np.frombuffer(raw, np.uint8).reshape(height, WIDTH)
                for lang,a,b,x,y,length in samples:
                    checks[lang]["checked"] += 1
                    overlap = any(s[0] != lang and abs(s[4]-y) < 22 for s in samples)
                    if overlap or not a <= n/fps < b or not _strokes(frame, lang, x, y-top, length):
                        checks[lang]["suspect"].append(round(n/fps if a <= n/fps < b else (a+b)/2, 3))
            n += 1
        if stream.wait():
            raise ValueError("正式文件无法完整解码，检查画面或重新导出")
    for samples in points.values():
        for lang,a,b,*_ in samples:
            checks[lang]["suspect"].append(round((a+b)/2,3))
    warnings = []
    for lang, result in checks.items():
        result["suspect"] = sorted(set(result["suspect"]))
        if not result["cues"]:
            warnings.append("未定位到" + LABELS[lang] + "字幕轨")
        elif result["suspect"]:
            warnings.append("需核对" + LABELS[lang] + "字幕可见性和图层顺序")
    if checks["zh"]["cues"] * checks["en"]["cues"] and checks["zh"]["cues"] != checks["en"]["cues"]:
        warnings.append("中英文字幕条数不一致，需逐句复核")
    return {"checked":sum(r["checked"] for r in checks.values()), "by_language":checks,
            "suspect":sorted({t for r in checks.values() for t in r["suspect"]}),
            "warning":"，".join(warnings)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("draft", type=Path)
    a = p.parse_args()
    result = inspect(a.video.resolve(strict=True),a.draft.resolve(strict=True))
    print(json.dumps(result,ensure_ascii=False))
    sys.exit(1 if result["warning"] else 0)
