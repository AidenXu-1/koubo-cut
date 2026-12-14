#!/usr/bin/env python3
"""沙箱里的 AI 用它把渲染请求交给沙箱外的 render_helper.py，等结果，打印真实日志，并用任务的真实退出码退出。

用法（都在仓库根目录运行，工程写成 projects/<工程名>）:
  python3 tools/render_request.py status
  python3 tools/render_request.py install <工程>                        # 复用 pnpm 依赖和浏览器，已有修改则保留并提示
  python3 tools/render_request.py studio-start <工程> [--poll]          # 回显 http://localhost:<端口>
  python3 tools/render_request.py studio-stop <工程>
  python3 tools/render_request.py studio-list
  python3 tools/render_request.py still <工程> --comp <id> --frame <帧> [--out out/x.png] [--scale 0.5]
  python3 tools/render_request.py review <工程> "C1-片名:c1" ["C2-片名:c2" …]
  python3 tools/render_request.py qa <工程> range <起> <止> <步长>   或   qa <工程> <秒> <秒> …   [--comp Main]
  python3 tools/render_request.py matte <工程> c1 [--windows]
  python3 tools/render_request.py pip-adopt <工程>
  python3 tools/render_request.py cover-seg <工程> _work/cover/帧.png _work/cover/遮罩.png
  python3 tools/render_request.py to-sdr <工程> <HDR 视频的绝对路径> _work/sdr.mp4 [--start 秒 --duration 秒]
  python3 tools/render_request.py round-begin <工程> [--final]
  python3 tools/render_request.py gate-package <工程>
  python3 tools/render_request.py export <工程> <输出目录> "C1-片名:文件名" […] [--conc 3]
  python3 tools/render_request.py render-chunks <工程> [--concurrency 6]
  python3 tools/render_request.py wait|log|cancel <任务id>
通用参数: --timeout <秒>（任务最长运行时间）  --no-wait（只提交，打印任务 id）

退出码: 任务自己的退出码；3 助手没在运行；64 助手拒绝了请求；124 超时；130 被取消；75 助手重启导致任务丢失；2 用法错误。
只用标准库。只读写仓库里的 .render-helper/。
"""
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import json
import secrets
import shlex
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / ".render-helper"
HEARTBEAT_STALE = 15.0
EXIT_NO_HELPER = 3
NEEDS_NO_PROJECT = {"studio-list"}


def start_hint(why):
    return (f"❌ 渲染助手没在运行（{why}）。\n"
            "   这一步需要沙箱外的 Chromium / Vision，沙箱里跑不了。停下，请使用者在另一个普通终端（不是 Codex 里）运行：\n\n"
            f"     cd {shlex.quote(str(ROOT))} && source .venv/bin/activate && python3 tools/render_helper.py\n\n"
            "   助手显示「渲染助手已启动」后，原样重跑这条命令。不要改用别的办法绕过，也不要把这一步记成通过。")


def heartbeat():
    """返回 (心跳内容, None) 或 (None, 原因)。"""
    path = QUEUE / "heartbeat.json"
    try:
        beat = json.loads(path.read_text(encoding="utf-8"))
        age = time.time() - float(beat["time"])
    except FileNotFoundError:
        return None, "没有心跳文件"
    except (OSError, ValueError, KeyError, TypeError):
        return None, "心跳文件读不了"
    if age > HEARTBEAT_STALE:
        return None, f"心跳停在 {age:.0f} 秒前"
    return beat, None


def submit(action, project, args, timeout):
    job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(4)
    req = {"v": 1, "id": job_id, "action": action, "args": args}
    if project is not None:
        req["project"] = project
    if timeout is not None:
        req["timeout"] = timeout
    folder = QUEUE / "requests"
    tmp = folder / f".{job_id}.tmp"
    tmp.write_text(json.dumps(req, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.rename(folder / f"{job_id}.json")
    return job_id


def follow(job_id, echo=True):
    """边等边打印日志。返回结果字典；助手中途没了返回 None。"""
    log, result = QUEUE / "logs" / f"{job_id}.log", QUEUE / "results" / f"{job_id}.json"
    pos, last_ok = 0, time.time()

    def drain():
        nonlocal pos
        try:
            with open(log, "rb") as f:
                f.seek(pos)
                data = f.read()
        except OSError:
            return
        if data and echo:
            sys.stdout.write(data.decode("utf-8", "replace"))
            sys.stdout.flush()
        pos += len(data)

    while True:
        drain()
        if result.is_file():
            try:
                record = json.loads(result.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                record = None
            if record:
                drain()
                return record
        if heartbeat()[0]:
            last_ok = time.time()
        elif time.time() - last_ok > HEARTBEAT_STALE:
            return None
        time.sleep(0.3)


def finish(record):
    if record is None:
        print("\n" + start_hint("等待过程中心跳断了，任务可能没跑完"))
        return EXIT_NO_HELPER
    state, code = record.get("state"), record.get("exit_code")
    extras = {k: v for k, v in record.items() if k in ("url", "port", "studios", "stopped", "reused")}
    if extras:
        print(json.dumps(extras, ensure_ascii=False))
    if state == "rejected":
        print("❌ 助手拒绝了这个请求（退出码 64），原因见上面这一行「[render-helper] 拒绝」。按原因修好再提交，不要绕过")
    elif state == "done":
        print(f"✅ {record.get('action')} 完成（任务 {record.get('id')}，{record.get('seconds', 0)}s）")
    else:
        print(f"❌ {record.get('action')} {state}，退出码 {code}" + (f"：{record['reason']}" if record.get("reason") else "") + f"（任务 {record.get('id')}）")
    return code if isinstance(code, int) else 1


def number(text):
    value = float(text)
    return int(value) if value == int(value) else value


def build(argv):
    ap = argparse.ArgumentParser(description="把渲染请求交给沙箱外的 render_helper.py", usage="见 python3 tools/render_request.py --help", epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--timeout", type=int)
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--poll", action="store_true")
    ap.add_argument("--comp")
    ap.add_argument("--frame", type=int)
    ap.add_argument("--out")
    ap.add_argument("--scale", type=float)
    ap.add_argument("--windows", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--conc", type=int)
    ap.add_argument("--frame-timeout-ms", type=int)
    ap.add_argument("--jpeg-quality", type=int)
    ap.add_argument("--concurrency", type=int)
    ap.add_argument("--start", type=float)
    ap.add_argument("--duration", type=float)
    a = ap.parse_args(argv)
    rest = list(a.rest)
    project = None
    if a.action not in NEEDS_NO_PROJECT | {"status", "wait", "log", "cancel"}:
        if not rest:
            ap.error(f"{a.action} 要写工程：projects/<工程名>")
        project = rest.pop(0).rstrip("/")
        candidate = Path(project)
        if candidate.is_absolute():       # 允许写绝对路径，交给助手的仍是 projects/<名>
            try:
                project = str(candidate.relative_to(ROOT))
            except ValueError:
                pass
    args = {}
    if a.action == "studio-start" and a.poll:
        args["poll"] = True
    elif a.action == "still":
        if a.comp is None or a.frame is None:
            ap.error("still 要 --comp 和 --frame")
        args = {"comp": a.comp, "frame": a.frame}
        if a.out:
            args["out"] = a.out
        if a.scale is not None:
            args["scale"] = a.scale
    elif a.action == "review":
        args = {"specs": rest}
        rest = []
    elif a.action == "qa":
        try:
            if rest and rest[0] == "range":
                args = {"range": [number(x) for x in rest[1:]]}
            else:
                args = {"secs": [number(x) for x in rest]}
        except ValueError:
            ap.error("qa 后面写 range <起> <止> <步长>，或若干秒数")
        if a.comp:
            args["comp"] = a.comp
        rest = []
    elif a.action == "export":
        if len(rest) < 2:
            ap.error('export 写成：export <工程> <输出目录> "C1-片名:文件名"')
        out_dir = Path(rest[0]).expanduser()
        args = {"out_dir": str(out_dir if out_dir.is_absolute() else (Path.cwd() / out_dir)), "specs": rest[1:]}
        for key, value in (("conc", a.conc), ("frame_timeout_ms", a.frame_timeout_ms), ("jpeg_quality", a.jpeg_quality)):
            if value is not None:
                args[key] = value
        rest = []
    elif a.action == "render-chunks" and a.concurrency is not None:
        args["concurrency"] = a.concurrency
    elif a.action == "matte":
        if len(rest) != 1:
            ap.error("matte 写成：matte <工程> c1")
        args = {"clip": rest.pop(0)}
        if a.windows:
            args["windows"] = True
    elif a.action == "cover-seg":
        if len(rest) != 2:
            ap.error("cover-seg 写成：cover-seg <工程> <_work/…/帧.png> <_work/…/遮罩.png>")
        args = {"image": rest[0], "mask": rest[1]}
        rest = []
    elif a.action == "to-sdr":
        if len(rest) != 2:
            ap.error("to-sdr 写成：to-sdr <工程> <HDR 视频> <_work/sdr.mp4>")
        args = {"input": str(Path(rest[0]).expanduser().resolve()), "out": rest[1]}
        if a.start is not None:
            args["start"] = a.start
        if a.duration is not None:
            args["duration"] = a.duration
        rest = []
    elif a.action == "round-begin" and a.final:
        args["final"] = True
    return a, project, args, rest


def main(argv=None):
    a, project, args, rest = build(sys.argv[1:] if argv is None else argv)
    if a.action == "status":
        beat, why = heartbeat()
        if not beat:
            print(start_hint(why))
            return EXIT_NO_HELPER
        print(f"✅ 渲染助手在运行：pid {beat.get('pid')}，工具版本 {str(beat.get('commit'))[:21]}，依赖仓{'就绪' if beat.get('store') else '未安装'}")
        print(f"   正在跑：{json.dumps(beat.get('running'), ensure_ascii=False) if beat.get('running') else '无'}")
        print(f"   Studio：{json.dumps(beat.get('studios') or {}, ensure_ascii=False)}")
        print(f"   允许的工程外输出目录：{beat.get('allow_output') or '无'}")
        return 0
    if a.action in ("wait", "log", "cancel"):
        if len(rest) != 1:
            print(f"用法：render_request.py {a.action} <任务id>")
            return 2
        job_id = rest[0]
        if a.action == "cancel":
            (QUEUE / "cancel").mkdir(parents=True, exist_ok=True)
            (QUEUE / "cancel" / job_id).write_text("", encoding="utf-8")
            print(f"已请求取消 {job_id}")
            return 0
        if a.action == "log":
            path = QUEUE / "logs" / f"{job_id}.log"
            if not path.is_file():
                print(f"❌ 没有这个任务的日志：{job_id}")
                return 2
            sys.stdout.write(path.read_text(encoding="utf-8", errors="replace"))
            result = QUEUE / "results" / f"{job_id}.json"
            return finish(json.loads(result.read_text(encoding="utf-8"))) if result.is_file() else 0
        return finish(follow(job_id))
    if rest:
        print(f"❌ 多余的参数：{rest}")
        return 2
    beat, why = heartbeat()
    if not beat:
        print(start_hint(why))
        return EXIT_NO_HELPER
    try:
        job_id = submit(a.action, project, args, a.timeout)
    except OSError as e:
        print(f"❌ 写不了请求文件：{e}")
        return EXIT_NO_HELPER
    if a.no_wait:
        print(job_id)
        return 0
    try:
        return finish(follow(job_id))
    except KeyboardInterrupt:
        (QUEUE / "cancel" / job_id).write_text("", encoding="utf-8")
        print(f"\n已请求取消 {job_id}")
        return 130


if __name__ == "__main__":
    sys.exit(main())
