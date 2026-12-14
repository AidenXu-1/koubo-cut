"""剪映圆窗内的原创运动图层。位置、缩放、透明度均为可编辑的原生关键帧。"""
import math
from pathlib import Path

from PIL import Image, ImageOps

from jy_visual_media import FPS, WIDTH, HEIGHT, PIP_RECT, RESAMPLE, frame_count, ease


def board_end(a, b):
    """Leave the same return to the speaker for every type of board."""
    reveal = min(6, max(2, round((b - a) * FPS * .14)))
    return (frame_count(b) - reveal) / FPS


def number(value):
    if type(value) not in (int, float) or abs(value) > 1e300 or not math.isfinite(value):
        raise ValueError("图层坐标、宽度和缩放需为有限数字")
    return value


def graphic(path):
    if not path.is_file():
        raise ValueError(f"找不到运动图层素材 {path.name}")
    with Image.open(path) as raw:
        if getattr(raw, "n_frames", 1) != 1:
            raise ValueError("运动层要用单张图，运动交给剪映关键帧")
        image = ImageOps.exif_transpose(raw).convert("RGBA")
    box = image.getchannel("A").point(lambda a: 255 if a >= 16 else 0).getbbox()
    if box is None:
        raise ValueError(f"运动图层没有可见内容 {path.name}")
    return image.crop(box)


def samples(points, timing):
    """Interpolate in screen space, keeping exact authored beats and no overshoot."""
    out = [points[0]]
    for left, right in zip(points, points[1:]):
        n = right[0] - left[0]
        if n <= 0:
            raise ValueError("轨迹时刻按 30 帧取整后须递增")
        if timing == "smooth" and left[1:] != right[1:]:
            for i in range(1, min(n, 12)):
                f = round(n * i / min(n, 12))
                k = ease(f / n)
                out.append((left[0]+f, *(x+(y-x)*k for x, y in zip(left[1:], right[1:]))))
        out.append(right)
    return out


def moving(points, start, stop):
    # Ignore an invisible jump on the first or last frame, and subpixel jitter.
    shown = []
    for left, right in zip(points, points[1:]):
        for frame in (max(start, left[0]), min(stop, right[0])):
            if left[0] <= frame <= right[0] and start <= frame <= stop:
                t = (frame-left[0]) / (right[0]-left[0])
                shown.append(tuple(x+(y-x)*t for x, y in zip(left[1:], right[1:])))
    return any(max(col) - min(col) >= 2 for col in zip(*shown))


def plan(writer, scene):
    a, b = writer.interval(scene)
    end = board_end(a, b)
    if scene.get("kind") != "motion" or any(k in scene for k in ("nodes", "edges", "focus")):
        raise ValueError("同一场选连续演绎或节点连线，两种可分场使用")
    if not isinstance(scene.get("relation"), str) or not scene["relation"].strip():
        raise ValueError("写明运动在表现哪种真实关系或变化")
    if not isinstance(scene.get("layers"), list) or not scene["layers"] or frame_count(b - a) < 24:
        raise ValueError("连续演绎场景至少 0.8 秒，需有实际图层")
    result = []
    for i, layer in enumerate(scene["layers"], 1):
        label = layer.get("name", f"图层 {i}") if isinstance(layer, dict) else None
        if not isinstance(label, str) or not label.strip() or not isinstance(layer.get("image"), str):
            raise ValueError("运动图层需指定图片，名称不可留空")
        image = (writer.dir / Path(layer["image"]).expanduser()).resolve()
        art = graphic(image)
        width = number(layer.get("width", art.width))
        timing = layer.get("ease", "smooth")
        path = layer.get("path")
        if timing not in ("smooth", "linear") or not isinstance(path, list) or not path:
            raise ValueError("提供路径 path，缓动 ease 可用 smooth 或 linear")
        points = []
        for p in path:
            if not isinstance(p, list) or len(p) not in (3, 4) or isinstance(p[0], bool):
                raise ValueError("每个路径点要有全片秒数、中心 x、中心 y，可选缩放")
            if not isinstance(p[0], str):
                number(p[0])
            f = frame_count(writer.exact_time(p[0]))
            x, y = number(p[1]) * WIDTH, number(p[2]) * HEIGHT
            w = width * (number(p[3]) if len(p) == 4 else 1)
            h = w * art.height / art.width
            # The safe rectangle is convex, and all interpolated corners stay inside it.
            if not (width > 0 and w >= 1 and h >= 1 and 48 <= x-w/2 and x+w/2 <= WIDTH-48
                    and PIP_RECT[1]+PIP_RECT[3]+18 <= y-h/2 and y+h/2 <= 1390):
                raise ValueError(f"{label} 超出圆窗和字幕间的安全区，检查中心和尺寸")
            points.append((f, x, y, w))
        first = writer.exact_time(layer["at"]) if "at" in layer else points[0][0]/FPS
        last = writer.exact_time(layer["to"]) if "to" in layer else end
        start, stop = frame_count(first), frame_count(last)
        if not (a <= first < last <= end and stop-start >= 4 and start <= points[0][0] and points[-1][0] <= stop):
            raise ValueError(f"{label} 要在本层可见时段内运动，场景留回场后可用 {a:g} 到 {end:g} 秒")
        if points[0][0] > start:
            points.insert(0, (start, *points[0][1:]))
        if points[-1][0] < stop:
            points.append((stop, *points[-1][1:]))
        keys = samples(points, timing)
        # Store the graphic at its largest size, never magnify a thumbnail.
        peak = max(p[3] for p in points)
        size = round(peak), max(1, round(peak * art.height / art.width))
        art = art.resize(size, RESAMPLE)
        if art.getchannel("A").getextrema()[1] < 16:
            raise ValueError(f"{label} 缩放后没有可见内容，换清晰素材或调整大小")
        motion = [((f-start)/FPS, x-WIDTH/2, y-HEIGHT/2, w/peak) for f,x,y,w in keys]
        fade = min(5, (stop-start)//3)
        active = moving(keys, start+math.ceil(fade/2), stop-math.ceil(fade/2))
        result.append(dict(name=label, graphic=art, at=first, to=last, moving=active,
                           motion=motion, fade=fade/FPS))
    if not any(item["moving"] for item in result):
        raise ValueError("连续演绎需要可见的位置或尺度变化，只有静图或淡入淡出时请重新设计")
    return result


def write_layers(writer, layers, prefix):
    records = []
    for index, layer in enumerate(layers, 1):
        path = writer.assets / f"{prefix}-layer-{index:02d}.png"
        image = layer["graphic"]
        w, h = image.size
        canvas = Image.new("RGBA", (WIDTH, HEIGHT))
        canvas.alpha_composite(image, ((WIDTH-w)//2, (HEIGHT-h)//2))
        canvas.save(path)
        fade = layer["fade"]
        a, b = layer["at"], layer["to"]
        segment = writer.image_layer(path, a, b, f"演绎 · {layer['name']}",
                                     writer.fade(b-a, fade, fade), layer["motion"])
        records.append(dict(name=layer["name"], at=a, to=b, asset=path.name,
                            segment_id=segment["id"], keyframes=len(layer["motion"]), moving=layer["moving"]))
    return records


def verify(saved, writer):
    """Read back the independent layers and compare the exact native motion."""
    layers = [row for v in writer.detail if v.get("kind") == "motion" and v["role"] == "pip-board"
              for row in v["layers"]]
    if not layers:
        return
    expected = {s["id"]: s for tr in writer.additions for s in tr["segments"]}
    actual = {s["id"]: s for tr in saved["tracks"] if tr["type"] == "video" for s in tr["segments"]}
    for row in layers:
        sid = row["segment_id"]
        segment = actual.get(sid)
        if segment != expected[sid]:
            raise ValueError(f"运动图层回读不符 {row['name']}")
        groups = {g["property_type"]: g["keyframe_list"] for g in segment["common_keyframes"]}
        for prop in ("KFTypePositionX", "KFTypePositionY", "KFTypeScaleX", "KFTypeAlpha"):
            keys = groups.get(prop, [])
            offsets = [k.get("time_offset", 0) for k in keys]
            if (len(keys) != (4 if prop == "KFTypeAlpha" else row["keyframes"])
                    or offsets != sorted(set(offsets)) or offsets[0] != 0
                    or abs(offsets[-1] - segment["target_timerange"]["duration"]) > 1):
                raise ValueError(f"运动图层关键帧不完整 {row['name']}")
