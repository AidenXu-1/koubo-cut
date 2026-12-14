"""在剪映保存的实际片段中找回片头。轨道可换名，文案和起止时间以手调后的版本为准。"""
import json
import math
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageFont

from jy import material_index
from jy_audio import real_path
from jy_pack import FONT_CN, FONT_EN
from jy_visual_media import FPS, HEIGHT, WIDTH, value_at
from opening_style import require_chinese, require_english


@lru_cache(maxsize=6)
def _glyphs(path, modified):
    with TTFont(path, lazy=True) as font:
        return frozenset(font.getBestCmap() or {})


def _check_glyphs(path, text):
    path = Path(path).expanduser()
    if not path.is_file():
        raise ValueError(f"缺少片头字体 {path.name}")
    available = _glyphs(path, path.stat().st_mtime_ns)
    missing = "".join(dict.fromkeys(c for c in text if not c.isspace() and ord(c) not in available))
    if missing:
        raise ValueError(f"片头字体 {path.name} 缺字「{missing}」，请调整文案，避免出现方框或换字体")


def opening_lines(title):
    if not isinstance(title, dict) or not title:
        raise ValueError("两种剪映包装都需要片头 title，写中文标题和手写英文 en")
    if title.get("line") and (title.get("line1") or title.get("line2")):
        raise ValueError("单行用 line，双行用 line1 和 line2")
    rows = [title.get("line") or title.get("line1")]
    if title.get("line2"):
        rows.append(title["line2"])
    if any(not isinstance(s, str) or not s.strip() or len(s.splitlines()) != 1 for s in rows):
        raise ValueError("请为片头填写一行或两行中文，各行不能留空")
    zh = require_chinese("".join(rows))
    en = require_english(title.get("en"))
    _check_glyphs(FONT_CN, zh)
    _check_glyphs(FONT_EN, en)
    return [s.strip() for s in rows], en


def _text(material, role, draft):
    english = role == "en"
    family = "Cherolina" if english else "HouZunSongTi"
    body = json.loads(material["content"])
    text = body.get("text")
    if (material.get("type") != "text" or not isinstance(text, str) or not text.strip()
            or len(text.splitlines()) != 1 or not body.get("styles")):
        raise ValueError("片头要用独立的标题文字层，不可用空行或口播字幕替代")
    if english and text.strip() != require_english(text):
        raise ValueError("片头手写英文使用小写")
    sizes = []
    for style in body["styles"]:
        path = style.get("font", {}).get("path")
        if not path or not (font_path := Path(real_path(path, draft)).expanduser()).is_file():
            raise ValueError("片头字体文件缺失，请核对猴尊宋体和 Cherolina")
        font = ImageFont.truetype(str(font_path), 90)
        fallback = Path(real_path(material.get("font_path") or path, draft)).expanduser()
        if (font.getname()[0] != family or not fallback.is_file()
                or (fallback != font_path and ImageFont.truetype(str(fallback), 90).getname()[0] != family)):
            raise ValueError("片头中文用猴尊宋体，英文用 Cherolina，检查实际文字样式")
        _check_glyphs(font_path, text)
        fill = style.get("fill", {})
        design = fill.get("content", {})
        if not all(.25 < alpha <= 1 for alpha in (material.get("text_alpha", 1), material.get("global_alpha", 1),
                                                 style.get("alpha", 1), fill.get("alpha", 1))):
            raise ValueError("片头文字过淡或透明")
        if role == "line2":
            gradient = design.get("gradient", {})
            colors = gradient.get("color", [])
            if (design.get("render_type") != "gradient" or len(colors) < 2 or min(colors[0]) < .9
                    or min(colors[-1][:2]) < .85 or not .5 <= colors[-1][2] < .9
                    or min(gradient.get("alpha", [1])) < .25):
                raise ValueError("片头第二行保留白到淡黄的渐变")
        else:
            rgb = design.get("solid", {}).get("color", [])
            if (design.get("render_type") != "solid" or len(rgb) != 3 or
                    not (rgb[0] >= .9 and .75 <= rgb[1] <= 1 and 0 <= rgb[2] <= .75 if english else min(rgb) >= .9)):
                raise ValueError("片头中文首行用白色，下方手写英文用金黄色")
        sizes.append(float(style["size"]))
    # 1080p 剪映 15 号字约 90 像素。只排除明显出画，手写字的实际边缘还需看片。
    left, _, right, _ = font.getbbox(text)
    return text.strip(), (right-left)*max(sizes)/15, min(sizes)*6


def _scrim(path):
    with Image.open(path) as img:
        if img.size != (WIDTH, HEIGHT) or "A" not in img.getbands():
            raise ValueError("黑透缺少原尺寸透明图层")
        return img.convert("RGBA").resize((3, 31), Image.Resampling.BOX)


def _shade_visible(img, pose, full):
    # 从成片边缘反推黑透素材上的位置，防止素材本身合格但暗部已被缩放裁掉。
    x, y, sx, sy, alpha, angle = pose
    if not (.35 < alpha <= 1 and min(sx, sy) > 0):
        return False
    c, s = math.cos(angle), math.sin(angle)
    def pixel(u, v):
        dx, dy = (u-x)*WIDTH, (v-y)*HEIGHT
        a, b = .5+(c*dx+s*dy)/(sx*WIDTH), .5+(c*dy-s*dx)/(sy*HEIGHT)
        if 0 <= a < 1 and 0 <= b < 1:
            return img.getpixel((int(a*img.width), int(b*img.height)))
        return (0, 0, 0, 0)
    for u in (.03, .5, .97):
        if pixel(u, .5)[3] > 35:
            return False
        for v in ((.03, .97) if full else (.03,)):
            edge = pixel(u, v)
            if max(edge[:3]) > 75 or edge[3] < 40 or edge[3] <= pixel(u, .16 if v < .5 else .84)[3]:
                return False
    return True


def _pose(seg, seconds):
    local = seconds - seg["target_timerange"].get("start", 0)/1e6
    clip = seg.get("clip", {})
    def read(key, default):
        return value_at(seg, "KFType"+key, local, default)
    x = read("PositionX", clip.get("transform", {}).get("x", 0))
    y = read("PositionY", clip.get("transform", {}).get("y", 0))
    scale = clip.get("scale", {})
    sx = read("ScaleX", scale.get("x", 1))
    sy = read("ScaleY", sx * scale.get("y", 1) / (scale.get("x", 1) or 1))
    angle = math.radians(math.remainder(read("Rotation", clip.get("rotation", 0)), 360))
    alpha = read("Alpha", 1) * read("GlobalAlpha", 1) * clip.get("alpha", 1)
    return (x+1)/2, (1-y)/2, sx, sy, alpha, angle


def _full_scrim(seg, start, duration, total, img):
    if start > 1/FPS or start+duration < total - 1/FPS:
        raise ValueError("上下黑透应覆盖整条视频")
    # 不能只在审片的开头露一下，后段再用关键帧藏走。
    times = {start + p.get("time_offset", 0)/1e6 for g in seg.get("common_keyframes", [])
             for p in g.get("keyframe_list", [])}
    for when in {start, start+duration, *times}:
        if not _shade_visible(img, _pose(seg, when), True):
            raise ValueError("上下黑透被隐藏、裁掉或未呈现从中间向边缘渐暗的效果")


def verify_opening(info, draft, record, *, staging=None):
    """按实际图层、文件、关键帧找共同可见区间，供两轮预览抽查。"""
    layers = record.get("layers", {}) if isinstance(record, dict) else {}
    dual = "line2" in layers
    required = {"scrim", "line1", "en"} | ({"plate", "line2"} if dual else set())
    if set(layers) != required or len(set(layers.values())) != len(required):
        raise ValueError("缺少当前版片头图层记录。保留原稿，核对标题、手写英文和黑透")
    idx = material_index(info)
    clips = {s["id"]: (t, s) for t in info["tracks"] for s in t["segments"] if s.get("id") in layers.values()}
    shapes, segments, shades = {}, {}, {}
    start, end = 0, info["duration"]/1e6
    for role, sid in layers.items():
        track, seg = clips.get(sid, ({}, {}))
        if (not seg or not track.get("visible", True) or track.get("hidden") or int(track.get("attribute", 0)) & 2
                or not seg.get("visible", True) or seg.get("hidden") or seg.get("material_id") not in idx):
            raise ValueError(f"片头 {role} 图层被隐藏、删除或替换，请核对手调后的最新稿")
        segments[role] = seg
        flip = seg.get("clip", {}).get("flip") or {}
        if any(flip.get(k) for k in ("horizontal", "vertical", "x", "y")):
            raise ValueError(f"片头 {role} 图层被镜像翻转")
        kind, mat = idx[seg["material_id"]]
        span = seg["target_timerange"]
        at, duration = span.get("start", 0)/1e6, span["duration"]/1e6
        start, end = max(start, at), min(end, at+duration)
        if role in ("scrim", "plate"):
            if kind != "videos" or track["type"] != "video":
                raise ValueError("片头缺少实际黑透图层")
            path = Path(real_path(mat["path"], draft))
            if staging is not None:
                path = staging / path.relative_to(draft)
            shades[role] = _scrim(path)
            if role == "scrim":
                _full_scrim(seg, at, duration, info["duration"]/1e6, shades[role])
        else:
            if kind != "texts" or track["type"] != "text":
                raise ValueError("缺少可编辑的片头文字")
            shapes[role] = _text(mat, role, draft)
    zh = [shapes[key][0] for key in ("line1", "line2") if key in shapes]
    require_chinese("".join(zh))
    def visible(when):
        rows = {}
        for role, seg in segments.items():
            pose = _pose(seg, when)
            if role in shades:
                if not _shade_visible(shades[role], pose, role == "scrim"):
                    return False
                continue
            x, y, sx, sy, alpha, angle = pose
            _, width, height = shapes[role]
            c, s = math.cos(angle), abs(math.sin(angle))
            if not (.35 < alpha <= 1 and .025 < y < .38 and min(sx, sy)*height >= 28
                    and abs(angle) <= math.pi/4 and (c*width*sx+s*height*sy)/2 < min(x, 1-x)*WIDTH
                    and (s*width*sx+c*height*sy)/2 < y*HEIGHT):
                return False
            rows[role] = x*WIDTH, y*HEIGHT, sx*width, sy*height
        order = [rows[k] for k in ("line1", "line2", "en") if k in rows]
        for i, ((x, y, w, h), (cx, cy, cw, ch)) in enumerate(zip(order, order[1:])):
            # 双行宋体按字号留出阅读空间，手写字可偏侧或轻叠笔画。
            gap = .38 if dual and i == 0 else .2
            if cy <= y or (cy-y < gap*(h+ch) and abs(cx-x) < .25*(w+cw)):
                return False
        return True

    first = best = None
    for frame in range(math.ceil(start*FPS), math.ceil(end*FPS)):
        if visible(frame/FPS):
            first = frame if first is None else first
            if best is None or frame-first > best[1]-best[0]:
                best = first, frame
        else:
            first = None
    if not best or best[1]-best[0]+1 < FPS/3 or best[0] > 3.5*FPS:
        raise ValueError("片头文字和黑透缺少共同可读时段，请核对透明度、方向、字号、行距、英文位置及退场时间")
    sample = ((best[0]+best[1])//2)/FPS
    en, width, height = shapes["en"]
    def hand_box(when):
        x, y, sx, sy, _, _ = _pose(segments["en"], when)
        return [round(x*WIDTH), round(y*HEIGHT), round(width*sx), round(height*sy)]
    positions = [hand_box(i/FPS) for i in range(best[0],best[1]+1)]
    return dict(zh=zh, en=en, at=best[0]/FPS, to=best[1]/FPS, sample=sample,
                en_box=hand_box(sample), en_positions=positions, layers=layers)
