"""独立的剪映英文字幕轨。只读用户原轨，沿用最新中文字幕的微秒时间。"""

import copy
import hashlib
import json
import math
import re
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from jy import material_index, text_of
from subtitle_text import subtitle_english

EN_TRACK = "口播英文字幕"
SKILLS = Path(__file__).resolve().parents[2]
HAN = re.compile(r"[\u3400-\u9fff]")
# 剪映 1080 × 1920 画布，中文 10 号约 60px，英文 5.3 号约 32px。
MIN_SIZE, TARGET_SIZE = 4.4, 5.3


@dataclass(frozen=True)
class Cue:
    track: str
    span: tuple
    text: str
    x: float
    y: float
    size: float
    scale_x: float


def _read(info, ids=None, *, english_ids=()):
    materials = material_index(info)
    result = {}
    for t in info["tracks"]:
        if t["type"] != "text" or (ids is not None and t["id"] not in ids):
            continue
        items = []
        named = t.get("name") == EN_TRACK or t["id"] in english_ids
        for s in t.get("segments", []):
            mat = materials.get(s["material_id"], (None, {}))[1]
            if mat.get("type") != "subtitle" and not named:
                continue  # 中文轨可能混有开场题字
            tr = s["target_timerange"]
            a, length = int(tr.get("start", 0)), int(tr["duration"])
            clip = s.get("clip", {})
            loc = clip.get("transform", {})
            scale = clip.get("scale", {})
            raw = mat.get("content", "")
            try:
                content = json.loads(raw)
            except (TypeError, ValueError):
                content = {}
            # 手工清空后 recognize_text 仍可能是旧识别结果。只以实际显示文字为准。
            if isinstance(content, dict) and "text" in content:
                text = content["text"].strip() if isinstance(content["text"], str) else ""
            elif "content" in mat and (not isinstance(raw, str) or not raw.strip()):
                text = ""
            else:
                text = text_of(mat)
            if (a < 0 or length <= 0 or a + length > info["duration"] or not text
                    or not s.get("visible", True) or not t.get("visible", True) or clip.get("alpha", 1) == 0):
                raise ValueError(f"{a/1e6:g}s 的字幕为空、隐藏或时间无效，请核对最新保存的字幕轨")
            if "\n" in text or "\r" in text:
                raise ValueError(f"{a/1e6:g}s 的字幕已有多行，请在副本中整理为中英文独立轨再继续")
            try:
                size = float(content["styles"][0]["size"])
            except (KeyError, TypeError, ValueError, IndexError):
                size = float(mat.get("font_size", 10))
            items.append(Cue(t["id"], (a, length), text, float(loc.get("x", 0)), float(loc.get("y", 0)),
                             size * float(scale.get("y", 1)), float(scale.get("x", 1)) / max(.01, float(scale.get("y", 1)))))
        if items:
            if t["id"] in result:
                raise ValueError("出现重复字幕轨标识，请核对当前草稿")
            result[t["id"]] = items
    if ids is not None and set(result) != set(ids):
        raise ValueError("原双语字幕轨已被删除或替换，先核对当前中英文及其时间")
    return result


def _timeline(cues, label):
    ordered = sorted(cues, key=lambda c: c.span)
    last = 0
    for c in ordered:
        start, duration = c.span
        if start < last:
            raise ValueError(f"{start/1e6:g}s 的{label}有重叠或重复字幕，请在副本上先确认分轨和断句")
        last = start + duration
    return ordered


def _source(info, report=None):
    # 复查时既要认得被重命名的原轨，也要发现用户后来复制或重新识别的字幕。
    known_en = set(report["en_track_ids"]) if report else set()
    known_zh = set(report["zh_track_ids"]) if report else set()
    tracks = _read(info, english_ids=known_en)
    en_ids = known_en | {t["id"] for t in info["tracks"] if t.get("name") == EN_TRACK}
    # 不能把同一中文轨里的 AI、年份或纯英文专名当成独立翻译。
    if any(HAN.search(c.text) for group in tracks.values() for c in group):
        en_ids.update(k for k, group in tracks.items() if k not in known_zh and not any(HAN.search(c.text) for c in group)
                      and any(re.search(r"[A-Za-z]", c.text) for c in group))
    zh = _timeline((c for k, group in tracks.items() if k not in en_ids for c in group), "中文字幕")
    if not zh:
        raise ValueError("没有可对齐的原生中文字幕，请先检查最新粗剪的字幕轨")
    spans = {c.span: c.y for c in zh}
    # 手工添加的英文可能是普通文本。仅在下方且与中文逐句同起落时识别，不把包装题字算入。
    for t in info["tracks"]:
        if t["type"] != "text" or t["id"] in tracks or not t.get("segments"):
            continue
        # 常驻的英文人名、职务和角标不随中文换行，不应误认成字幕。
        if not any((span := (s["target_timerange"].get("start", 0), s["target_timerange"]["duration"])) in spans
                   and s.get("clip", {}).get("transform", {}).get("y", 0) < min(-.4, spans[span])
                   for s in t["segments"]):
            continue
        track = _read(info, [t["id"]], english_ids={t["id"]})[t["id"]]
        if any(re.search(r"[A-Za-z]", c.text) and not HAN.search(c.text) for c in track):
            tracks[t["id"]] = track
            en_ids.add(t["id"])
    en = _timeline((c for k, group in tracks.items() if k in en_ids for c in group), "英文字幕")
    if report and ({c.track for c in zh} != known_zh or {c.track for c in en} != known_en):
        raise ValueError("双语字幕轨有新增、删除或替换，请核对当前中英文及其时间")
    if any(c.span not in spans for c in en):
        raise ValueError("已有英文字幕与中文字幕起止不一致，请先核对原稿，避免重复添加")
    return zh, {c.span: c for c in en}


def rows(info):
    """返回待逐句翻译的当前字幕。保留已有的英文，不触碰原草稿。"""
    zh, en = _source(info)
    return [{"zh": c.text, "en": en[c.span].text if c.span in en else ""} for c in zh]


def _english(text, number):
    cleaned = subtitle_english(text)
    if not cleaned:
        raise ValueError(f"第 {number} 条缺少有效英文，请按最新中文逐句提供单行译文")
    return cleaned


def _translations(zh, expected):
    if not isinstance(expected, list) or len(expected) != len(zh):
        raise ValueError(f"bilingual 需要逐条中英文，共 {len(zh)} 条。按最新粗剪字幕顺序填写 zh 和 en")
    result = []
    for i, (c, row) in enumerate(zip(zh, expected), 1):
        if not isinstance(row, dict) or row.get("zh") != c.text:
            raise ValueError(f"第 {i} 条中文已变或顺序不符，请按最新字幕「{c.text}」重新核对英文")
        result.append(_english(row.get("en"), i))
    return result


@lru_cache(maxsize=1)
def _font():
    from PIL import ImageFont
    name = "SourceHanSansCN-Regular.otf"
    for path in (Path.home() / "Library/Fonts" / name, SKILLS / "behind-word-viz/assets/fonts" / name):
        if path.is_file():
            return ImageFont.truetype(str(path), 64)
    raise ValueError("缺少随包的思源黑体，先检查字体")


def _limit(text, x):
    # 左右各留 60px，扣除手调轨的偏移；对实际字形测量，再给字距留余量。
    width = 960 - 1080 * abs(x)
    return width / max(1, (_font().getlength(text) / 64 + len(text) * .012) * 6)


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _insert(writer, track, cue, english, index, preset):
    from jy_style import apply_to_material
    size = min(TARGET_SIZE, math.floor(_limit(english, cue.x) * 10) / 10)
    if size < MIN_SIZE:
        raise ValueError(f"第 {index} 条英文超过单行安全宽度，请精简译文或检查中文字幕横向位置")
    style = copy.deepcopy(preset)
    font = str(_font().path)
    color = [230/255, 230/255, 234/255]
    style["fields"].update(font_size=size, font_path=font, font_resource_id="", text_color="#E6E6EA",
                           bold_width=0.0, shadow_distance=2.8, border_width=0.0)
    st = style["style"]
    st.update(size=size, bold=False, font={"path": font, "id": ""})
    st["fill"]["content"]["solid"]["color"] = color
    for shadow in st.get("shadows", []):
        shadow["distance"] = 2.8
    # 普通文字轨可独立改英文，不受剪映识别字幕的「全部应用」和自动校字影响。
    m = copy.deepcopy(writer.REF_CN)
    m.update(id=str(uuid.uuid4()).upper(), type="text", content=json.dumps({"text": english}))
    m.pop("base_content", None)
    apply_to_material(m, style)
    writer.add_mat("texts", m)
    segment = copy.deepcopy(writer.ref["tracks"][0]["segments"][0])
    segment.update(id=str(uuid.uuid4()).upper(), material_id=m["id"], extra_material_refs=[],
                   common_keyframes=[], target_timerange={"start": cue.span[0], "duration": cue.span[1]})
    segment["clip"] = copy.deepcopy(style["clip"])
    # 原生时间码精确复用。中文默认 1498px，英文中心 1563px。
    y = cue.y - max(65, 3 * (cue.size + size) + 19) / 960
    segment["clip"]["transform"].update(x=cue.x, y=y)
    track["segments"].append(segment)


def add(writer):
    """把待翻译的行写入独立英文轨，现有译文只校验、不覆盖。"""
    from jy_style import load_preset
    zh, existing = _source(writer.d)
    translations = _translations(zh, writer.spec.get("bilingual"))
    track = None
    en_ids = {c.track for c in existing.values()}
    for i, (c, text) in enumerate(zip(zh, translations), 1):
        prior = existing.get(c.span)
        if prior:
            if _english(prior.text, i) != text:
                raise ValueError(f"第 {i} 条已有英文与方案不同，保留原稿，请先核对用户的译文")
            continue
        if track is None:
            track = writer.tr("text", EN_TRACK)
            en_ids.add(track["id"])
            preset = load_preset()
        _insert(writer, track, c, text, i, preset)
    return {"count": len(zh), "zh_track_ids": sorted({c.track for c in zh}), "en_track_ids": sorted(en_ids),
            "zh_hashes": [_hash(c.text) for c in zh], "en_hashes": [_hash(t) for t in translations]}


def verify(info, report, expected=None):
    """核对刚写入或手调后的实际轨道和可见区域，返回需重读的行号（从 1 开始）。"""
    if not isinstance(report, dict) or not report.get("zh_track_ids") or not report.get("en_track_ids"):
        raise ValueError("缺少双语轨道记录，请核对实际精剪稿")
    zh, by_span = _source(info, report)
    if len(zh) != len(by_span):
        raise ValueError("中英文轨需逐句配对，请核对漏译或多余的字幕")
    translations = _translations(zh, expected) if expected is not None else None
    actual = []
    for i, a in enumerate(zh, 1):
        b = by_span[a.span]
        text = _english(b.text, i)
        if translations is not None and text != translations[i - 1]:
            raise ValueError(f"第 {i} 条英文与本次校对结果不一致")
        actual.append(text)
        if (not all(math.isfinite(x) for x in (a.y, a.size, b.x, b.y, b.size, b.scale_x))
                or b.size < MIN_SIZE - .05 or b.scale_x <= 0
                or b.size * b.scale_x > _limit(b.text, b.x) + .05
                or (a.y - b.y) * 960 < 3 * (a.size + b.size) + 4
                or (1 - b.y) * 960 + 3 * b.size > 1670):
            raise ValueError(f"第 {i} 条英文与中文过近、字号过小或超出安全区，请核对实际画面后调整")
    glossary = SKILLS / "remotion-cut/glossary.tsv"
    if glossary.is_file():
        for line in glossary.read_text(encoding="utf-8-sig").splitlines():
            term = line.split("\t")
            if len(term) < 3 or line.startswith("#") or not term[1] or not term[2]:
                continue
            for i, c in enumerate(zh):
                if term[1] in c.text and term[2].lower() not in " ".join(actual[max(0,i-1):i+2]).lower():
                    raise ValueError(f"第 {i+1} 条的「{term[1]}」英文需按术语表用 {term[2]}")
    def changed(lang, texts):
        old = report[lang + "_hashes"]
        return [i for i, text in enumerate(texts, 1) if i > len(old) or old[i-1] != _hash(text)]
    return {"count": len(zh), "zh_track_ids": report["zh_track_ids"], "en_track_ids": report["en_track_ids"],
            "changed_zh": changed("zh", (c.text for c in zh)), "changed_en": changed("en", actual)}
