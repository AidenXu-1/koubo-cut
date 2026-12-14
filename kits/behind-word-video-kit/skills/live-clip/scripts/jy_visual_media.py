"""Prepare image and alpha-video layers for editable Jianying projects."""

import json
import os
import statistics
import subprocess
from itertools import count as infinite_count
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

US = 1_000_000
FPS = 30
WIDTH, HEIGHT = 1080, 1920
KIT = Path(__file__).resolve().parents[2]
FONTS = KIT / "behind-word-viz/assets/fonts"
KEY_FONT = FONTS / "猴尊宋体.ttf"
EN_FONT = FONTS / "Cherolina.otf"
LABEL_FONT = FONTS / "SourceHanSansCN-Regular.otf"
RESAMPLE = Image.Resampling.LANCZOS


def call(args, *, capture=False, env=None):
    result = subprocess.run(args, check=False, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                            stderr=subprocess.PIPE, env=env)
    if result.returncode:
        reason = result.stderr.decode(errors="replace").strip()[-1000:]
        raise ValueError(f"{Path(str(args[0])).name} 失败：{reason}")
    return result.stdout


def frame_count(seconds):
    return round(seconds * FPS)


def encode_frames(output, frames, size, *, alpha=False):
    w, h = size
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba" if alpha else "rgb24",
            "-video_size", f"{w}x{h}", "-framerate", str(FPS), "-i", "-", "-an",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
    if alpha:
        args += ["-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16"]
    else:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p"]
    args.append(str(output))
    with subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        try:
            for frame in frames:
                process.stdin.write(frame.tobytes())
        except BrokenPipeError:
            pass
        finally:
            process.stdin.close()
        errors = process.stderr.read().decode(errors="replace")
        if process.wait():
            raise ValueError(f"合成 {output.name} 失败：{errors[-1000:]}")


def decode_frames(path, *, start=0, rate=1, count=None, scaled_size=None):
    w, h = scaled_size or (WIDTH, HEIGHT)
    vf = f"setpts=(PTS-STARTPTS)/{rate:.10f},fps={FPS},scale={w}:{h}:flags=lanczos,setsar=1"
    args = ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.9f}", "-i", str(path), "-an", "-vf", vf]
    if count is not None:
        args += ["-frames:v", str(count)]
    args += ["-threads:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        for _ in range(count) if count is not None else infinite_count():
            raw = process.stdout.read(w * h * 3)
            if not raw:
                break
            if len(raw) != w * h * 3:
                raise ValueError(f"不完整的视频帧：{path.name}")
            yield Image.frombytes("RGB", (w, h), raw)
        errors = process.stderr.read().decode(errors="replace")
        if process.wait():
            raise ValueError(f"无法读取 {path.name}：{errors[-1000:]}")


def media_size(path):
    result = json.loads(call(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
                              "-of", "json", str(path)], capture=True))
    if not result.get("streams"):
        raise ValueError(f"没有视频轨：{path.name}")
    stream = result["streams"][0]
    rotation = sum(round(float(side.get("rotation", 0))) for side in stream.get("side_data_list", []))
    dims = int(stream["width"]), int(stream["height"])
    return dims[::-1] if rotation % 180 else dims


def value_at(segment, property_name, seconds, default):
    group = next((g for g in segment.get("common_keyframes", []) if g.get("property_type") == property_name), None)
    points = group.get("keyframe_list", []) if group else []
    if not points:
        return default
    want = seconds * US
    if want <= points[0].get("time_offset", 0):
        return points[0]["values"][0]
    for a, b in zip(points, points[1:]):
        start, end = a.get("time_offset", 0), b.get("time_offset", 0)
        if start <= want < end:
            x = (want - start) / (end - start)
            y0, y3 = a["values"][0], b["values"][0]
            right, left = a.get("right_control", {}), b.get("left_control", {})
            if not (a.get("curveType") or b.get("curveType")):
                return y0 + (y3 - y0) * x
            x1 = max(0, min(1, right.get("x", 0) / (end - start)))
            x2 = max(0, min(1, 1 + left.get("x", 0) / (end - start)))
            lo, hi = 0, 1
            for _ in range(12):
                mid = (lo + hi) / 2
                if bezier(0, x1, x2, 1, mid) < x:
                    lo = mid
                else:
                    hi = mid
            return bezier(y0, y0 + right.get("y", 0), y3 + left.get("y", 0), y3, (lo + hi) / 2)
    return points[-1]["values"][0]


def bezier(a, b, c, d, t):
    return a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t ** 2 * (1 - t) + d * t ** 3


def clip_geometry(image, segment, offset):
    clip = segment.get("clip") or {}
    scale, pos, flip = clip.get("scale", {}), clip.get("transform", {}), clip.get("flip", {})
    sx = value_at(segment, "KFTypeScaleX", offset, scale.get("x", 1))
    sy = value_at(segment, "KFTypeScaleY", offset, sx * scale.get("y", 1) / (scale.get("x", 1) or 1))
    x = value_at(segment, "KFTypePositionX", offset, pos.get("x", 0))
    y = value_at(segment, "KFTypePositionY", offset, pos.get("y", 0))
    rotation = value_at(segment, "KFTypeRotation", offset, clip.get("rotation", 0))
    if flip.get("horizontal") or flip.get("x"):
        image = ImageOps.mirror(image)
    if flip.get("vertical") or flip.get("y"):
        image = ImageOps.flip(image)
    target = max(1, round(image.width * sx)), max(1, round(image.height * sy))
    if max(target) > 5000:
        raise ValueError("主轨缩放过大，无法安全计算视觉层")
    if target != image.size:
        image = image.resize(target, RESAMPLE)
    if rotation:
        image = image.convert("RGBA").rotate(-rotation, Image.Resampling.BICUBIC, expand=True)
    canvas = Image.new("RGB", (WIDTH, HEIGHT))
    where = round((WIDTH - image.width + x * WIDTH) / 2), round((HEIGHT - image.height - y * HEIGHT) / 2)
    canvas.paste(image, where, image.getchannel("A") if image.mode == "RGBA" else None)
    return canvas


def render_proxy(output, source_draft, main_track, materials, start, end):
    """Read the base video timeline only. Apply its known crop/transform/keyframe positions."""
    segments = sorted(main_track["segments"], key=lambda s: s["target_timerange"].get("start", 0))
    cursor = frame_count(start)
    limit = frame_count(end)
    shots = []
    for seg in segments:
        tr = seg["target_timerange"]
        raw_a = tr.get("start", 0) / US
        raw_b = raw_a + tr["duration"] / US
        lo, hi = max(cursor, frame_count(raw_a)), min(limit, frame_count(raw_b))
        if hi <= lo:
            continue
        if lo != cursor:
            raise ValueError(f"{cursor / FPS:.2f}s 主视频轨存在空白，无法对齐包装")
        source = materials[seg["material_id"]][1]
        sr = seg.get("source_timerange") or {}
        if not source.get("path") or not sr.get("duration"):
            raise ValueError(f"{cursor / FPS:.2f}s 使用复合片段或缺失源素材。需给这一版同轨同帧的干净主画面 `reference_video`")
        if source.get("crop") and any(v not in (0, 1, None) for v in source["crop"].values()):
            raise ValueError(f"{cursor / FPS:.2f}s 有自定义裁切。需给这一版同轨同帧的干净主画面 `reference_video`")
        raw_path = source["path"]
        if raw_path.startswith("##_draftpath_placeholder_"):
            raw_path = str(source_draft) + raw_path.split("_##", 1)[1]
        path = Path(raw_path).expanduser()
        if not path.is_absolute():
            path = source_draft / path
        if not path.is_file():
            raise ValueError(f"找不到主素材：{raw_path}")
        speed = sr["duration"] / tr["duration"]
        if any(materials.get(ref, (None, {}))[1].get("curve_speed") for ref in seg.get("extra_material_refs", [])):
            raise ValueError(f"{cursor / FPS:.2f}s 有曲线变速。需给这一版同轨同帧的干净主画面 `reference_video`")
        offset = max(0, lo / FPS - raw_a)
        shots.append((path, seg, offset, speed, sr.get("start", 0) / US + offset * speed, hi - lo))
        cursor = hi
        if cursor == limit:
            break
    if cursor != limit:
        raise ValueError(f"{cursor / FPS:.2f}s 后没有对应主画面")

    def frames():
        for path, seg, offset, speed, source_in, count in shots:
            w, h = media_size(path)
            ratio = min(WIDTH / w, HEIGHT / h)
            size = max(2, round(w * ratio / 2) * 2), max(2, round(h * ratio / 2) * 2)
            seen = 0
            last = None
            for i, frame in enumerate(decode_frames(path, start=source_in, rate=speed, count=count, scaled_size=size)):
                last = frame
                yield clip_geometry(frame, seg, offset + i / FPS)
                seen += 1
            if seen == count - 1 and last is not None:
                yield clip_geometry(last, seg, offset + seen / FPS)
            elif seen != count:
                raise ValueError(f"{path.name} 缺 {count - seen} 帧，不能替换经确认的画面")

    encode_frames(output, frames(), (WIDTH, HEIGHT))


def build_vision_executable(source, target):
    if not target.exists():
        env = {**os.environ, "CLANG_MODULE_CACHE_PATH": str(target.parent / "clang-cache")}
        call(["swiftc", "-O", str(source), "-o", str(target)], env=env)
    return target


def person_masks(proxy, directory, expected):
    binary = build_vision_executable(KIT / "behind-word-viz/scripts/seg.swift", directory / "segment-person")
    target = directory / f"{proxy.stem}.gray"
    with target.open("wb") as file:
        process = subprocess.run([str(binary), str(proxy), str(WIDTH), str(HEIGHT)], stdout=file, stderr=subprocess.PIPE)
    if process.returncode or target.stat().st_size != WIDTH * HEIGHT * expected:
        produced = target.stat().st_size // (WIDTH * HEIGHT)
        stderr = process.stderr.decode(errors="replace").strip()[-240:]
        raise ValueError(f"Vision 人像分割需与画面逐帧对齐，得到 {produced}/{expected} 帧。{stderr}")
    masks = np.memmap(target, mode="r", dtype=np.uint8, shape=(expected, HEIGHT, WIDTH))
    sampled = masks[::max(1, expected // 24)]
    coverage = (sampled > 128).mean(axis=(1, 2))
    if len(coverage) == 0 or ((coverage < 0.015) | (coverage > 0.90)).mean() > 0.2:
        raise ValueError("Vision 未稳定识别人物；没有生成假遮挡，请检查这段镜头")
    return masks


def word_overlay(proxy, output, directory, count, zh, en="", spec=None):
    options = spec or {}
    masks = person_masks(proxy, directory, count)
    nominal = int(options.get("size", 228))
    if not 100 <= nominal <= 310:
        raise ValueError("关键词字号范围为 100–310 像素")
    fonts = [ImageFont.truetype(KEY_FONT, nominal), ImageFont.truetype(EN_FONT, 64)]
    while fonts[0].getlength(zh) > WIDTH - 110 and fonts[0].size > 48:
        fonts[0] = ImageFont.truetype(KEY_FONT, round(fonts[0].size * 0.92))
    fs = fonts[0].size
    tops = []
    x0 = max(0, round((WIDTH - fonts[0].getlength(zh)) / 2))
    for mask in masks[::max(1, count // 24)]:
        rows = np.where((mask[:, x0:WIDTH - x0] > 128).sum(axis=1) > 28)[0]
        if len(rows):
            tops.append(int(rows[0]))
    if not tops:
        raise ValueError(f"「{zh}」附近未找到人像，不能保证真实遮挡")
    box = fonts[0].getbbox(zh, anchor="mm")
    # Measure visible glyphs, not the font box. Let the upper outline of the hair cut into the lower word.
    target = np.percentile(tops, 12) + (box[3] - box[1]) * 0.145 - box[3]
    cy = float(options.get("y", target / HEIGHT)) * HEIGHT
    cy = int(max(fs, min(HEIGHT * 0.68, cy)))
    raw = Image.new("L", (WIDTH, HEIGHT))
    ImageDraw.Draw(raw).text((WIDTH // 2, cy), zh, font=fonts[0], anchor="mm", fill=255)
    shadow = Image.new("RGBA", (WIDTH, HEIGHT), (23, 21, 18, 0))
    blurred = raw.filter(ImageFilter.GaussianBlur(14)).point(lambda v: round(v * .62))
    shadow.putalpha(blurred)
    panel = Image.new("RGBA", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(panel)
    draw.text((WIDTH // 2, cy), zh, font=fonts[0], anchor="mm", fill=(255, 253, 244, 255))
    if en:
        draw.text((min(WIDTH - 60, round((WIDTH + fonts[0].getlength(zh)) / 2 + 20)), cy + fs // 3),
                  en.lower(), font=fonts[1], anchor="ra", fill=(255, 236, 138, 255))
    filled = np.asarray(raw)
    if not np.any((filled > 100)[None, :, :] & (masks[::max(1, count // 24)] > 128)):
        raise ValueError(f"「{zh}」和人物在画面上没有交叠；请调 `y` 或换位置可用的原片段")
    panel = Image.alpha_composite(shadow, panel)

    def frames():
        for i, mask in enumerate(masks):
            enter = ease(min(1, (i + 1) / min(10, max(3, count // 4))))
            leave = ease(min(1, (count - i - 1) / min(8, max(3, count // 4))))
            layer = Image.new("RGBA", (WIDTH, HEIGHT))
            layer.paste(panel, (0, round(25 * (1 - enter) - 8 * (1 - leave))))
            dst_alpha = np.asarray(layer.getchannel("A"), dtype=np.uint16)
            alpha = np.rint((dst_alpha * (255 - mask).astype(np.uint16) / 255) * min(enter, leave)).astype(np.uint8)
            layer.putalpha(Image.fromarray(alpha))
            yield layer

    encode_frames(output, frames(), (WIDTH, HEIGHT), alpha=True)
    return {"x": round(WIDTH / 2), "y": cy, "unit": f"{WIDTH}×{HEIGHT} 像素", "samples": len(tops)}


def face_samples(proxy, work):
    frame_dir = work / f"{proxy.stem}-faces"
    frame_dir.mkdir()
    call(["ffmpeg", "-nostdin", "-v", "error", "-i", str(proxy), "-vf", "fps=10,scale=540:960", "-q:v", "3",
          str(frame_dir / "%06d.jpg")])
    binary = build_vision_executable(KIT / "pip-board-viz/scripts/face/faces.swift", work / "detect-face")
    rows = [json.loads(row)["faces"] for row in call([str(binary), str(frame_dir)], capture=True).splitlines()]
    known = [max(boxes, key=lambda b: b[3]) for boxes in rows if boxes]
    if not known or len(known) < len(rows) * 0.6:
        raise ValueError("圆窗段无法稳定定位人脸；请换镜头或在该场景给人工取景 `face: [x, y, h]`")
    prior = known[0]
    positions = []
    for boxes in rows:
        if boxes:
            prior = min(boxes, key=lambda box: abs(box[0] - prior[0]) + abs(box[1] - prior[1]) + 0.4 * abs(box[3] - prior[3]))
        positions.append([prior[0], prior[1], prior[3]])
    smooth = [[statistics.median(p[d] for p in positions[max(0, i - 2):i + 3]) for d in range(3)]
              for i in range(len(positions))]
    return smooth, len(known) / len(rows)


def ease(value):
    t = min(1.0, max(0.0, value))
    return t * t * (3 - 2 * t)


PIP_RECT = (712, 330, 300, 300)


def pip_circle(proxy, output, ring, work, count, face=None):
    samples, confidence = ([face], None) if face is not None else face_samples(proxy, work)
    x, y, size, _ = PIP_RECT
    pad = 5
    border = Image.new("RGBA", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(border)
    draw.ellipse((x - pad, y - pad, x + size + pad - 1, y + size + pad - 1), outline=(230, 187, 109, 240), width=6)
    draw.arc((x - pad, y - pad, x + size + pad - 1, y + size + pad - 1), 200, 302, fill=(255, 237, 183, 255), width=4)
    border.save(ring)
    transition = min(8, max(4, count // 5))
    mask = Image.new("L", (size, size))
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(.45))

    def frames():
        for i, image in enumerate(decode_frames(proxy, count=count)):
            cursor = i / 3
            a, b = samples[min(int(cursor), len(samples) - 1)], samples[min(int(cursor) + 1, len(samples) - 1)]
            fx, fy, fh = (a[d] + (b[d] - a[d]) * (cursor % 1) for d in range(3))
            side = min(WIDTH, max(270, round(fh * HEIGHT * 2.25)))
            left = min(WIDTH - side, max(0, round(fx * WIDTH - side * 0.5)))
            top = min(HEIGHT - side, max(0, round(fy * HEIGHT - side * 0.39)))
            tile = image.crop((left, top, left + side, top + side)).resize((size, size), RESAMPLE)
            overlay = Image.new("RGBA", (WIDTH, HEIGHT))
            overlay.paste(tile.convert("RGBA"), (x, y), mask)
            yield overlay

    encode_frames(output, frames(), (WIDTH, HEIGHT), alpha=True)
    return {"face_coverage": confidence, "manual_face": face is not None, "samples": len(samples),
            "circle_rect": list(PIP_RECT), "transition": transition / FPS}
