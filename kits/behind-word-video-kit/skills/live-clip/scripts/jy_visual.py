#!/usr/bin/env python3
"""Add one of the native layered visual packages to a new Jianying draft."""

import argparse
import copy
import hashlib
import json
import math
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
import kit_python  # noqa: F401, E402 -- pick the kit environment before third-party imports

from PIL import Image, ImageDraw

from jy_pack import FONT_CN, FONT_EN, YELLOW, Pack, nid, us
from jy_visual_title import opening_lines, verify_opening
from jy_visual_media import (
    FPS, HEIGHT, PIP_RECT, WIDTH, call, ease, encode_frames, frame_count, pip_circle, render_proxy, word_overlay,
)
from jy_visual_cards import arrow_frame, photographic_card, proof_mark, proof_paper, route_points, waveform_panels

from jy import DRAFT_ROOTS, decrypt_text, encrypt_text, material_index
from jy_cut import is_encrypted, register, write_draft
import jy_bilingual
import jy_motion

RESOURCE_DIR = Path("Resources/koubo_visual")
FILE_ID = re.compile(r"^[a-zA-Z0-9_-]+$")
GOLD = (244, 198, 112, 255)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_draft(path):
    return json.loads(decrypt_text(path.read_text(encoding="utf-8")))


def snapshot(source):
    relatives = ["draft_info.json", "draft_meta_info.json", "timeline_layout.json", "Timelines/project.json"]
    files = [source / rel for rel in relatives]
    files += sorted(source.glob("Timelines/*/draft_info.json"))
    files += sorted(source.glob("subdraft/*/draft_content.json"))
    return {str(p.relative_to(source)): sha(p) for p in files if p.is_file()}


def main_info(source):
    root_file = source / "draft_info.json"
    if not root_file.is_file() or not (source / "draft_meta_info.json").is_file():
        raise ValueError("source 需要本机可编辑的新版剪映草稿目录")
    root_info = read_draft(root_file)
    project = source / "Timelines/project.json"
    if not project.is_file():
        return root_file, root_info
    layout = json.loads(project.read_text(encoding="utf-8"))
    timelines = layout.get("timelines", [])
    if len(timelines) != 1:
        raise ValueError("本操作只包装单条独立草稿；请先从多时间线草稿导出单条草稿")
    tid = timelines[0]["id"]
    if root_info["id"] != tid or layout.get("main_timeline_id", tid) != tid:
        raise ValueError("根草稿与主时间线身份不同，无法安全判定最新版本")
    timeline = source / "Timelines" / tid / "draft_info.json"
    if not timeline.is_file():
        raise ValueError("草稿主时间线文件缺失")
    timeline_info = read_draft(timeline)
    if timeline_info["id"] != tid:
        raise ValueError("草稿主时间线内容与工程索引不一致")
    if timeline_info != root_info:
        raise ValueError("草稿根文件与主时间线内容不同。请在剪映里保存并关闭，确认同一版本后再包装")
    return root_file, root_info


def spec_path(value, base):
    return (base / Path(value).expanduser()).resolve()


def exact_directory(value, purpose):
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError(f"{purpose} 要写绝对目录")
    return path.resolve()


def sample_points(points):
    """Retain only one keyframe per display frame."""
    return [(at / FPS, values) for at, values in sorted({frame_count(t): v for t, v in points}.items())]


def named_track(writer, kind, name):
    track = writer.track(kind, 2 if kind == "video" else None)
    track.update(name=name, is_default_name=False)
    return track


class VisualDraft(Pack):
    def __init__(self, spec, spec_dir, source, original, assets, work):
        self.spec, self.dir, self.src, self.assets = spec, spec_dir, source, assets
        self.work = work
        self.d = copy.deepcopy(original)
        self.M = self.d["materials"]
        self.lookup = material_index(self.d)
        self.main = next((t for t in self.d["tracks"] if t["type"] == "video" and t.get("flag", 0) == 0), None)
        if not self.main or not self.main["segments"]:
            raise ValueError("没有可对齐的剪映主视频轨")
        self.subs = []
        for track in self.d["tracks"]:
            if track["type"] != "text":
                continue
            valid = [s for s in track["segments"] if self.lookup[s["material_id"]][1].get("type") == "subtitle"]
            if valid:
                self.subs.append({**track, "segments": valid})
        self.ref = json.loads((Path(__file__).parent.parent / "presets/keyword_style.json").read_text())
        self.REF_CN, self.REF_EN = self.ref["materials"]["texts"][:2]
        self.TPL_TSEG = (self.subs[0]["segments"][0] if self.subs else self.ref["tracks"][0]["segments"][0])
        self.TPL_VSEG = self.main["segments"][0]
        self.TOTAL = self.d["duration"] / 1_000_000
        width, height = (self.d["canvas_config"].get(k, 0) for k in ("width", "height"))
        if not width or not height or abs(width / height - 9 / 16) > 0.012:
            raise ValueError("两档剪映包装需要已确认的 9:16 工程；请先核对画幅")
        self.additions = []
        self.P_SFX = []
        self.detail = []
        self.alpha_media = []
        self.reference = None
        if spec.get("reference_video"):
            self.reference = spec_path(spec["reference_video"], spec_dir)
            info = json.loads(call(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams",
                                    "-of", "json", str(self.reference)], capture=True))["streams"][0]
            if abs(float(info["duration"]) - self.TOTAL) > 1.01 / FPS or abs(info["width"] / info["height"] - 9 / 16) > 0.012:
                raise ValueError("reference_video 需要同版、同片长和 9:16 画幅的无字幕主画面")

    def tr(self, kind, name):
        track = named_track(self, kind, name)
        self.additions.append(track)
        return track

    def exact_time(self, value):
        t = self.T(value)
        if not math.isfinite(t):
            raise ValueError("时间必须是有限值")
        return frame_count(t) / FPS

    def interval(self, row):
        a, b = self.exact_time(row["at"]), self.exact_time(row["to"])
        if not (0 <= a < b <= self.TOTAL + 0.01) or frame_count(b - a) < 4:
            raise ValueError(f"包装区间无效：{a:.2f}–{b:.2f}s（片长 {self.TOTAL:.2f}s）")
        return a, b

    def proxy(self, name, a, b):
        path = self.work / f"{name}-proxy.mp4"
        print(f"准备 {name} 的画面 {a:.2f}–{b:.2f}s", flush=True)
        if self.reference:
            call(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{a:.8f}", "-i", str(self.reference), "-an",
                  "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}:flags=lanczos,setsar=1", "-frames:v", str(frame_count(b - a)),
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", str(path)])
        else:
            render_proxy(path, self.src, self.main, self.lookup, a, b)
        return path

    def new_video(self, path, a, b, name, *, alpha=False, fade=0):
        amount = us(b) - us(a)
        material = {"id": nid(), "type": "video", "duration": amount, "path": str(path), "has_audio": False,
                    "width": WIDTH, "height": HEIGHT, "material_name": name, "crop": {}, "stable": {"time_range": {}},
                    "matting": {"path": ""}, "video_algorithm": {"path": ""}, "source": 0}
        self.add_mat("videos", material)
        segment = copy.deepcopy(self.TPL_VSEG)
        refs = [self.clone_mat(r) for r in segment.get("extra_material_refs", [])
                if self.lookup[r][0] in ("speeds", "placeholder_infos", "canvases", "sound_channel_mappings", "vocal_separations")]
        for ref in refs:
            kind, item = self.lookup[ref]
            if kind == "speeds":
                item.update(speed=1, curve_speed=None)
            elif kind == "canvases":
                item.update(type="none", color="", blur=0)
        segment.update(id=nid(), material_id=material["id"], extra_material_refs=refs, volume=0.0, last_nonzero_volume=0.0,
                       source_timerange={"start": 0, "duration": amount}, target_timerange={"start": us(a), "duration": amount},
                       clip={"scale": {"x": 1, "y": 1}, "transform": {"x": 0, "y": 0}, "flip": {}}, speed=1.0,
                       render_timerange={}, visible=True, hdr_settings={"mode": 1}, common_keyframes=[], keyframe_refs=[])
        if fade:
            segment["common_keyframes"] = [self.kf("KFTypeAlpha", self.fade(b - a, min(fade, (b - a) / 3), min(fade, (b - a) / 3)))]
        self.tr("video", name)["segments"].append(segment)
        if alpha:
            self.alpha_media.append(path)

    def image_layer(self, path, a, b, name, opacity=(), movement=()):
        layer = self.photo(self.tr("video", name), str(path), a, b, alpha=sample_points(opacity) if opacity else None)
        self.apply_motion(layer, movement)
        return layer

    def apply_motion(self, segment, movement, *, x=.5, y=.5, scale=1):
        if not movement:
            return
        values = {"KFTypePositionX": [], "KFTypePositionY": [], "KFTypeScaleX": []}
        for at, dx, dy, zoom in movement:
            values["KFTypePositionX"].append((at, (x * 2 - 1) * zoom + dx * 2 / WIDTH))
            values["KFTypePositionY"].append((at, (1 - y * 2) * zoom - dy * 2 / HEIGHT))
            values["KFTypeScaleX"].append((at, scale * zoom))
        segment["common_keyframes"] = [group for group in segment["common_keyframes"]
                                       if group.get("property_type") not in values]
        for kind, points in values.items():
            segment["common_keyframes"].append(self.kf(kind, sample_points(points)))
        first = {kind: points[0][1] for kind, points in values.items()}
        segment["clip"]["transform"].update(x=first["KFTypePositionX"], y=first["KFTypePositionY"])
        segment["clip"]["scale"].update(x=first["KFTypeScaleX"], y=first["KFTypeScaleX"])

    def visual_box(self, item, *, width, height):
        x, y = float(item.get("x", 0.5)), float(item.get("y", 0.23))
        width, height = int(item.get("width", width)), int(item.get("height", height))
        cx, cy = round(x * WIDTH), round(y * HEIGHT)
        if not (150 <= width <= 920 and 52 <= height <= 480 and
                38 < cx - width / 2 < cx + width / 2 < WIDTH - 38 and
                90 < cy - height / 2 < cy + height / 2 < HEIGHT * .415):
            raise ValueError("前景素材需落在顶部安全区，检查 x/y/width/height")
        return cx, cy, width, height

    def foreground(self, items):
        for i, item in enumerate(items, 1):
            a, b = self.interval(item)
            dur = b - a
            if dur < .6:
                raise ValueError("前景画面太短，至少留 0.6 秒供观看")
            kind = item["kind"]
            base = self.assets / f"visual-{i:02d}"
            fade = self.fade(dur, min(.22, dur/3), min(.18, dur/4))
            movement = [(0, 0, 28, 1.026), (min(.38, dur/2), 0, 0, 1),
                        (max(.42, dur - .18), 0, -4, 1), (dur, 0, -11, 1)]
            if kind == "photo":
                x, y, w, h = self.visual_box(item, width=460, height=244)
                photo = base.with_suffix(".png")
                photographic_card(photo, spec_path(item["image"], self.dir), x, y, w, h,
                                  tilt=float(item.get("tilt", 0)), mark=item.get("mark", False))
                self.image_layer(photo, a, b, f"前景照片 · {item.get('name', i)}", fade, movement)
            elif kind == "waveform":
                x, y, w, h = self.visual_box(item, width=760, height=88)
                audio = spec_path(item["audio"], self.dir)
                audio_at = float(item.get("audio_at", a))
                mode = base.with_suffix(".png")
                cursor = self.assets / f"{base.name}-head.png"
                distance = waveform_panels(mode, cursor, audio, audio_at, audio_at + dur, x, y, w, band=h)
                self.image_layer(mode, a, b, "原声音波形", fade)
                self.image_layer(cursor, a, b, "声音与画面同步指针", fade, [(0, 0, 0, 1), (dur, distance, 0, 1)])
            elif kind == "proof":
                x, y, w, h = self.visual_box(item, width=650, height=180)
                match = self.exact_time(item["correct_at"])
                if not a + .22 < match < b - .22:
                    raise ValueError("校字需要至少各留 0.22 秒给修改前、后")
                bad, corrected = item["before"], item["after"]
                if not bad or not corrected or max(len(bad), len(corrected)) > 10:
                    raise ValueError("校字示例一行最多 10 个字")
                paper = base.with_suffix(".png")
                mark = self.assets / f"{base.name}-mark.png"
                proof_paper(paper, x, y, w, h)
                proof_mark(mark, x, y, w)
                self.image_layer(paper, a, b, "校字纸面", fade)
                # 按原生剪映字形的实测宽高预留右侧校对勾。先出纸，字和勾先于纸面收走。
                size = min(1.24, (w - 148) / (64 * max(len(bad), len(corrected))), (h - 48) / 93)
                if size < .68:
                    raise ValueError("校字卡留白不足，缩短例句或增大纸面")
                first, last = a + 2/FPS, b - 2/FPS
                proof = self.tr("text", "校字文字 · 示例")
                self.text_layer(bad, first, match, x / WIDTH, y / HEIGHT, "校字前 · 示例",
                                size=size, color=(.27, .20, .17), plain=True, track=proof,
                                opacity=self.fade(match-first, min(.13, (match-first)/2), 0))
                self.text_layer(corrected, match, last, x / WIDTH, y / HEIGHT, "校字后 · 示例",
                                size=size, color=(.17, .14, .10), plain=True, track=proof,
                                opacity=self.fade(last-match, 0, min(.14, (last-match)/2)))
                self.image_layer(mark, match, last, "校字标记", self.fade(last-match, min(.12,(last-match)/3), min(.14,(last-match)/3)))
                self.sfx(match, "click.wav", .083)
            else:
                raise ValueError(f"不支持的前景方式：{kind}")
            if item.get("sfx"):
                self.sfx(a, item["sfx"], .11)
            self.detail.append({"role": "foreground", "kind": kind, "at": a, "to": b})

    def text_layer(self, label, a, b, x, y, name, *, en=False, size=0.9, color=(1, 0.9, 0.7), opacity=(), movement=(),
                   plain=False, track=None, gradient=False):
        text = self.text(track if track is not None else self.tr("text", name), a, b,
                         [(label, self.grad() if gradient else self.solid(list(color)), 15, FONT_EN if en else FONT_CN)],
                         x=x * 2 - 1, y=1 - y * 2, scale=size, tpl=self.REF_EN if en else self.REF_CN,
                         anim=0, push=0, fade_out=0)
        if plain:
            material = self.lookup[text["material_id"]][1]
            material.update(has_shadow=False, shadow_alpha=0.0, shadow_distance=0.0, border_width=0.0)
            content = json.loads(material["content"])
            for style in content["styles"]:
                style.pop("shadows", None)
                style.pop("strokes", None)
            material["content"] = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
        if opacity:
            text["common_keyframes"].append(self.kf("KFTypeGlobalAlpha", sample_points(opacity)))
        self.apply_motion(text, movement, x=x, y=y, scale=size)
        return text

    def soften_shadow(self, segment):
        material = self.lookup[segment["material_id"]][1]
        material.update(shadow_alpha=.21, shadow_distance=1.45, border_width=0.0)
        content = json.loads(material["content"])
        for style in content["styles"]:
            for shadow in style.get("shadows", []):
                shadow.update(alpha=.21, distance=1.45)
        material["content"] = json.dumps(content, ensure_ascii=False, separators=(",", ":"))

    def behind(self, entries):
        if not entries:
            raise ValueError("简单口播包装需要至少一组 keywords")
        ranges = sorted((self.interval(entry), i, entry) for i, entry in enumerate(entries, 1))
        last = -1.0
        for (a, b), i, entry in ranges:
            if a < last or not str(entry.get("zh", "")).strip():
                raise ValueError("关键词区间不可重叠，且每组须有实际文字")
            last = b
            count = frame_count(b - a)
            key = f"word-{i:02d}"
            path = self.assets / f"{key}.mov"
            meta = word_overlay(self.proxy(key, a, b), path, self.work, count, entry["zh"], entry.get("en", ""), entry)
            self.new_video(path, a, b, f"关键词 · {entry['zh']}", alpha=True)
            if entry.get("sfx", True):
                self.sfx(a, "boom.wav", 0.17)
            self.detail.append({"role": "behind-word", "at": a, "to": b, "word": entry["zh"], "en": entry.get("en", ""), **meta})

    def graph_nodes(self, scene, a, b):
        raw = scene.get("nodes", [])
        if not 2 <= len(raw) <= 6:
            raise ValueError("每幅图解需要 2 到 6 个实际节点")
        nodes = {}
        rows = math.ceil(len(raw) / 2)
        for i, node in enumerate(raw):
            key, label = node["id"], node["label"].strip()
            if not FILE_ID.fullmatch(key) or key in nodes or not label:
                raise ValueError("关系图节点要有互不重复的字母数字编号和实际名称")
            x = float(node.get("x", 0.5 if i == len(raw)-1 and i % 2 == 0 else (0.27 if i % 2 == 0 else 0.73)))
            y = float(node.get("y", 0.52 + (i // 2 - (rows - 1) / 2) * (.12 if rows > 2 else .17)))
            if not (0.15 <= x <= 0.85 and 0.31 <= y <= 0.72):
                raise ValueError(f"节点 {label} 在圆窗、字幕或画布边缘，调整 x/y")
            width = int(node.get("width", 270 if node.get("image") else 120))
            height = int(node.get("height", (126 if rows > 2 else 176) if node.get("image") else 48))
            if not (105 <= width <= 350 and 42 <= height <= 270 and
                    48 < x*WIDTH - width/2 < x*WIDTH + width/2 < WIDTH - 48 and
                    566 < y*HEIGHT - height/2 < y*HEIGHT + height/2 + 94 < 1418):
                raise ValueError(f"节点 {label} 的图与名字超出关系图安全区")
            when = self.exact_time(node.get("at", a + i * 0.27))
            if not a <= when < b - 0.12:
                raise ValueError(f"节点 {label} 出现时间超出所属场景")
            if any(abs((x - old["x"]) * WIDTH) < (old["width"] + width) / 2 + 48 and
                   abs((y - old["y"]) * HEIGHT) < (old["height"] + height) / 2 + 98 for old in nodes.values()):
                raise ValueError(f"节点 {label} 压住别的节点，请分别安排位置")
            nodes[key] = {**node, "number": i+1, "at": when, "x": x, "y": y, "label": label,
                          "width": width, "height": height}
        return nodes

    def graph_focus(self, scene, a, b, nodes):
        keys = []
        for cue in scene.get("focus", []):
            key, t = cue["id"], self.exact_time(cue["at"])
            if not a <= t < b - 0.10 or (key != "all" and (key not in nodes or t < nodes[key]["at"])):
                raise ValueError("对焦要等节点出现，或用 all 回到全图")
            keys.append((t, key))
        first = min(b - 0.14, a + 0.72)
        if not keys:
            keys = [(first, next(iter(nodes))), (max(first + .1, b - .79), "all")]
        return sorted(keys)

    @staticmethod
    def graph_motion(focus, nodes, origin, end):
        # Use the same absolute motion before trimming it to each label, node or connection.
        poses = [(0.0, (0, 0, 1.0))]

        def at_time(at):
            for (t0, p0), (t1, p1) in zip(poses, poses[1:]):
                if t0 <= at < t1:
                    fraction = (at - t0) / (t1 - t0)
                    return tuple(a + (b - a) * fraction for a, b in zip(p0, p1))
            return poses[-1][1]

        for at, key in focus:
            if key == "all":
                target = (0, 0, 1.0)
            else:
                node = nodes[key]
                target = (max(-33, min(33, (.50 - node["x"]) * 126)),
                          max(-27, min(27, (.54 - node["y"]) * 145)), 1.048)
            start = at_time(at)
            poses = [(t, pose) for t, pose in poses if t < at]
            poses.append((at, start))
            for step in range(1, 5):
                blend = ease(step / 4)
                pose = tuple(a + (b - a) * blend for a, b in zip(start, target))
                poses.append((at + step * 4 / FPS, pose))
        points = [origin, *(t for t, _ in poses if origin < t < end), end]
        return [(t - origin, *at_time(t)) for t in points]

    @staticmethod
    def label_position(edge, tail, tip, dx, dy, occupied, curves):
        half = min(115, 26 * len(edge["label"])) + 7
        height = 43
        def fits(x,y):
            return (half+42 < x < WIDTH-half-42 and 0.265*HEIGHT < y < .743*HEIGHT
                    and all(abs(x-a) > half+w+12 or abs(y-b) > height+h+14
                            for a,b,w,h in occupied)
                    and all(abs(x-a) > half+8 or abs(y-b) > height+8 for a,b in curves))
        if "label_x" in edge or "label_y" in edge:
            if "label_x" not in edge or "label_y" not in edge:
                raise ValueError("手动定位关系词时请同时填写 label_x 和 label_y")
            x, y = float(edge["label_x"])*WIDTH, float(edge["label_y"])*HEIGHT
            if not fits(x, y):
                raise ValueError(f"关系词「{edge['label']}」的手动位置会压住文字或超出安全区")
            occupied.append((x, y, half, height))
            return x/WIDTH, y/HEIGHT
        side = 1 if dx >= 0 else -1
        gap = max(69, abs(dy)*half + abs(dx)*height + 21)
        for extra in (0, 32, 64):
            for ratio in (.5, .64, .36, .78, .22):
                for direction in (side, -side):
                    x = tail[0]+(tip[0]-tail[0])*ratio - direction*dy*(gap+extra)
                    y = tail[1]+(tip[1]-tail[1])*ratio + direction*dx*(gap+extra)
                    if fits(x,y):
                        occupied.append((x,y,half,height))
                        return x/WIDTH, y/HEIGHT
        raise ValueError(f"关系词「{edge['label']}」放不下，请调整节点位置或拆图，不能压住其他文字")

    def edge_track(self, scene, nodes, focus, a, b, prefix):
        edges = scene.get("edges", [])
        if not edges:
            raise ValueError("关系图至少需要一条真实连线")
        cx, cy, cw, ch = PIP_RECT
        occupied = [(cx+cw/2, cy+ch/2, cw/2+10, ch/2+10)]
        curves = []
        for node in nodes.values():
            x, y = node["x"]*WIDTH, node["y"]*HEIGHT
            occupied.extend([(x, y, node["width"]/2+12, node["height"]/2+12),
                             (x, y+node["height"]/2+70, min(118,len(node["label"])*28), 38)])
        for i, edge in enumerate(edges, 1):
            one, other = edge["from"], edge["to"]
            if one not in nodes or other not in nodes or one == other:
                raise ValueError("连线必须引用两个不同的节点编号")
            p, q = nodes[one], nodes[other]
            when = self.exact_time(edge.get("at", max(p["at"], q["at"]) + 0.15))
            if not max(p["at"], q["at"]) <= when < b - 0.1:
                raise ValueError("连线须在两端出现后、场景收尾前展示")
            path = self.assets / f"{prefix}-edge-{i:02d}.png"
            x0, y0 = p["x"] * WIDTH, p["y"] * HEIGHT
            x1, y1 = q["x"] * WIDTH, q["y"] * HEIGHT
            span = math.hypot(x1 - x0, y1 - y0)
            dx, dy = (x1 - x0) / span, (y1 - y0) / span
            # Use the space between prints or go round the label of a vertically stacked print.
            inset_p = max(42, min(p["width"]/(2*max(abs(dx), .001)), p["height"]/(2*max(abs(dy), .001)))) + 19
            inset_q = max(42, min(q["width"]/(2*max(abs(dx), .001)), q["height"]/(2*max(abs(dy), .001)))) + 19
            bend = min(120, max(-120, float(edge.get("bend", 53 if i % 2 else -60))))
            tail, tip = (x0 + dx * inset_p, y0 + dy * inset_p), (x1 - dx * inset_q, y1 - dy * inset_q)
            alternatives = [(tail, tip, bend), (tail, tip, -bend)]
            if abs(dy) > abs(dx):
                for side in (1 if bend < 0 else -1, -1 if bend < 0 else 1):
                    start = (x0+side*(p["width"]/2+23), y0+dy*p["height"]*.20)
                    stop = (x1+side*(q["width"]/2+23), y1-dy*q["height"]*.20)
                    alternatives.append((start, stop, -side*math.copysign(max(38, abs(bend)), dy)))
            for tail, tip, arch in alternatives:
                points = route_points(tail, tip, arch)
                if all(48 < x < WIDTH-48 and 540 < y < 1430 and
                       all(abs(x-px)>hw+4 or abs(y-py)>hh+4 for px,py,hw,hh in occupied) for x,y in points):
                    break
            else:
                raise ValueError(f"连线「{p['label']} → {q['label']}」会压到图文，请留空或调整构图")
            curves.extend(points)
            arrow_frame(points, 1).save(path)
            name = f"连线 · {one} → {other}"
            n = min(17, frame_count(b - when)//2)
            if n >= 5:
                anim = path.with_suffix(".mov")
                encode_frames(anim, (arrow_frame(points, 1-(1-j/n)**2) for j in range(1,n+1)), (WIDTH,HEIGHT), alpha=True)
                still = when + n/FPS
                self.new_video(anim, when, still, name, alpha=True)
                self.apply_motion(self.additions[-1]["segments"][-1], self.graph_motion(focus, nodes, when, still))
                fixed = self.photo(self.additions[-1], str(path), still, b,
                                   alpha=sample_points(self.fade(b-still, 0, min(.19,(b-still)/3))))
                self.apply_motion(fixed, self.graph_motion(focus, nodes, still, b))
            else:
                self.image_layer(path, when, b, name, self.fade(b-when, (b-when)/3, (b-when)/3),
                                 self.graph_motion(focus, nodes, when, b))
            comeback = next((at for at, key in focus if key == "all" and at >= when + .25 and at < b - .29), None)
            if comeback is not None:
                when_glow = min(b - .25, comeback + (i - 1) * .16)
                highlight = self.assets / f"{prefix}-edge-{i:02d}-lit.png"
                arrow_frame(points, 1, bright=True).save(highlight)
                self.image_layer(highlight, when_glow, b, f"回看 · {one} → {other}", self.fade(b - when_glow, .22, .19),
                                 self.graph_motion(focus, nodes, when_glow, b))
            if edge.get("label"):
                label_at = when + min(0.33, (b-when)/4)
                lx, ly = self.label_position(edge, tail, tip, dx, dy, occupied, curves)
                self.text_layer(edge["label"], label_at, b, lx, ly,
                                f"关系 · {edge['label']}", size=min(.66, 2.65 / len(edge["label"])),
                                color=(.94,.88,.72), opacity=self.fade(b-label_at,min(.18,(b-label_at)/3),min(.17,(b-label_at)/3)),
                                movement=self.graph_motion(focus, nodes, label_at, b))

    def node_track(self, node, key, focus, end, prefix, nodes):
        x, y, at = node["x"], node["y"], node["at"]
        cx, cy = int(x * WIDTH), int(y * HEIGHT)
        path = self.assets / f"{prefix}-node-{key}.png"
        if node.get("image"):
            photographic_card(path, spec_path(node["image"], self.dir), cx, cy, node["width"], node["height"], border=10,
                              mark=node.get("mark", False))
        else:
            pic = Image.new("RGBA", (WIDTH, HEIGHT))
            draw = ImageDraw.Draw(pic)
            draw.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=GOLD)
            draw.line((cx-60, cy, cx-19, cy), fill=(228, 222, 192, 245), width=2)
            draw.line((cx+19, cy, cx+60, cy), fill=(228, 222, 192, 245), width=2)
            pic.save(path)
        last = 0.92
        opacity = [(0, 0), (0.26, last)]
        for t, active in focus:
            if t < at:
                continue
            next_alpha = 1.0 if active in (key, "all") else 0.46
            for offset, value in ((t - at, last), (min(end - at, t - at + 0.35), next_alpha)):
                if offset >= opacity[-1][0]:
                    opacity.append((offset, value))
            last = next_alpha
        # 转场前保持最后一次焦点，避免长镜头里文字提前缓慢淡掉。
        hold = max((end-at)*.6, end-at-.13)
        opacity = [pt for pt in opacity if pt[0] < hold]
        opacity.extend([(hold, last), (end-at, 0)])
        motion = self.graph_motion(focus, nodes, at, end)
        self.image_layer(path, at, end, f"节点图片 · {node['label']}", opacity, motion)
        label_y = y + (node["height"] / 2 + 69) / HEIGHT
        self.text_layer(node["label"], at, end, x, label_y, f"节点名字 · {node['label']}", size=min(.83, 3.8 / len(node["label"])),
                        color=(1, .992, .966), opacity=opacity, movement=motion)
        if node.get("en"):
            self.text_layer(node["en"].lower(), at, end, x, label_y + .033, f"节点英文 · {node['label']}", en=True,
                            size=min(.70, 9 / len(node["en"])), opacity=opacity, movement=motion)
        if node.get("sfx"):
            self.sfx(at, node["sfx"], .105)

    def motion_plan(self, scene):
        return jy_motion.plan(self, scene)

    def pip(self, scenes):
        if not scenes:
            raise ValueError("高级口播包装需要至少一个 scenes 场景")
        last = -1.0
        for (a, b), i, scene in sorted((self.interval(scene), i, scene) for i, scene in enumerate(scenes, 1)):
            if a < last or frame_count(b - a) < 24:
                raise ValueError("关系图场景不可重叠，至少 0.8 秒")
            last = b
            prefix = f"board-{i:02d}"
            # 图文先收干净，再恢复真人，避免连线短暂压脸。所有图层使用同一收尾点。
            graph_end = jy_motion.board_end(a, b)
            reveal = frame_count(b - graph_end) / FPS
            layers = self.motion_plan(scene) if scene.get("kind") == "motion" else None
            if not layers:
                if "layers" in scene:
                    raise ValueError("使用独立运动图层时请指定 kind 为 motion")
                nodes = self.graph_nodes(scene, a, graph_end)
                focus = self.graph_focus(scene, a, graph_end, nodes)
            face = scene.get("face")
            if face is not None and (len(face) != 3 or not all(0 < x < 1 for x in face)):
                raise ValueError("人工取景需要 [x, y, 人脸高度]，均为 0 到 1 之间的比例")
            path = self.proxy(prefix, a, b)
            dark = self.assets / f"{prefix}-background.mp4"
            call(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(path), "-vf",
                  "gblur=sigma=68:steps=3,eq=brightness=-0.41:saturation=0.47:contrast=0.66",
                  "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", str(dark)])
            self.new_video(dark, a, b, f"关系图 {i} · 同画面虚化底", fade=reveal)
            if layers:
                meta = {"kind": "motion", "relation": scene["relation"],
                        "layers": jy_motion.write_layers(self, layers, prefix)}
            else:
                linked = {key for edge in scene.get("edges", []) for key in (edge["from"],edge["to"])}
                if linked != set(nodes):
                    raise ValueError("每个节点都要有可解释的关系，请核对连线或拆成不同的场景")
                self.edge_track(scene, nodes, focus, a, graph_end, prefix)
                for key, node in nodes.items():
                    self.node_track(node, key, focus, graph_end, prefix, nodes)
                meta = {"nodes": len(nodes), "edges": len(scene["edges"])}
            circle, ring = self.assets / f"{prefix}-circle.mov", self.assets / f"{prefix}-ring.png"
            face_data = pip_circle(path, circle, ring, self.work, frame_count(b - a), face)
            self.new_video(circle, a, b, f"关系图 {i} · 真人跟脸圆窗", alpha=True, fade=face_data["transition"])
            ring_on, ring_off = a + face_data["transition"]*.63, b - face_data["transition"]*.63
            self.image_layer(ring, ring_on, ring_off, f"关系图 {i} · 圆窗金边", self.fade(ring_off - ring_on, 0.13, 0.14))
            self.sfx(a+.12, scene.get("sfx", "slide.wav"), .10)
            self.detail.append({"role": "pip-board", "at": a, "to": b, **meta, **face_data})

    def title(self, title):
        zh, en = opening_lines(title)
        shade = self.assets / "caption-scrims.png"
        canvas = Image.new("RGBA", (WIDTH, HEIGHT))
        draw = ImageDraw.Draw(canvas)
        editorial = len(zh) == 2
        for y in range(HEIGHT):
            alpha = max(0.43 * (1 - y / 390) ** 2 if y < 390 else 0,
                        0.67 * (1 - (HEIGHT - y - 1) / 540) ** 2 if y > HEIGHT - 540 else 0)
            draw.line(((0, y), (WIDTH - 1, y)), fill=(0, 0, 0, round(255 * alpha)))
        canvas.save(shade)
        layers = {"scrim": self.image_layer(shade, 0, self.TOTAL, "上下黑透")["id"]}
        start = self.exact_time(title.get("at", .16))
        end = self.exact_time(min(float(title.get("end", 3.3)), self.TOTAL))
        duration = end - start
        if start < 0 or duration < .75:
            raise ValueError("开头标题不能从负时间开始或短于 0.75 秒")
        if editorial:
            title_shade = self.assets / "opening-scrim.png"
            opening = Image.new("RGBA", (WIDTH, HEIGHT))
            draw_opening = ImageDraw.Draw(opening)
            for y in range(1030):
                opacity = round(207 * (1 - y / 1030) ** 1.75)
                draw_opening.line(((0, y), (WIDTH - 1, y)), fill=(26, 23, 18, opacity))
            opening.save(title_shade)
            layers["plate"] = self.image_layer(title_shade, start, end, "开头题字渐隐暗部",
                                               self.fade(duration, .18, .28))["id"]
        x, y = float(title.get("x", .5)), float(title.get("y", .20))
        if not (.15 <= x <= .85 and .095 <= y <= .27):
            raise ValueError("标重点的开头文字需在顶部安全区")
        spacing = float(title.get("spacing", .102)) if editorial else 0
        if editorial and not .035 <= spacing <= .125:
            raise ValueError("双行开头标题行距 spacing 应在 .035 和 .125 之间")
        en_x = float(title.get("en_x", x+.092 if editorial else x))
        en_y = float(title.get("en_y", y+spacing/2+(.070 if editorial else .057)))
        if not (.22 <= en_x <= .78 and en_y > y+spacing/2):
            raise ValueError("英文艺术字安排在中文下方，可调 en_x 和 en_y 避开主体")
        first_key = "line" if title.get("line") else "line1"
        rows = [(first_key, zh[0], y-spacing/2, 0)]
        if editorial:
            rows.append(("line2", zh[1], y+spacing/2, .13))
        rows.append(("en", en, en_y, .22 if editorial else .16))
        for key, label, row, delay in rows:
            english = key == "en"
            default = 1.86 if key == "line2" else (1.65 if editorial else 1.63)
            size = (min(float(title.get("en_size", .95)), 1.35, 17 / len(label)) if english else
                    min(float(title.get(f"{key}_size", title.get("size", default))), 3.3, 14.2 / len(label)))
            if not (.074 <= row <= .36 and .35 <= size):
                raise ValueError("检查开头题字的安全位置和字号")
            dur = end - start - delay
            motion = [(0, 0, 30, .976), (.44, 0, 0, 1), (dur, 0, -5, 1)]
            layer = self.text_layer(label, start + delay, end, en_x if english else x, row,
                                    f"开头标题 · {key}", en=english, size=size, gradient=key == "line2",
                                    color=YELLOW if english else (1, 1, 1),
                                    opacity=self.fade(dur, .24, .19), movement=motion)
            self.soften_shadow(layer)
            # 与富文本颜色保持一致，避免剪映再次编辑时恢复重点词预设的红色。
            self.lookup[layer["material_id"]][1]["text_color"] = "#FFEC8A" if english else "#FFFFFF"
            layers["line1" if key == "line" else key] = layer["id"]
        if title.get("sfx"):
            self.sfx(start, title["sfx"], .10)
        return {"layers": layers}

    def finish(self):
        self.additions.extend(self.P_SFX)
        base = self.d["tracks"]
        text_render = max((s.get("render_index", 14000) or 14000 for track in base if track["type"] == "text"
                           for s in track["segments"]), default=14000)
        video_render = max((max(s.get("track_render_index", 0) or 0, s.get("render_index", 0) or 0)
                            for track in base if track["type"] == "video" for s in track["segments"]), default=0)
        for track in self.additions:
            if track["type"] == "audio":
                track.update(name="包装音效", is_default_name=False)
            if track["type"] == "video":
                video_render += 1
            elif track["type"] == "text":
                text_render += 1
            for segment in track["segments"]:
                if track["type"] == "video":
                    segment["track_render_index"] = video_render
                    segment["render_index"] = video_render
                elif track["type"] == "text":
                    segment["render_index"] = text_render
        # Existing captions remain above the new picture layers even on Jianying's native subtitle lane.
        picture = [track for track in self.additions if track["type"] == "video"]
        other = [track for track in self.additions if track["type"] != "video"]
        at = next((i for i, track in enumerate(base) if track["type"] == "text"), len(base))
        self.d["tracks"] = base[:at] + picture + base[at:] + other


def asset_references(draft, original, directory, output):
    internal = []
    for kind, materials in draft["materials"].items():
        prior = original["materials"].get(kind, [])
        if not isinstance(materials, list):
            continue
        for material in materials[len(prior):]:
            raw = material.get("path") if isinstance(material, dict) else None
            if not raw:
                continue
            p = Path(raw)
            if p.parent != directory and kind != "audios":
                continue
            if not p.is_file():
                raise ValueError(f"包装素材缺失：{p.name}")
            name = RESOURCE_DIR / p.name
            if p.parent != directory:
                shutil.copy2(p, directory / p.name)
            # 剪映桌面版有时把自建目录中的占位符当成普通文件名，必须指向最终草稿路径。
            material["path"] = str(output / name)
            if str(directory) in str(material.get("material_name","")):
                material["material_name"] = p.name
            internal.append(str(name))
    return sorted(set(internal))


def check_original(before, after):
    old_ids = {track["id"] for track in before["tracks"]}
    if [track for track in after["tracks"] if track["id"] in old_ids] != before["tracks"]:
        raise ValueError("原草稿轨道或关键帧发生变化，放弃写入")
    for kind, items in before["materials"].items():
        now = after["materials"][kind]
        if (now[:len(items)] if isinstance(items, list) else now) != items:
            raise ValueError(f"原草稿素材发生变化：{kind}")
    for key in before.keys() - {"id", "materials", "tracks"}:
        if before[key] != after[key]:
            raise ValueError(f"原草稿设置发生变化：{key}")


def verify_visual_assets(directory, alpha_paths):
    for path in sorted(directory.iterdir()):
        if path.suffix == ".png":
            with Image.open(path) as image:
                width, height = image.size
        elif path.suffix in (".mov", ".mp4"):
            stream = json.loads(call(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                      "stream=width,height,pix_fmt", "-of", "json", str(path)], capture=True))["streams"][0]
            width, height = stream["width"], stream["height"]
            if path in alpha_paths and not stream["pix_fmt"].startswith("yuva"):
                raise ValueError(f"{path.name} 没有透明通道")
        else:
            continue
        if (width, height) != (WIDTH, HEIGHT):
            raise ValueError(f"{path.name} 的分辨率为 {width}×{height}，应为 {WIDTH}×{HEIGHT}")


def build(spec, base, *, dry_run=False, should_register=False):
    source, output = exact_directory(spec["source"], "source"), exact_directory(spec["output"], "output")
    if source == output or source in output.parents or output.exists() or not output.parent.is_dir():
        raise ValueError("输出需要是不存在的新草稿目录，且不能在原草稿内部")
    if should_register and output.parent not in (p.resolve() for p in DRAFT_ROOTS):
        raise ValueError("仅剪映/CapCut 草稿根目录支持 `--register`")
    style = spec["style"]
    if style not in ("behind-word", "pip-board"):
        raise ValueError("style 只能写 behind-word 或 pip-board")
    source_hashes = snapshot(source)
    source_file, original = main_info(source)
    with tempfile.TemporaryDirectory(prefix=".koubo-visual-", dir=output.parent) as temp:
        staging = Path(temp)
        assets, work = staging / "assets", staging / "work"
        assets.mkdir()
        work.mkdir()
        writer = VisualDraft(spec, base, source, original, assets, work)
        translations = jy_bilingual.add(writer)
        jy_bilingual.verify(dict(writer.d, tracks=writer.d["tracks"] + writer.additions), translations, spec["bilingual"])
        # 先核对题字和实际图层，再计算抠像、圆窗等耗时素材。最后仍将题字排在图形之上。
        offset = len(writer.additions)
        opening = writer.title(spec.get("title"))
        verify_opening(dict(writer.d, tracks=writer.d["tracks"] + writer.additions), source, opening)
        title_tracks = writer.additions[offset:]
        del writer.additions[offset:]
        if dry_run:
            entries = spec.get("keywords" if style == "behind-word" else "scenes", [])
            if not entries:
                raise ValueError("没有包装分镜")
            for scene in spec.get("scenes", []):
                if scene.get("kind") == "motion":
                    writer.motion_plan(scene)
            print(json.dumps({"checked": "intervals-bilingual-opening", "bilingual_count": translations["count"], "style": style, "intervals": [writer.interval(x) for x in entries]},
                             ensure_ascii=False))
            return None
        if style == "behind-word":
            writer.behind(spec.get("keywords", []))
        else:
            writer.pip(spec.get("scenes", []))
        writer.foreground(spec.get("visuals", []))
        writer.additions.extend(title_tracks)
        # 英文最上层，和中文一起压在包装底图之上。
        writer.additions.sort(key=lambda t: t["id"] in translations["en_track_ids"])
        writer.finish()
        verify_visual_assets(assets, writer.alpha_media)
        relative_assets = asset_references(writer.d, original, assets, output)
        check_original(original, writer.d)
        if snapshot(source) != source_hashes:
            raise ValueError("原草稿在包装时有新的保存，停止写入，请从最新版重做")
        draft_staging = staging / "drafts"
        draft_staging.mkdir()
        dst, draft_id, meta = write_draft(source, writer.d, output.name, source_file.read_text(), root=draft_staging)
        destination_assets = dst / RESOURCE_DIR
        if destination_assets.exists():
            raise ValueError("源草稿已有同名包装素材目录，请从确认过的未包装版本新建")
        destination_assets.parent.mkdir(exist_ok=True)
        assets.rename(destination_assets)
        meta.update(draft_fold_path=str(output), draft_root_path=str(output.parent), draft_json_file=str(output / "draft_info.json"))
        meta_file = dst / "draft_meta_info.json"
        raw = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
        meta_file.write_text(encrypt_text(raw) if is_encrypted(meta_file) else raw, encoding="utf-8")
        saved = read_draft(dst / "draft_info.json")
        check_original(original, saved)
        jy_bilingual.verify(saved, translations, spec["bilingual"])
        jy_motion.verify(saved, writer)
        opening = verify_opening(saved, output, opening, staging=dst)
        report = {"schema": 1, "style": style, "source": str(source), "output": str(output), "source_info": str(source_file),
                  "source_sha256": source_hashes[str(source_file.relative_to(source))], "source_files": source_hashes,
                  "draft_sha256": sha(dst / "draft_info.json"), "original_tracks": len(original["tracks"]),
                  "new_tracks": [{"name": t["name"], "type": t["type"], "segments": len(t["segments"])} for t in writer.additions],
                  "assets": relative_assets, "asset_size": {"width": WIDTH, "height": HEIGHT},
                  "visuals": writer.detail, "opening": opening, "bilingual": translations, "gui_verified": False}
        (dst / ".koubo-visual.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if output.exists() or snapshot(source) != source_hashes:
            raise ValueError("输出路径已占用，或原草稿在包装时发生修改")
        dst.rename(output)
    if should_register:
        register(output.parent, [(source.name, output, draft_id, meta)])
    print(f"已新建 {output}\n保留 {len(original['tracks'])} 条原轨道，增加 {len(writer.additions)} 条包装轨。仅完成技术生成。正式制作通过 jy-pack 写入，并在剪映预览、两轮审片后走 jy-review。")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="检查输入草稿、双语字幕、片头与分镜区间")
    parser.add_argument("--register", action="store_true", help="仅在真实草稿根目录登记已生成的副本")
    args = parser.parse_args()
    try:
        build(json.loads(args.spec.read_text(encoding="utf-8")), args.spec.resolve().parent,
              dry_run=args.dry_run, should_register=args.register)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as error:
        parser.exit(1, f"剪映包装未完成：{error}\n")


if __name__ == "__main__":
    main()
