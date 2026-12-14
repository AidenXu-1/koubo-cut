#!/usr/bin/env python3
"""After swapping in the HD A-roll, align the composition duration to its real frame count.

Usage: sync_duration.py <project> <clip id, e.g. c1>
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import json
import subprocess
import sys
from pathlib import Path

FPS = 30


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    project, cid = Path(sys.argv[1]), sys.argv[2]
    video = project / f"public/aroll_{cid}.mp4"
    segs = project / f"_work/{cid}_segs.json"
    out = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0",
                          "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(video)],
                         check=True, capture_output=True, text=True).stdout
    frames = int(out.strip().split(",")[0])
    data = json.loads(segs.read_text(encoding="utf-8"))
    data["duration"] = frames / FPS
    segs.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    subprocess.run([sys.executable, str(Path(__file__).with_name("make_data.py")), str(project)], check=True)
    print(f"✅ {cid}: {frames} 帧，{frames / FPS:.3f}s")


if __name__ == "__main__":
    main()
