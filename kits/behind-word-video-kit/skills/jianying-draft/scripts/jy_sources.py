"""按计划整理剪映源草稿的独立原片片段。仅转写使用临时拼接音频。"""

import hashlib
import json
import subprocess
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

FPS = 30
US = 1_000_000
RATE = 48000


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class Clip:
    path: Path
    facts: dict
    start_us: int
    first_frame: int
    frames: int
    original_start: Decimal
    original_end: Decimal

    @property
    def target_start(self):
        return self.first_frame * US // FPS

    @property
    def duration(self):
        return (self.first_frame + self.frames) * US // FPS - self.target_start

    def record(self):
        return {
            "source": str(self.path),
            "start": float(self.original_start),
            "end": float(self.original_end),
            "source_start_us": self.start_us,
            "target_start_us": self.target_start,
            "duration_us": self.duration,
            "target_start_frame": self.first_frame,
            "frames": self.frames,
        }


def seconds(value):
    try:
        parsed = Decimal(str(value))
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() and parsed >= 0 else None


def read_plan(plan, probe):
    data = json.loads(plan.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    rows = data.get("segments") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("拼接计划必须有非空的 segments 列表")
    facts_by_source = {}
    clips = []
    at = 0
    for index, row in enumerate(rows, 1):
        label = f"拼接计划第 {index} 段"
        if not isinstance(row, dict) or not isinstance(row.get("source"), str):
            raise ValueError(f"{label} 缺少原片路径")
        path = Path(row["source"]).expanduser()
        if not path.is_absolute() or not path.is_file():
            raise ValueError(f"{label} 请填写存在的原片绝对路径：{path}")
        path = path.resolve()
        start, end = seconds(row.get("start")), seconds(row.get("end"))
        if start is None or end is None or start >= end:
            raise ValueError(f"{label} 的原片秒数无效")
        if path not in facts_by_source:
            facts_by_source[path] = probe(path)
        facts = facts_by_source[path]
        if end > Decimal(str(facts["duration"])) + Decimal("0.000001"):
            raise ValueError(f"{label} 超过原片画面长度：{path.name}")
        frames = int((end - start) * FPS)
        if not frames:
            raise ValueError(f"{label} 不足 30fps 的一帧")
        clips.append(Clip(path, facts, int(start * US), at, frames, start, end))
        at += frames
    if len({Fraction(f["width"], f["height"]) for f in facts_by_source.values()}) > 1:
        raise ValueError("多原片画幅比例不同。请先确定画布和取景，统一比例后按新素材路径重列计划。")
    return clips


def input_record(video, clips, model, language):
    paths = dict.fromkeys(clip.path for clip in clips) if clips else {video: None}
    return {
        "version": 1, "model": model, "language": language,
        "sources": [{"path": str(path), "sha256": sha256(path)} for path in paths],
        "segments": [clip.record() for clip in clips] if clips else None,
    }


def render_audio(clips, output):
    """按草稿时间线抽第一音轨，每帧 1600 样本，无累计舍入。"""
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n"]
    parts = []
    for index, clip in enumerate(clips):
        samples = clip.frames * (RATE // FPS)
        cmd += ["-ss", f"{clip.start_us / US:.6f}", "-t", f"{clip.frames / FPS + 0.5:.6f}",
                "-i", str(clip.path)]
        parts.append(
            f"[{index}:a:0]aresample={RATE}:async=1:first_pts=0,aformat=channel_layouts=mono,"
            f"apad=pad_len={RATE // FPS},atrim=end_sample={samples},asetpts=N/SR/TB[a{index}]"
        )
    inputs = "".join(f"[a{i}]" for i in range(len(clips)))
    parts.append(f"{inputs}concat=n={len(clips)}:v=0:a=1[out]")
    result = subprocess.run(
        [*cmd, "-filter_complex", ";".join(parts), "-map", "[out]", "-c:a", "pcm_s16le", str(output)],
        capture_output=True, text=True,
    )
    if result.returncode:
        raise ValueError(f"无法按选定区间拼接转写音频：{result.stderr.strip()[-650:]}")
    import wave
    with wave.open(str(output), "rb") as wav:
        if wav.getframerate() != RATE or wav.getnframes() != sum(clip.frames for clip in clips) * (RATE // FPS):
            raise ValueError("选段音轨与画面长度不符，请检查原片是否缺声或断档")
