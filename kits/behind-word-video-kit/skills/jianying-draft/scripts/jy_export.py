#!/usr/bin/env python3
"""从已验收的剪映草稿原生导出，或核验用户在剪映中导出的本地 MP4。"""

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))
import kit_python  # noqa: E402,F401
from jy import MAIN_FILES, US, decrypt_text  # noqa: E402
from jy_audio import real_path  # noqa: E402
from jy_sources import sha256  # noqa: E402

APP = Path("/Applications/VideoFusion-macOS.app")
STUDIO = APP / "Contents/Resources/canvas_agent/studioagent/runtime/studio-cli.mjs"
AX_SCRIPT = Path(__file__).with_name("gui") / "export_ax.swift"
RESOLUTIONS = {480: "480p", 720: "720p", 1080: "1080p", 1440: "2k", 2160: "4k", 4320: "8k"}
HASH_SMALL_MEDIA = 16 * 1024 * 1024


def media_paths(value, root):
    if isinstance(value, list):
        for item in value:
            yield from media_paths(item, root)
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and key.lower().endswith("path") and item:
                item = real_path(item, root)
                if item.startswith("file://"):
                    url = urlsplit(item)
                    if url.netloc in ("", "localhost"):
                        item = unquote(url.path)
                if item.startswith(("/", "~/")):
                    yield Path(item).expanduser()
                elif "://" not in item and not item.startswith("##"):
                    relative = Path(item)
                    if relative.suffix and ".." not in relative.parts:
                        yield root / relative
            elif key in ("content", "base_content") and isinstance(item, str) and item.startswith("{"):
                try:
                    text = json.loads(item)
                except ValueError:
                    continue
                yield from media_paths(text, root)
            else:
                yield from media_paths(item, root)


def media_record(path):
    target = path.resolve()
    if not target.is_file():
        return str(path), {"resolved": str(target), "file": False}
    stat = target.stat()
    record = {"resolved": str(target), "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    if stat.st_size <= HASH_SMALL_MEDIA:
        record["sha256"] = sha256(target)
        after = target.stat()
        if (after.st_size, after.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
            raise ValueError(f"读取时素材仍在变化：{path.name}")
    return str(path), record


def draft_snapshot(draft, timeline=None):
    """返回可在阶段验收中冻结的单条剪映编辑版本。只读磁盘。"""
    root = Path(draft).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("请提供已验收剪映草稿文件夹的绝对路径")
    main = next((root / name for name in MAIN_FILES if (root / name).is_file()), None)
    if main is None:
        raise ValueError("草稿目录缺少主时间线文件")
    project_path = root / "Timelines/project.json"
    project_bytes = project_path.read_bytes() if project_path.is_file() else None
    project = json.loads(project_bytes) if project_bytes else {}
    timelines = [item for item in project.get("timelines", []) if not item.get("is_marked_delete")]
    if timeline:
        options = [item for item in timelines if timeline in (item["name"], item["id"])]
        if len(options) != 1:
            raise ValueError("时间线名或 ID 未唯一匹配当前目录")
        selected = options[0]
    elif len(timelines) > 1:
        raise ValueError("合集请明确指定 --timeline；不能以默认主线冒充已选时间线")
    else:
        selected = timelines[0] if timelines else None
    if selected:
        timeline_id = selected["id"]
        if not isinstance(timeline_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", timeline_id):
            raise ValueError("时间线 ID 无效")
        folder = root / "Timelines" / timeline_id
        chosen = next((folder / name for name in MAIN_FILES if (folder / name).is_file()), None)
        if chosen is None:
            raise ValueError("指定时间线缺少草稿文件")
    else:
        chosen = main
    chosen_bytes = chosen.read_bytes()
    info = json.loads(decrypt_text(chosen_bytes.decode("utf-8")))
    canvas = info["canvas_config"]
    duration_us = info["duration"]
    if not isinstance(duration_us, (int, float)) or duration_us <= 0 or not math.isfinite(duration_us):
        raise ValueError("时间线没有有效时长")
    if selected and info.get("id") != selected["id"]:
        raise ValueError("时间线实际 ID 与草稿登记不一致")
    files = {chosen, main}
    if project_path.is_file():
        files.add(project_path)
    for name in ("draft_content.json", "draft_info.json", "sub_draft_config.json"):
        files.update((root / "subdraft").rglob(name))
    signatures = {}
    paths = set(media_paths(info.get("materials", {}), root))
    for path in sorted(files):
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError(f"版本记录含无效文件：{path.name}")
        file_body = path.read_bytes()
        signatures[str(path.relative_to(root))] = hashlib.sha256(file_body).hexdigest()
        if "subdraft" in path.relative_to(root).parts and path.name in MAIN_FILES:
            sub = json.loads(decrypt_text(file_body.decode("utf-8")))
            paths.update(media_paths(sub.get("materials", {}), root))
    if signatures[str(chosen.relative_to(root))] != hashlib.sha256(chosen_bytes).hexdigest() or (
        project_bytes is not None and signatures["Timelines/project.json"] != hashlib.sha256(project_bytes).hexdigest()
    ):
        raise ValueError("读取时剪映仍在保存草稿，请等保存完成后重新核对")
    assets = dict(media_record(path) for path in sorted(paths))
    version = {"root": str(root), "timeline_id": info.get("id"), "files": signatures, "media": assets}
    signature = hashlib.sha256(json.dumps(version, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {
        "version": 1, "draft": str(root), "name": root.name, "project_id": project.get("id"),
        "timeline_id": info.get("id"), "timeline": selected["name"] if selected else root.name,
        "timeline_count": len(timelines) or 1, "duration_us": duration_us,
        "width": canvas["width"], "height": canvas["height"], "fps": info.get("fps") or 30,
        "sha256": signature, "files": signatures, "media": assets,
    }


def checked_run(cmd, timeout):
    result = subprocess.run(list(map(str, cmd)), capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise ValueError(f"{Path(cmd[0]).name} 未完成：{detail[-850:]}")
    return result


def verify_mp4(file, draft, width, height, fps, timeout):
    if not file.is_file() or file.suffix.lower() != ".mp4" or file.stat().st_size <= 0:
        raise ValueError("没有可验的本地 MP4 文件")
    stable = file.stat()
    result = checked_run(["ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format",
                          "-of", "json", file], timeout)
    probe = json.loads(result.stdout)
    video = next((s for s in probe["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    if not video or not audio:
        raise ValueError("MP4 需同时有画面和音轨")
    if "mp4" not in probe["format"].get("format_name", "").split(","):
        raise ValueError("实际封装并非 MP4")
    if (video["width"], video["height"]) != (width, height):
        raise ValueError(f"成片分辨率 {video['width']}×{video['height']}，要求 {width}×{height}")
    if any(side.get("rotation", 0) % 360 for side in video.get("side_data_list", [])):
        raise ValueError("成片有非零旋转标记，显示方向与交付尺寸不一致")
    observed_fps = float(Fraction(video["avg_frame_rate"]))
    if abs(observed_fps - fps) > 0.06:
        raise ValueError(f"成片帧率 {observed_fps:.3f}，要求 {fps}")
    duration = draft["duration_us"] / US
    frames = int(video.get("nb_read_frames", 0))
    # 29.97 与标称 30 的偏差会随时长累积。帧率已核准，按实际速率核对完整帧数。
    if frames <= 0 or abs(frames - round(duration * observed_fps)) > 2:
        raise ValueError(f"成片解码 {frames} 帧，与验收时间线 {duration:.3f} 秒不符")
    video_duration = float(video.get("duration", probe["format"]["duration"]))
    audio_duration = float(audio.get("duration", probe["format"]["duration"]))
    if abs(video_duration - duration) > max(0.12, 2 / fps) or abs(audio_duration - video_duration) > 0.15:
        raise ValueError("成片时长或音视频轨时长与验收版不符")
    decoded = checked_run(["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror", "-i", file,
                           "-map", "0:v:0", "-map", "0:a:0", "-af", "volumedetect", "-f", "null", "-"], timeout)
    peak = re.search(r"max_volume:\s*(-?(?:\d+(?:\.\d+)?|inf)) dB", decoded.stderr)
    if not peak or float(peak.group(1)) <= -65:
        raise ValueError("成片音轨无可用声音，请检查是否误选草稿或导出静音")
    digest = sha256(file)
    latest = file.stat()
    if (stable.st_size, stable.st_mtime_ns) != (latest.st_size, latest.st_mtime_ns):
        raise ValueError("成片在检查期间仍在变化，请等剪映完成导出")
    return {
        "width": width, "height": height, "fps": observed_fps, "frames": frames,
        "duration": video_duration, "audio_duration": audio_duration,
        "video_codec": video["codec_name"], "audio_codec": audio["codec_name"],
        "max_volume_db": float(peak.group(1)), "full_decode": True,
        "file_sha256": digest, "bytes": latest.st_size,
    }


def studio_response(cmd, work, timeout):
    result = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=timeout)
    try:
        outcome = json.loads(result.stdout)
    except ValueError as exc:
        raise ValueError("剪映 Studio 没有返回可核对的执行结果") from exc
    if result.returncode or outcome.get("schema") != "studio-agent.cli-result.v1" or outcome.get("status") != "completed":
        error = outcome.get("error", {})
        raise ValueError(f"剪映 Studio 未完成：{error.get('code', 'unknown')} {error.get('message', '')}")
    return outcome.get("data", {})


def studio_export(args, draft, output):
    if not os.environ.get("STUDIO_CLI_HOST_CONTEXT"):
        raise ValueError("当前终端没有剪映 Studio 授权上下文，请在 Studio Host Shell 调用，或从已打开的剪映用桌面出口")
    if not STUDIO.is_file() or not draft["project_id"] or not draft["timeline_id"]:
        raise ValueError("当前剪映缺原生导出 CLI，或草稿无法提供明确工程与时间线 ID")
    if not args.catalog_revision or not re.fullmatch(r"sha256:[0-9a-f]{64}", args.catalog_revision):
        raise ValueError("Studio 原生导出需要已核实的 --catalog-revision，避免误用当前绑定工程")
    if min(args.width, args.height) not in RESOLUTIONS:
        raise ValueError("Studio 的分辨率需选 480p、720p、1080p、2K、4K 或 8K")
    work = args.studio_workspace.expanduser().resolve()
    if not output.is_relative_to(work):
        raise ValueError("Studio 输出目录必须在已授权工程工作区内")
    if draft["width"] * args.height != draft["height"] * args.width:
        raise ValueError("设定输出比例和验收草稿不同，请在剪映核对画布后重新验收")
    caller = ["node", str(STUDIO), "timeline"]
    target = ["--project-id", draft["project_id"], "--timeline-id", draft["timeline_id"],
              "--catalog-revision", args.catalog_revision]
    studio_response([*caller, "read", *target], work, args.timeout)
    studio_response([*caller, "export", *target, "--output-path", str(output.relative_to(work)),
                     "--resolution", RESOLUTIONS[min(args.width, args.height)], "--format", "mp4",
                     "--frame-rate", str(args.fps), "--no-add-cover-to-video-start",
                     "--wait-for-algorithms"], work, args.timeout)
    studio_response([*caller, "read", *target], work, args.timeout)


def desktop_export(args, draft, output):
    if draft["timeline_count"] != 1:
        raise ValueError("桌面自动导出只支持已打开的单时间线独立草稿")
    cache = Path(tempfile.gettempdir()) / "jy-export-swift-module-cache"
    cache.mkdir(parents=True, exist_ok=True)
    command = ["/usr/bin/swift", "-module-cache-path", str(cache), str(AX_SCRIPT), draft["draft"],
               str(output), str(args.width), str(args.height), str(args.fps), draft["timeline_id"] or ""]
    checked_run(command, min(args.timeout, 80))
    start = time.monotonic()
    stable_since, stat = None, None
    while time.monotonic() - start < args.timeout:
        if output.is_file():
            current = output.stat()
            key = current.st_mtime_ns, current.st_size
            if key != stat:
                stable_since = time.monotonic()
                stat = key
            elif current.st_size > 0 and time.monotonic() - stable_since >= 3:
                probe = subprocess.run(["ffprobe", "-v", "error", str(output)], capture_output=True)
                if not probe.returncode:
                    return
        time.sleep(1)
    raise ValueError("等待剪映生成 MP4 超时，未交付。请检查剪映界面和显示的临时目录")


def export(args, draft):
    output = args.output.expanduser().absolute()
    if output.suffix.lower() != ".mp4" or output.exists() or output.is_symlink():
        raise ValueError("--output 请指定未存在的 .mp4 文件，不覆盖已有成片")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".jy-export-", dir=output.parent)).resolve()
    media = staging / "正在导出.mp4"
    print(f"剪映导出临时文件：{media}", file=sys.stderr)
    backend = args.backend if args.backend != "auto" else (
        "studio" if os.environ.get("STUDIO_CLI_HOST_CONTEXT") else "desktop"
    )
    try:
        (studio_export if backend == "studio" else desktop_export)(args, draft, media)
        result = verify_mp4(media, draft, args.width, args.height, args.fps, args.timeout)
        if draft_snapshot(args.draft, args.timeline)["sha256"] != draft["sha256"]:
            raise ValueError("草稿在导出期间发生保存或变更，未把文件作为已验收版本交付")
        os.link(media, output)
        shutil.rmtree(staging)
        return output.resolve(), "jianying_" + backend, result
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ValueError(f"{exc}；临时目录保留在 {staging}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--timeline", help="草稿内准确的时间线名或 ID")
    method = parser.add_mutually_exclusive_group(required=True)
    method.add_argument("--snapshot", action="store_true")
    method.add_argument("--output", type=Path, help="从剪映导出到一个未存在的本地 MP4")
    method.add_argument("--verify", type=Path, help="检查用户从已验收时间线导出的本地 MP4")
    parser.add_argument("--expected-sha256", help="验收时 --snapshot 返回的 sha256")
    parser.add_argument("--manual-confirmation", help="用户对剪映实际导出草稿/时间线的确认原话")
    parser.add_argument("--backend", choices=["auto", "studio", "desktop"], default="auto")
    parser.add_argument("--catalog-revision", help="剪映 Studio 工程目录修订值 sha256:<hex>")
    parser.add_argument("--studio-workspace", type=Path, default=Path.cwd())
    parser.add_argument("--width", type=int, default=1080)
    parser.add_argument("--height", type=int, default=1920)
    parser.add_argument("--fps", type=float, default=30)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    try:
        draft = draft_snapshot(args.draft, args.timeline)
        if args.snapshot:
            print(json.dumps(draft, ensure_ascii=False, indent=2))
            return
        if not args.expected_sha256 or args.expected_sha256.lower() != draft["sha256"]:
            raise ValueError("草稿与本条已验收的版本指纹不一致，请重新确认当前版本")
        if min(args.width, args.height) <= 0 or not math.isfinite(args.fps) or args.fps <= 0 or args.timeout <= 0:
            raise ValueError("导出尺寸、帧率和超时需是正数")
        manual = None
        if args.verify:
            manual = (args.manual_confirmation or "").strip()
            if not manual:
                raise ValueError("请用 --manual-confirmation 记录实际确认过的剪映草稿、时间线和本地导出结果")
            output = args.verify.expanduser().resolve()
            origin = "verified_jianying_ui_file"
            result = verify_mp4(output, draft, args.width, args.height, args.fps, args.timeout)
            if draft_snapshot(args.draft, args.timeline)["sha256"] != draft["sha256"]:
                raise ValueError("草稿在验片期间变化，请重新确认")
        else:
            output, origin, result = export(args, draft)
        print(json.dumps({
            "version": 1, "ok": True, "origin": origin, "output": str(output),
            "draft": draft, "verification": result, "manual_confirmation": manual,
        }, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, ZeroDivisionError, subprocess.SubprocessError) as error:
        parser.exit(1, f"剪映交付未通过：{error}\n")


if __name__ == "__main__":
    main()
