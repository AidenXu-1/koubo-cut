#!/usr/bin/env python3
"""把选定切片的多来源区间按计划接成一条口播源，供 rc_ingest.py 使用。

用法：python3 rc_sources.py <计划.json> <新输出目录>
计划：{"segments": [{"source": "原片A.mp4", "start": 3.5, "end": 9.2}]}
路径相对于计划所在目录。每条可来自不同素材，也可重排或重复。
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

FPS = 30
SAMPLE_RATE = 48000
SAMPLES_PER_FRAME = SAMPLE_RATE // FPS
FRAME_SECONDS = Decimal(1) / FPS
MAP_VERSION = 1
COLOR_PROPERTIES = ("color_space", "color_primaries", "color_transfer", "color_range")
HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}


@dataclass(frozen=True)
class Media:
    path: Path
    video: dict
    audio: dict
    size: tuple
    origin: Decimal
    duration: Decimal


@dataclass(frozen=True)
class SourceRange:
    source: Path
    start: Decimal
    end: Decimal

    def record(self):
        return {"source": str(self.source), "start": float(self.start), "end": float(self.end)}


@dataclass(frozen=True)
class Segment:
    media: Media
    start: Decimal
    end: Decimal
    frames: int
    at: int


def run(*command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{command[0]} 执行失败：\n{result.stderr.strip()[-2400:]}")
    return result.stdout


def probe(path):
    return json.loads(run(
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)
    ))


def sha256(path):
    checksum = hashlib.sha256()
    with path.open("rb") as media:
        while block := media.read(1024 * 1024):
            checksum.update(block)
    return checksum.hexdigest()


def number(value):
    try:
        parsed = Decimal(str(value))
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def read_media(path):
    if not path.is_file():
        raise ValueError(f"找不到原片文件：{path}")
    data = probe(path)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    if not video or not audio:
        raise ValueError(f"{path.name} 需同时有画面和口播音轨")
    side_data = video.get("side_data_list", [])
    side_types = [item.get("side_data_type", "").lower() for item in side_data]
    hdr_metadata = any("dovi" in kind or "mastering display" in kind for kind in side_types)
    bt2020 = video.get("color_primaries") == "bt2020" or video.get("color_space") in {"bt2020nc", "bt2020c"}
    if video.get("color_transfer") in HDR_TRANSFERS or hdr_metadata or bt2020:
        raise ValueError(f"{path.name} 是 HDR 或 BT.2020；HDR 可用工具包的 to_sdr.sh 转换，拼接前请统一为 SDR BT.709")
    rotation = next((item["rotation"] for item in side_data if "rotation" in item), 0)
    width, height = video["width"], video["height"]
    if (rotation % 90 or width % 2 or height % 2
            or video.get("sample_aspect_ratio") not in (None, "N/A", "0:1", "1:1")):
        raise ValueError(f"{path.name} 的旋转、尺寸或像素比例需先统一；请转为偶数宽高、方形像素的 SDR 视频")
    size = (height, width) if rotation % 180 else (width, height)
    duration = number(data["format"].get("duration"))
    if duration is None or duration <= 0:
        raise ValueError(f"无法读取 {path.name} 的时长；请先导出常规 MP4")
    origin = number(data["format"].get("start_time")) or Decimal(0)
    return Media(path, video, audio, size, origin, duration)


def check_coverage(segment, label):
    media = segment.media
    render_end = segment.start + Decimal(segment.frames) / FPS
    for stream, track in ((media.video, "画面"), (media.audio, "音频")):
        absolute_start = number(stream.get("start_time"))
        stream_duration = number(stream.get("duration"))
        track_start = absolute_start - media.origin if absolute_start is not None else Decimal(0)
        short_at_start = segment.start + FRAME_SECONDS < track_start
        short_at_end = stream_duration is not None and render_end > track_start + stream_duration + FRAME_SECONDS
        if short_at_start or short_at_end:
            raise ValueError(f"{label} 选择区间超出 {media.path.name} 的{track}范围；请缩短区间或先修正原片")


def parse_ranges(rows, base, label):
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{label} 必须包含非空的 segments 列表")
    ranges = []
    for index, row in enumerate(rows, 1):
        item = f"{label}第 {index} 段"
        if not isinstance(row, dict) or not isinstance(row.get("source"), str) or not row["source"].strip():
            raise ValueError(f"{item} 缺少 source 原片路径")
        start, end = number(row.get("start")), number(row.get("end"))
        if start is None or end is None or not 0 <= start < end:
            raise ValueError(f"{item} 请用相对原片起点的非负秒数，且 start 小于 end")
        path = (base / Path(row["source"]).expanduser()).resolve()
        ranges.append(SourceRange(path, start, end))
    return ranges


def require_ranges(expected, actual):
    if len(expected) != len(actual):
        raise ValueError(f"接入素材有 {len(actual)} 段，已确认计划要求 {len(expected)} 段；请按已绑定的原片区间接入")
    for index, (selected, fed) in enumerate(zip(expected, actual), 1):
        if selected != fed:
            raise ValueError(
                f"第 {index} 段接入素材与已确认计划不符。"
                f"确认的是「{selected.source}」{selected.start}–{selected.end} 秒，"
                f"本次收到「{fed.source}」{fed.start}–{fed.end} 秒。"
                "请按绑定的原片、区间和顺序接入；改用转换副本或另一重拍时请确认新批次。"
            )


def read_plan(plan_path):
    data = json.loads(plan_path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    rows = data.get("segments") if isinstance(data, dict) else None
    seen = {}
    segments = []
    at = 0
    for index, row in enumerate(parse_ranges(rows, plan_path.parent, "计划"), 1):
        label = f"计划第 {index} 段"
        path, start, end = row.source, row.start, row.end
        if path not in seen:
            seen[path] = read_media(path)
        media = seen[path]
        # ffprobe 的容器时长通常只保留六位小数。
        if end > media.duration + Decimal("0.000001"):
            raise ValueError(f"{label} 结束时间 {end} 超出 {path.name} 的时长 {media.duration} 秒")
        frames = int((end - start) * FPS)
        if frames < 1:
            raise ValueError(f"{label} 不足一帧（1/30 秒）；请扩大区间")
        segment = Segment(media, start, end, frames, at)
        check_coverage(segment, label)
        segments.append(segment)
        at += frames
    if len({media.size for media in seen.values()}) > 1:
        raise ValueError("原片显示尺寸不一致；请先把所有素材裁切、缩放或补边成同一宽高与构图，再用新文件拼接")
    colors = {}
    for key in COLOR_PROPERTIES:
        values = {media.video.get(key) for media in seen.values()}
        values.difference_update((None, "unknown", "unspecified", "reserved", "N/A"))
        if len(values) > 1:
            raise ValueError(f"原片的色彩标记 {key} 不一致；请先把素材统一转为 SDR BT.709")
        if values:
            colors[key] = values.pop()
    return segments, colors


def combine(segments, colors, target):
    command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-n"]
    filters = []
    concat_inputs = []
    for index, segment in enumerate(segments):
        # 每段独立寻址。多给解码器半秒读到截止帧，再按帧/样本截到精确长度。
        read_seconds = Decimal(segment.frames) / FPS + Decimal("0.5")
        command += ["-threads", "2", "-ss", format(segment.start, "f"),
                    "-t", format(read_seconds, "f"), "-i", str(segment.media.path)]
        video = segment.media.video["index"]
        audio = segment.media.audio["index"]
        color_range = colors.get("color_range")
        scale = f",scale=iw:ih:out_range={color_range}" if color_range else ""
        # 末端最多补一帧真实画面、一个帧长的音频。源短得更多会在写出后被拦下。
        filters.append(
            f"[{index}:{video}]fps={FPS}:start_time=0{scale},format=yuv420p,setsar=1,"
            f"tpad=stop_mode=clone:stop=1,trim=end_frame={segment.frames},setpts=PTS-STARTPTS[v{index}]"
        )
        filters.append(
            f"[{index}:{audio}]aresample={SAMPLE_RATE}:async=1:first_pts=0,"
            f"aformat=channel_layouts=stereo,apad=pad_len={SAMPLES_PER_FRAME},"
            f"atrim=end_sample={segment.frames * SAMPLES_PER_FRAME},asetpts=N/SR/TB[a{index}]"
        )
        concat_inputs.append(f"[v{index}][a{index}]")
    filters.append("".join(concat_inputs) + f"concat=n={len(segments)}:v=1:a=1[vcat][acat]")
    # 复用连续的帧号和样本数当时间戳，避免每一段各自取整累积偏差。
    filters.extend((f"[vcat]settb=1/{FPS},setpts=N[v]", "[acat]asetpts=N/SR/TB[a]"))
    options = {"color_space": "-colorspace", "color_primaries": "-color_primaries",
               "color_transfer": "-color_trc", "color_range": "-color_range"}
    color_flags = [item for key, value in colors.items() for item in (options[key], value)]
    run(*command, "-filter_complex_threads", "2", "-filter_complex", ";".join(filters),
        "-map", "[v]", "-map", "[a]", "-map_metadata", "-1", "-map_chapters", "-1",
        "-fps_mode", "passthrough", "-c:v", "libx264", "-preset", "medium", "-crf", "12",
        "-pix_fmt", "yuv420p", "-video_track_timescale", "30000", *color_flags,
        "-c:a", "alac", "-sample_fmt", "s32p", "-movflags", "+faststart", str(target))


def verify(path, frames, size):
    data = probe(path)
    streams = data["streams"]
    if len(streams) != 2 or [s["codec_type"] for s in streams] != ["video", "audio"]:
        raise ValueError("合成口播源需有一条画面和一条人声音轨")
    video, audio = streams
    video_duration = Fraction(video["time_base"]) * int(video["duration_ts"])
    expected = Fraction(frames, FPS)
    audio_duration = Fraction(audio["time_base"]) * int(audio["duration_ts"])
    if (int(video.get("nb_frames", 0)) != frames or (video["width"], video["height"]) != size
            or Fraction(video["avg_frame_rate"]) != FPS or video_duration != expected
            or video["codec_name"] != "h264" or video["pix_fmt"] != "yuv420p"
            or number(video.get("start_time")) != 0):
        raise ValueError("合成后画面帧数、帧率或尺寸与计划不一致，请核对原片是否有坏帧或断档")
    if (audio_duration != expected or int(audio["sample_rate"]) != SAMPLE_RATE
            or audio["codec_name"] != "alac" or audio["channels"] != 2 or number(audio.get("start_time")) != 0):
        raise ValueError("合成后音频时长与画面不一致，请核对原片音轨")


def source_map(plan, segments, media_path):
    total_frames = sum(segment.frames for segment in segments)
    return {
        "version": MAP_VERSION, "plan": str(plan), "media": media_path.name,
        "media_sha256": sha256(media_path),
        "fps": FPS, "sample_rate": SAMPLE_RATE, "total_frames": total_frames,
        "width": segments[0].media.size[0], "height": segments[0].media.size[1],
        "segments": [{
            "source": str(s.media.path),
            "source_start": float(s.start), "source_end_requested": float(s.end),
            "source_end": float(s.start + Decimal(s.frames) / FPS),
            "timeline_start_frame": s.at, "timeline_end_frame": s.at + s.frames,
            "timeline_start": round(s.at / FPS, 6),
            "timeline_end": round((s.at + s.frames) / FPS, 6),
        } for s in segments],
    }


def verified_source_map(video, master, expected=None):
    """核对配套映射、时间线和媒体，供 rc_ingest 的 --assembled 使用。"""
    path = video.with_name("source-map.json")
    if not path.is_file():
        raise ValueError(f"找不到 {path}；请使用 rc_sources.py 生成的整套材料")
    raw = path.read_text(encoding="utf-8")
    info = json.loads(raw, parse_float=Decimal)
    if (not isinstance(info, dict) or info.get("version") != MAP_VERSION or info.get("media") != video.name
            or info.get("fps") != FPS or info.get("sample_rate") != SAMPLE_RATE):
        raise ValueError(f"{path.name} 不是与该视频配套的 rc_sources 映射")
    frames = info.get("total_frames")
    size = info.get("width"), info.get("height")
    if any(type(n) is not int or n <= 0 for n in (frames, *size)):
        raise ValueError(f"{path.name} 的总帧数或尺寸不正确")
    rows = info.get("segments")
    at = 0
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{path.name} 缺少来源区间")
    origins = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{path.name} 的来源区间格式不正确")
        start, end = row.get("timeline_start_frame"), row.get("timeline_end_frame")
        if type(start) is not int or type(end) is not int or start != at or end <= at:
            raise ValueError(f"{path.name} 的时间线帧号不连续")
        at = end
        origins.append({"source": row.get("source"), "start": row.get("source_start"),
                        "end": row.get("source_end_requested")})
    if at != frames:
        raise ValueError(f"{path.name} 中的来源区间和总帧数不一致")
    actual = parse_ranges(origins, path.parent, "合成来源")
    if expected is not None:
        require_ranges(expected, actual)
    shutil.copyfile(video, master)
    if info.get("media_sha256") != sha256(master):
        raise ValueError(f"{path.name} 与当前视频不配套；请重用原合成包或重新合成")
    verify(master, frames, size)
    return raw, actual


def publish(staging, output):
    # 保留旧交付。独占新目录后才发布，链接不会覆盖意外出现的文件。
    output.mkdir()
    written = []
    try:
        for name in ("source-map.json", "source.mp4"):
            target = output / name
            os.link(staging / name, target)
            written.append(target)
    except BaseException:
        for target in written:
            target.unlink(missing_ok=True)
        if not any(output.iterdir()):
            output.rmdir()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="必须是尚未创建的输出目录")
    args = parser.parse_args()
    plan = args.plan.expanduser().resolve()
    output = args.output.expanduser().absolute()
    try:
        if output.exists() or output.is_symlink():
            raise ValueError(f"输出目录已存在，保留原文件；请另选目录：{output}")
        segments, colors = read_plan(plan)
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".rc-sources-", dir=output.parent) as directory:
            staging = Path(directory)
            video = staging / "source.mp4"
            combine(segments, colors, video)
            verify(video, sum(s.frames for s in segments), segments[0].media.size)
            info = source_map(plan, segments, video)
            (staging / "source-map.json").write_text(
                json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            publish(staging, output)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"未合成：{exc}\n")
    print(f"✅ {len(segments)} 段，{info['total_frames']} 帧；合成口播源：{output / 'source.mp4'}")
    print(f"来源映射：{output / 'source-map.json'}")


if __name__ == "__main__":
    main()
