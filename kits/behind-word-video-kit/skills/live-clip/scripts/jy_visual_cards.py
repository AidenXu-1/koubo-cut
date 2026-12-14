"""Draw original, source-backed visual layers at the portrait delivery size."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps, PngImagePlugin

from jy_visual_media import HEIGHT, RESAMPLE, WIDTH, call

INK = (36, 34, 30, 255)
PAPER = (244, 239, 227, 255)
YELLOW = (255, 236, 138, 255)
RUST = (177, 65, 47, 255)


def blank():
    return Image.new("RGBA", (WIDTH, HEIGHT))


def photographic_card(path, source, x, y, width, height, *, tilt=0, border=12, mark=None):
    w, h = width + 2 * border, height + 2 * border
    plate = Image.new("RGBA", (w, h), PAPER)
    with Image.open(source) as image:
        photo = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (width, height), RESAMPLE)
    plate.paste(photo, (border, border))
    if mark:
        draw = ImageDraw.Draw(plate)
        draw.line((border + 12, h - border - 12, border + 66, h - border - 12), fill=YELLOW, width=5)
    if tilt:
        plate = plate.rotate(tilt, expand=True, resample=Image.Resampling.BICUBIC)
    left, top = round(x - plate.width / 2), round(y - plate.height / 2)
    dark = blank()
    shadow = Image.new("L", dark.size)
    shadow.paste(plate.getchannel("A"), (left, top + 16))
    dark.putalpha(shadow.filter(ImageFilter.GaussianBlur(22)).point(lambda v: round(v * .63)))
    dark.alpha_composite(plate, (left, top))
    meta = PngImagePlugin.PngInfo()
    if not tilt:
        meta.add_text("koubo_photo_rect", ",".join(map(str, (left + border, top + border,
                                                                  left + border + width, top + border + height))))
    dark.save(path, pnginfo=meta)


def waveform_panels(path, cursor_file, audio, at, to, x, y, width, *, band=88):
    samples = np.frombuffer(call(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(at), "-i", str(audio),
                                 "-t", str(to - at), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                                capture=True), dtype="<i2").astype(float)
    if not len(samples) or not samples.any():
        raise ValueError("这段声音没有可用的波形样本")
    left, right = round(x - width / 2), round(x + width / 2)
    picture, playhead = blank(), blank()
    points = np.array_split(samples, max(30, width // 7))
    amplitude = [np.max(np.abs(p)) if len(p) else 0 for p in points]
    top = float(np.percentile(amplitude, 93))
    if top <= 0:
        top = max(amplitude)
    ink = ImageDraw.Draw(picture)
    ink.rounded_rectangle((left, y - band // 2 - 12, right, y + band // 2 + 12), radius=7, fill=(21, 23, 22, 218))
    ink.line((left + 12, y, right - 12, y), fill=(225, 224, 213, 127), width=2)
    for i, value in enumerate(amplitude):
        xp = left + 15 + (width - 30) * i / (len(amplitude) - 1)
        h = max(1, round((min(1.16, value / top) ** .78) * band * .39))
        ink.line((xp, y - h, xp, y + h), width=3, fill=(240, 233, 214, 222))
    picture.save(path)
    draw = ImageDraw.Draw(playhead)
    xp = left + 15
    draw.line((xp, y - band // 2 - 5, xp, y + band // 2 + 5), width=4, fill=YELLOW)
    draw.polygon(((xp - 8, y - band // 2 - 9), (xp + 8, y - band // 2 - 9), (xp, y - band // 2 + 3)), fill=YELLOW)
    playhead.save(cursor_file)
    return width - 30


def proof_paper(path, x, y, width, height):
    image = blank()
    left, top = round(x - width / 2), round(y - height / 2)
    rectangle = (left, top, left + width, top + height)
    alpha = Image.new("L", image.size)
    ImageDraw.Draw(alpha).rounded_rectangle((left, top + 14, left + width, top + height + 14), 14, fill=170)
    image.putalpha(alpha.filter(ImageFilter.GaussianBlur(20)))
    panel = blank()
    draw = ImageDraw.Draw(panel)
    draw.rounded_rectangle(rectangle, 9, fill=PAPER)
    # 纸面只保留边缘装饰，避开可编辑字形的笔画。
    draw.line((left + 12, top + 30, left + 12, top + height - 30), fill=(162, 134, 90, 202), width=4)
    Image.alpha_composite(image, panel).save(path)


def proof_mark(path, x, y, width):
    picture = blank()
    draw = ImageDraw.Draw(picture)
    start = round(x + width / 2 - 61)
    draw.line((start, y + 4, start + 13, y + 17, start + 40, y - 14),
              fill=RUST, width=5, joint="curve")
    picture.save(path)


def route_points(tail, tip, bend=46):
    dx, dy = tip[0] - tail[0], tip[1] - tail[1]
    length = math.hypot(dx, dy)
    if length < .01:
        return [tail, tip]
    offsets = -dy * bend / length, dx * bend / length
    return [(tail[0] + dx * t + offsets[0] * math.sin(math.pi * t),
             tail[1] + dy * t + offsets[1] * math.sin(math.pi * t)) for t in np.linspace(0, 1, 66)]


def arrow_frame(points, progress, *, bright=False):
    image = blank()
    draw = ImageDraw.Draw(image)
    d = max(2, min(len(points), round(len(points) * progress)))
    path = points[:d]
    color = (242, 219, 147, 255) if bright else (209, 204, 192, 255)
    draw.line(path, fill=color, width=6 if bright else 5, joint="curve")
    if progress <= .15:
        return image
    px, py = path[-1]
    ax, ay = path[-2]
    dx, dy = px - ax, py - ay
    length = math.hypot(dx, dy) or 1
    dx, dy = dx / length, dy / length
    draw.polygon([(px + dx * 5, py + dy * 5), (px - dx * 13 + dy * 8, py - dy * 13 - dx * 8),
                  (px - dx * 13 - dy * 8, py - dy * 13 + dx * 8)], fill=color)
    return image
