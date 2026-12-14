#!/usr/bin/env python3
"""按 Clip 的高清分段窗口抠像，逐帧校验后才替换有效人物层。用法：person_windows.py <工程> c1"""
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "tools"))
try:
    import kit_python  # noqa: F401
except ImportError:
    pass
import subprocess
import tempfile

from matte_qa import FPS, check_window, probe, windows

SK = Path(__file__).resolve().parent


def generate(project, clip):
    source = project / f"public/aroll_{clip}.mp4"
    w, h, total = probe(source)
    ranges = list(windows(project, clip, total))
    (project / "_work").mkdir(exist_ok=True)
    with (tempfile.TemporaryDirectory(dir=project / "_work", prefix=".matte-") as tmp,
          tempfile.TemporaryDirectory(prefix="vision-") as tool):
        folder = Path(tmp)
        binary = Path(tool) / "segment"
        subprocess.run(["swiftc", "-O", str(SK / "seg.swift"), "-o", str(binary)], check=True)
        for i, (start, count) in enumerate(ranges):
            segment = folder / "source.mp4"
            out = folder / f"person_{clip}_w{i}.webm"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start / FPS:.6f}", "-i", str(source),
                            "-frames:v", str(count), "-an", "-c:v", "libx264", "-crf", "12", "-preset", "fast",
                            str(segment)], check=True)
            with subprocess.Popen([str(binary), str(segment), str(w), str(h)], stdout=subprocess.PIPE) as process:
                try:
                    # 没有有效遮罩帧时不能沿用上一帧或产出不透明的完整视频。
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(segment),
                                    "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
                                    "-filter_complex", f"[1:v]gblur=sigma={1.2 * w / 720:.2f},format=gray[m];[0:v][m]alphamerge=shortest=1:repeatlast=0,format=yuva420p[v]",
                                    "-map", "[v]", "-an", "-c:v", "libvpx-vp9", "-b:v", "8M", "-g", "15", "-deadline", "good",
                                    "-cpu-used", "4", "-row-mt", "1", "-auto-alt-ref", "0", str(out)], stdin=process.stdout, check=True)
                finally:
                    process.stdout.close()
                if process.wait() != 0:
                    raise ValueError("Vision 人物分割失败")
            if probe(out) != (w, h, count):
                raise ValueError(f"{out.name} 缺少有效遮罩或与原片帧数不符")
            check_window(source, out, start, count, True)
        for out in folder.glob("*.webm"):
            out.replace(project / "public" / out.name)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    try:
        generate(Path(sys.argv[1]), sys.argv[2])
    except (OSError, ValueError, IndexError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"高清抠像失败，原人物层已保留：{error}")
