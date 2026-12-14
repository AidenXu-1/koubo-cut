"""包装审片。逐镜核对台词、画面增加的信息、案例依据和当前版回看记录。"""
from pathlib import Path
import math
import re

import gate
import opening_style


def references(style, refs):
    """Use the selected style's actual scene files, not case numbers alone."""
    seen, choices = set(), set()
    if not isinstance(refs, list):
        raise ValueError("references 要逐项列出两个同风格案例和具体借鉴")
    for ref in refs:
        if not isinstance(ref, dict) or not all(isinstance(ref.get(key), str) for key in ("case","file","take")):
            raise ValueError("只列案例名属于技术试做。保留旧稿，另在方案中写 references 的 case、file、line、take 和本片 beats，再走 jy-pack")
        case = ref["case"]
        scene = next((p for p in gate.case_sources(style, case) if p.name == ref["file"]), None)
        line = ref.get("line")
        if not scene or type(line) is not int or line < 1:
            raise ValueError("案例须指向所选风格案例中真实的分镜文件与行号")
        rows = scene.read_text(encoding="utf-8").splitlines()
        if line > len(rows) or not rows[line-1].strip():
            raise ValueError(f"所选分镜行不存在或为空 {case}/{scene.name} L{line}")
        take = gate.norm(ref["take"])
        if not take or gate.PLACEHOLDER.search(ref["take"]):
            raise ValueError("写明从此镜头借鉴的排版、运镜或声画节奏")
        seen.add(case)
        choices.add(take)
    if min(len(seen), len(choices)) < 2:
        raise ValueError("选两个同风格案例，分别说明如何落实到这条片。见 skills/live-clip/references/visual-review.md")


def design(spec, subtitles, duration):
    """Reject a generic diagram or headline-only layout on the normal production path."""
    style = spec.get("style")
    if style not in gate.STYLES:
        raise ValueError("请核对选定的剪映包装风格")
    references(style, spec.get("references", []))
    beats = spec.get("beats", [])
    if not isinstance(beats, list) or not beats:
        raise ValueError("精剪缺本条分镜。按已校对的粗剪时间写 beats")
    gains = set()
    for b in beats:
        if not isinstance(b, dict) or not all(isinstance(b.get(k), str) for k in ("spoken","visual","adds")):
            raise ValueError("分镜请写原话 spoken、实际画面 visual 和新增信息 adds")
        try:
            a, z = float(b["at"]), float(b["to"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("分镜 at 和 to 请用粗剪的起止秒数") from None
        if not 0 <= a < z <= duration + 1/30 or a >= duration:
            raise ValueError("分镜时间须使用确认后的粗剪时间")
        quote, visual, gain = (gate.norm(b[k]) for k in ("spoken", "visual", "adds"))
        if not gate.beat_matches(b["spoken"], subtitles, (a,z), tolerance=.25):
            raise ValueError(f"{a:g}s 的原话和当前版字幕不符，请重查时点")
        if (not visual or not gain or visual == quote or gain in {quote, visual} or gain in gains
                or gate.PLACEHOLDER.search(b["visual"]+b["adds"])):
            raise ValueError(f"{a:g}s 的画面要有独立信息。写出可看见的变化和观众多懂的内容")
        gains.add(gain)
    if style == gate.BEHIND_STYLE:
        words = spec.get("keywords", [])
        if not words or len(words) > gate.word_limits(duration)[1]:
            raise ValueError("只保留少量真正有用的判断词，别把每句再写一遍")
        if not spec.get("visuals") and not spec.get("hold_reason", "").strip():
            raise ValueError("只有标题和字。补充本片专属画面，或写清这段为何要留给表演")
    else:
        scenes = spec.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            raise ValueError("高级口播包装缺少为本片设计的图解或动作场景")
        for sc in scenes:
            if not isinstance(sc, dict):
                raise ValueError("请逐场写明图形或动作方案")
            relation = sc.get("relation", "")
            if not isinstance(relation, str) or gate.PLACEHOLDER.search(relation):
                raise ValueError("请说明本段画面表达的关系或变化")
            if sc.get("kind") == "motion":
                if not gate.norm(relation) or not sc.get("layers") or any(k in sc for k in ("nodes","edges","focus")):
                    raise ValueError("动作场景用 relation 说明变化、layers 安排动作。节点和箭头请放在单独的关系图场景")
                # 真实路径由 VisualDraft.motion_plan 一次性核对，复用生成端的时间与构图规则。
                continue
            if "layers" in sc or not sc.get("nodes") or not sc.get("edges"):
                raise ValueError("关系图需要节点和连线。用独立图层演绎时指定 kind 为 motion")
            if not any(x.get("image") for x in sc["nodes"]) and not sc.get("abstract_reason", "").strip():
                raise ValueError("全是编号。优先用真实图像或本片图形，纯抽象关系需说明理由")
            focus = sc.get("focus", [])
            if not focus or focus[-1]["id"] != "all" or not any(f["id"] != "all" for f in focus):
                raise ValueError("按台词指定对焦节点，末尾 all 回看全图")
            if not any(str(e.get("label") or "").strip() for e in sc["edges"]) and not gate.norm(relation):
                raise ValueError("说明线代表的真实关系，没有关系不要画箭头")


def check_coverage(spec, visuals, title_to=None):
    spans = [(float(b["at"]),float(b["to"])) for b in spec["beats"]]
    for v in visuals:
        if v["role"] not in ("behind-word","foreground","pip-board"):
            continue
        if not any(a-.2 <= v["at"] < z+.2 for a,z in spans):
            raise ValueError(f"{v['at']:g}s 的画面没有对应分镜，核对方案后再生成")
        if v["role"] == "behind-word":
            intro = float(spec["title"].get("end", 3.3)) if spec.get("title") and title_to is None else (title_to or 0)
            if v["at"] < intro - .02:
                raise ValueError("标题还没退场，关键词会和它争位置")
    if not any(v["role"] == spec["style"] for v in visuals):
        raise ValueError("实际图层缺少选定风格的主效果")


def moving_ranges(segment):
    """Only count actual changes while this layer is visible, excluding holds and transparent runs."""
    span = segment["target_timerange"]
    start, duration = span.get("start", 0), span["duration"]
    active, masks = [], []
    for group in segment.get("common_keyframes", []):
        prop = group["property_type"]
        # 剪映分开取整片段和关键帧，尾部可相差 1 微秒。
        points = sorted({min(k.get("time_offset", 0), duration): k["values"][0]
                         for k in group["keyframe_list"] if 0 <= k.get("time_offset", 0) <= duration + 1
                         and math.isfinite(k["values"][0])}.items())
        if not points:
            continue
        if prop in ("KFTypeAlpha", "KFTypeGlobalAlpha"):
            points = [(0, points[0][1]), *points, (duration, points[-1][1])]
            masks.append([(a,b) for (a,x),(b,y) in zip(points, points[1:]) if a < b and max(x,y) > 0])
        elif prop in ("KFTypePositionX","KFTypePositionY","KFTypeScaleX","KFTypeScaleY"):
            active.extend((a,b) for (a,x),(b,y) in zip(points, points[1:]) if abs(x-y) > 1e-6)
    if not masks and (segment.get("clip") or {}).get("alpha", 1) <= 0:
        return []
    for visible in masks:
        active = [(max(a,l), min(b,r)) for a,b in active for l,r in visible if a < r and b > l]
    return [((start+a)/1e6, (start+b)/1e6) for a,b in active]


def motion_windows(info, visuals):
    """Check the current timeline after hand edits, not just the original plan."""
    scenes = [v for v in visuals if v["role"] == gate.PIP_STYLE and v.get("kind") == "motion"]
    if not scenes:
        return []
    assets = {m["id"]: Path(m.get("path") or "").name for m in info["materials"]["videos"]}
    clips = [s for t in info["tracks"] if t["type"] == "video" and t.get("visible", True)
             for s in t["segments"] if s.get("visible", True)]
    windows = []
    for scene in scenes:
        layers = scene.get("layers", [])
        ids = {layer["segment_id"] for layer in layers if layer.get("segment_id")}
        files = {layer["asset"] for layer in layers if layer.get("asset")}
        active = []
        for s in clips:
            if s.get("id") not in ids and assets.get(s.get("material_id")) not in files:
                continue
            active.extend(moving_ranges(s))
        if not active:
            raise ValueError(f"{scene['at']:g}s 的原创动作层未找到可见的移动或缩放。请核对最新手调版本，保留原稿")
        # 每场任选一个真实动作时点复查，间歇停留不能充数。
        merged = []
        for a, b in sorted(active):
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a,b))
        windows.append(merged)
    return windows


def evidence(text, version, duration, style, notes, motion_windows=(), *, opening=None):
    """Frames are supporting evidence, not automatic aesthetic approval."""
    if not re.search(r"(?m)^版本[：:]\s*"+re.escape(version[:12])+r"\s*$", text):
        raise ValueError("审片记录不是这份最新草稿。请在保存后用 jy_export.py <草稿> --snapshot 核对版本")
    rows = re.findall(r"(?m)^(首轮|复查)\s+(\d+(?:\.\d+)?)s\s*\|\s*([^|\n]+)\|\s*([^|\n]+)$", text)
    records = []
    root = notes.resolve().parent
    for stage, when, rel, observation in rows:
        when = float(when)
        if not math.isfinite(when) or not (0 <= when < duration):
            raise ValueError("审片时间超出本条实际片长")
        path = (root / rel.strip()).resolve()
        if (not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() not in (".png",".jpg",".jpeg")
                or not gate.norm(observation)):
            raise ValueError("请放入该条审片目录下的真实预览截图，逐个时点写明观察结果")
        size, contrast = gate.image_info(path)
        if not size or min(size) < 270 or contrast < 12:
            raise ValueError(f"{path.name} 过小、空白或损坏，请重截包含字幕的整幅画面")
        row = dict(stage=stage, at=when, frame=gate.sha256(path), observation=gate.norm(observation))
        if opening and opening["at"] <= when <= opening["to"] and opening_style.observed(observation, opening["en"]):
            if abs(size[0] / size[1] - 9/16) > .035:
                raise ValueError("请截剪映播放器的完整竖画面，不带界面和黑边")
            boxes = opening.get("en_positions")
            box = boxes[round((when-opening["at"])*gate.FPS)] if boxes else opening["en_box"]
            if opening_style.visible_ink(path, box=box):
                row["hand"] = opening["en"]
        records.append(row)
    if opening:
        for stage in ("首轮", "复查"):
            if not any(r["stage"] == stage and r.get("hand") for r in records):
                raise ValueError(f"{stage}缺少片头实图。约 {opening['sample']:.2f}s 检查金色手写字、黑透和人物，"
                                 "在该图观察里写「手写」及实际读到的英文和位置。未见字先查遮挡和颜色")
        if len({r["frame"] for r in records if r.get("hand")}) < 2:
            raise ValueError("两轮片头复用了同一张图，请独立查看另一时刻的手写字，核对人物移动和笔画")
    final = [r for r in records if r["stage"]=="复查"]
    if (not any(r["stage"]=="首轮" for r in records) or len({r["at"] for r in final}) < 2
            or len({r["frame"] for r in final}) < 2 or len({r["observation"] for r in records}) != len(records)):
        raise ValueError("至少一张首轮和两个不同时刻的复查实图，逐张写明本片实况")
    for scene in motion_windows:
        if not any(a < r["at"] < b for a,b in scene for r in final):
            start,end = max(scene, key=lambda span: span[1]-span[0])
            raise ValueError(f"复查缺少这场动作中的实际画面，可在 {start:g}–{end:g}s 之间按当前走位截帧")
    focus = ("焦点","全图","连线","全景")
    if motion_windows:
        focus += ("动作","路径","跟随","走位","轨迹","推近","拉远","移动","缩放")
    terms = (("遮挡","发丝","头顶","遮罩"),("退场","图卡","留白","母题")) if style == gate.BEHIND_STYLE else (
        ("圆窗","跟脸"), focus)
    if any(not any(k in text for k in group) for group in terms):
        raise ValueError("复查需涵盖所选风格的关键画面和层次变化")
    return records
