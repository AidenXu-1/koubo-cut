#!/usr/bin/env python3
"""按 Clip 实际播放的整段或分段人物层检查每帧。用法：matte_qa.py <工程> c1 [c2 ...]"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
try:
    import kit_python  # noqa: F401
except ImportError:
    pass
import argparse
import json
import math
import re
import subprocess
from contextlib import contextmanager

import numpy as np

FPS = 30
W, H = 180, 320


def probe(path):
    if not path.is_file():
        raise ValueError(f"缺少 {path.name}")
    result = subprocess.check_output(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0",
                                      "-show_entries", "stream=width,height,nb_read_packets,r_frame_rate", "-of", "json", str(path)])
    stream = json.loads(result)["streams"][0]
    if stream["r_frame_rate"] != "30/1":
        raise ValueError(f"{path.name} 不是 30fps")
    return int(stream["width"]), int(stream["height"]), int(stream["nb_read_packets"])


def windows(project, clip, total):
    """和 kit.tsx 的 PersonFront 同步，先扩展合并，再按 JS Math.round 转换为帧。"""
    if not re.fullmatch(r"c[0-9]+", clip):
        raise ValueError("切片编号须为 c1、c2 等")
    text = (project / "src/behind.ts").read_text(encoding="utf-8")
    match = re.search(rf"\bBEHIND_{clip.upper()}\b[^=]*=\s*(\[.*?\])\s*;", text, re.S)
    if not match or not (specs := json.loads(match[1])):
        raise ValueError(f"缺少 {clip} 关键词时段")
    merged = []
    for spec in sorted(specs, key=lambda s: s["from_"]):
        start, end = spec["from_"], spec["to"]
        if not 0 <= start < end or start >= total / FPS or not math.isfinite(end):
            raise ValueError(f"关键词时间超出画面：{start}–{end}")
        a, b = max(0, start - 0.2), end + 0.2
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    for a, b in merged:
        start = math.floor(a * FPS + 0.5)
        count = min(total - start, math.floor((b - a) * FPS + 0.5))
        if count <= 0:
            raise ValueError("人物层时段为空")
        yield start, count


@contextmanager
def frames(path, start, count, alpha):
    # 从前一整秒起解码，再按帧号精确定位，避免 WebM 时间戳以毫秒取整造成偏一帧。
    second = max(0, start // FPS - 1)
    skip = start - second * FPS
    channels = 4 if alpha else 3
    args = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-ss", str(second)]
    if alpha:
        args += ["-c:v", "libvpx-vp9"]
    args += ["-i", str(path), "-an", "-vf", f"trim=start_frame={skip},scale={W}:{H}", "-frames:v", str(count),
             "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24", "-"]
    size = W * H * channels
    with subprocess.Popen(args, stdout=subprocess.PIPE) as process:
        def read():
            data = process.stdout.read(size)
            if len(data) != size:
                raise ValueError(f"读不到 {path.name} 的完整画面")
            return np.frombuffer(data, dtype=np.uint8).reshape(H, W, channels)
        try:
            yield read
            if process.wait() != 0:
                raise ValueError(f"{path.name} 解码失败")
        finally:
            if process.poll() is None:
                process.kill()


def check_window(source, matte, start, count, per_window):
    areas, diffs = [], []
    offset = 0 if per_window else start
    with frames(source, start, count, False) as video, frames(matte, offset, count, True) as person:
        for i in range(count):
            base, layer = video(), person()
            mask = layer[:, :, 3] > 200
            area = mask.mean()
            label = f"{matte.name} 第 {start+i} 帧"
            if area < 0.002 or area > 0.998:
                raise ValueError(label + (" 人物遮罩为空" if area < 0.002 else " 人物遮罩整白或透明通道丢失"))
            delta = np.abs(layer[:, :, :3][mask].astype(np.int16) - base[mask]).mean()
            if delta > 12:
                raise ValueError(f"{label} 人物与原画面对不齐，像素差 {delta:.1f}")
            if areas and abs(area - areas[-1]) > 0.12:
                raise ValueError(f"{label} 人物面积突变，请检查抠像")
            areas.append(area)
            diffs.append(delta)
    print(f"{matte.name} 从口播第 {start} 帧起逐帧检查 {count} 帧，像素差最高 {max(diffs):.1f}，人物占比 {min(areas):.1%}–{max(areas):.1%}")


def check(project, clip):
    source = project / f"public/aroll_{clip}.mp4"
    w, h, total = probe(source)
    tsx = project / f"src/{clip.upper()}.tsx"
    code = tsx.read_text(encoding="utf-8") if tsx.exists() else ""
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", code, flags=re.S)
    tag = re.search(r"<Clip\b([^>]*)>", code, re.S)
    if not tag:
        raise ValueError(f"无法确定 {clip} 的实际人物层，请核对 Clip")
    mode = re.search(r"""\bmatte\s*=\s*\{?\s*['"](windows|full)['"]""", tag[1])
    if not mode and re.search(r"\bmatte\s*=", tag[1]):
        raise ValueError('请明确写出 matte="windows" 或 matte="full"')
    per_window = bool(mode and mode[1] == "windows")
    full = project / f"public/person_{clip}.webm"
    if not per_window and probe(full)[2] != total:
        raise ValueError(f"{full.name} 长度和口播不符")
    for i, (start, count) in enumerate(windows(project, clip, total)):
        matte = project / f"public/person_{clip}_w{i}.webm" if per_window else full
        if per_window and probe(matte) != (w, h, count):
            raise ValueError(f"{matte.name} 需与口播一致，分辨率 {w}×{h}，长度 {count} 帧")
        check_window(source, matte, start, count, per_window)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("clips", nargs="+")
    args = parser.parse_args()
    try:
        for name in args.clips:
            check(args.project, name)
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"人物层检查失败：{error}")
