#!/usr/bin/env python3
"""预下载默认转写模型。已缓存时不联网。用法: rc_model.py [--model small] [--check]

退出码: 0 模型可用；1 下载失败或缺依赖。--check 只查缓存，不下载。
"""
import os, sys; sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))  # noqa: E401,E702
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import sys
from pathlib import Path

DEFAULT_MODEL = "small"
REQUIRED = ("model.bin", "config.json", "tokenizer.json")


def cached(name):
    from faster_whisper.utils import download_model
    try:
        folder = Path(download_model(name, local_files_only=True))
    except Exception:
        return None
    return folder if all((folder / f).is_file() and (folder / f).stat().st_size > 0 for f in REQUIRED) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    try:
        from faster_whisper.utils import download_model
    except ImportError:
        print("❌ 缺 faster-whisper，转写模型无法准备。先解决上面的 Python 依赖问题再运行 ./setup.sh")
        return 1
    if cached(a.model):
        print(f"✅ 转写模型 {a.model} 已缓存，跳过下载")
        return 0
    if a.check:
        print(f"❌ 转写模型 {a.model} 没有缓存")
        return 1
    print(f"下载转写模型 faster-whisper-{a.model}（约 480MB，只下这一次）…", flush=True)
    try:
        download_model(a.model)
    except Exception as e:
        reason = str(e).strip().splitlines()[0][:160] if str(e).strip() else type(e).__name__
        print(f"❌ 转写模型 {a.model} 下载失败：{reason}")
        print("   检查网络后重跑 ./setup.sh；访问 huggingface.co 不稳定时可设 HF_ENDPOINT 换镜像，或把已下载的模型放到 ~/.cache/huggingface/hub")
        return 1
    if not cached(a.model):
        print(f"❌ 转写模型 {a.model} 下载不完整，删掉 ~/.cache/huggingface/hub/models--Systran--faster-whisper-{a.model} 后重跑 ./setup.sh")
        return 1
    print(f"✅ 转写模型 {a.model} 已下载")
    return 0


if __name__ == "__main__":
    sys.exit(main())
