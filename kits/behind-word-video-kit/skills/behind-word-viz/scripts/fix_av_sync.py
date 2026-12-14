#!/usr/bin/env python3
"""Measure final-vs-A-roll audio offset and correct a late audio track without re-encoding video.

Usage: fix_av_sync.py <final.mp4> <aroll.mp4>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

RATE = 8000
THRESHOLD = 0.010
MAX_LAG = 0.25


def pcm(path, start, length):
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", path,
         "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def offset_at(final, aroll, start, length):
    a, b = pcm(aroll, start, length), pcm(final, start, length)
    n = min(len(a), len(b))
    if n < RATE * 2 or np.std(a[:n]) < 1e-4 or np.std(b[:n]) < 1e-4:
        return None
    a, b = a[:n] - a[:n].mean(), b[:n] - b[:n].mean()
    size = 2 * n
    corr = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)), size)
    lag_max = int(MAX_LAG * RATE)
    lags = np.r_[np.arange(0, lag_max + 1), np.arange(-lag_max, 0)]
    values = np.r_[corr[:lag_max + 1], corr[-lag_max:]]
    return float(lags[int(np.argmax(values))] / RATE)


def measure(final, aroll):
    total = min(duration(final), duration(aroll))
    length = min(12.0, total)
    starts = [max(0.0, (total - length) * x) for x in (0.1, 0.5, 0.9)]
    found = [v for v in (offset_at(final, aroll, s, length) for s in starts) if v is not None]
    if not found:
        raise SystemExit("❌ 无法测量音画偏移：音频太短或无声")
    if max(found) - min(found) > 0.02:
        raise SystemExit(f"❌ 三处偏移不一致 {found}，请人工检查，未修改文件")
    return float(np.median(found))


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    final, aroll = sys.argv[1:]
    offset = measure(final, aroll)
    print(f"音频偏移 {offset * 1000:+.1f} ms")
    if abs(offset) <= THRESHOLD:
        print("✅ 音画同步")
        return
    if offset < 0:
        raise SystemExit("❌ 音频偏早，未自动修改，请人工检查")
    total = duration(final)
    fd, tmp = tempfile.mkstemp(suffix=".mp4", dir=os.path.dirname(os.path.abspath(final)))
    os.close(fd)
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", final, "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                        "-af", f"atrim=start={offset:.4f},asetpts=PTS-STARTPTS,apad", "-t", f"{total:.6f}",
                        "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", tmp], check=True)
        remaining = measure(tmp, aroll)
        if abs(remaining) > THRESHOLD:
            raise SystemExit(f"❌ 修正后仍偏 {remaining * 1000:+.1f} ms，未替换原文件")
        shutil.copymode(final, tmp)     # mkstemp 是 0600，别让成片变成只有本人可读
        os.replace(tmp, final)
        print(f"✅ 已修正，剩余 {remaining * 1000:+.1f} ms")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    main()
