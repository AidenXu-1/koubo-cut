#!/usr/bin/env python3
"""核对剪辑方案、登记选择，逐条绑定独立工程，并从真实验收记录读取进度。"""
import argparse
import fcntl
import hashlib
import sys
import json
import math
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path

import gate


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_new(path, text):
    """中断可重试。已经绑定的工程、计划及手改文件不允许被另一条覆盖。"""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        try:
            os.link(stream.name, path)
        except FileExistsError:
            if path.is_symlink() or path.read_text(encoding="utf-8") != text:
                raise ValueError(f"{path} 已有不同内容，请另用新版本目录")


def serialize(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def validate(plan):
    if not isinstance(plan, dict) or plan.get("type") not in ("规划口播", "现场记录"):
        raise ValueError("先确认本批素材类型：规划口播 / 现场记录")
    if plan["type"] == "规划口播" and not str(plan.get("script") or "").strip():
        raise ValueError("记录对照过的文稿，或使用者让你无稿继续的回复")
    episodes = plan.get("episodes")
    if not isinstance(episodes, list):
        raise ValueError("没有可执行的成片计划，请先核对素材")
    ids = set()
    for item in episodes:
        if not isinstance(item, dict):
            raise ValueError("每条计划需列出编号、选题、开头、结构、调整依据、预计秒数和原片区间")
        key = item.get("id")
        if not isinstance(key, str) or not re.fullmatch(r"[0-9]{1,6}", key) or int(key) in ids:
            raise ValueError(f"编号须为唯一数字字符串：{key}")
        ids.add(int(key))
        for field in ("topic", "opening", "structure"):
            if not isinstance(item.get(field), str) or not gate.norm(item[field]):
                raise ValueError(f"{key} 缺少 {field}")
        if "route" in item or "style" in item:
            raise ValueError(f"{key} 内容计划不预设路线和包装。请在对应步骤单独登记")
        if item.get("edit_mode") not in MODES or not isinstance(item.get("reason"), str) or not gate.norm(item["reason"]):
            raise ValueError(f"{key} 需写 edit_mode (keep/local/rebuild) 和保留或调整依据 reason")
        if not seconds(item.get("seconds")) or item["seconds"] <= 0:
            raise ValueError(f"{key} 需要预计成片秒数")
        if not isinstance(item.get("segments"), list) or not item["segments"]:
            raise ValueError(f"{key} 缺少原片区间")
        previous = {}
        for row in item["segments"]:
            if not isinstance(row, dict) or not isinstance(row.get("source"), str) or not Path(row["source"]).is_absolute():
                raise ValueError(f"{key} 请写原片的绝对路径")
            if not seconds(row.get("start")) or not seconds(row.get("end")) or row["end"] <= row["start"]:
                raise ValueError(f"{key} 原片起止秒数不对")
            if item["edit_mode"] == "keep":
                source = Path(row["source"]).resolve()
                if row["start"] < previous.get(source, 0) - .002:
                    raise ValueError(f"{key} 同一原片的区间倒序或重复，请核对时间；确需调序时标明局部优化或重构及理由")
                previous[source] = row["end"]
    return episodes


def seconds(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def select(folder, plan, args):
    episodes = plan["episodes"]
    ids = [item["id"] for item in episodes] if args.all else args.ids
    chosen = [item for item in episodes if item["id"] in ids]
    if not chosen or len(chosen) != len(ids):
        raise ValueError("包含重复或计划里不存在的编号，请按展示的编号选择")
    reply = args.reply.strip()
    scoped = gate.scoped_reply(reply, len(episodes))
    literal = gate.norm(scoped)
    numbers = gate.reply_numbers(scoped)
    chosen_numbers = {int(n) for n in ids}
    all_numbers = {int(item["id"]) for item in episodes}
    # 只接收完整的肯定答复。“全部作废”“全部需要补充”不能靠一个“全部”放行。
    explicit_all = re.fullmatch(
        r"(?:好的?|可以|行|确认|我|就|请|帮我|选|选择|直接|按计划)*"
        r"(?:a|a?(?:全选|全部|全都|整批|(?:都|(?:全部|全|整批|每条|一起|一并)都?)"
        r"(?:按计划)?(?:采用|剪辑?|做|要|用|选|保留|通过|可以|行|按计划)))"
        r"(?:吧|了|就行|就好)?", literal)
    single = len(episodes) == 1 and re.fullmatch(r"可以|确认|好|好呀|好的|行|就剪这条|按计划剪|开始剪|ok", literal)
    if re.search(r"[/／~～至到–—-]|[不没未]|再看|[等缓]|[先再]想|晚点|后面", reply):
        raise ValueError("选片含保留意见或范围不清，请先按条目确认")
    exact = (numbers == chosen_numbers if numbers
             else (explicit_all or single) and chosen_numbers == all_numbers)
    if numbers:
        # 只识别明确指向一组编号的选择。不能把同一句里被搁置的编号一并登记。
        remaining = re.sub(r"(?:第?[0-9]+(?:条|个|号)?(?:和|及|与)?)", "", literal)
        if not re.fullmatch(r"(?:b|选|选择|只|部分|就|采用|要|用|剪|留|保留|做|都|全|通过|确认|可以|我|先|这|请|帮我|视频|选题|第|条|吧|好|行|开始)*", remaining):
            raise ValueError("请分条核实实际选片意见，暂缓和手改的条目不能一并确认")
    if (not exact or gate.NEGATIVE.search(reply) or gate.AMBIGUOUS.search(reply)
            or gate.NOT_REVIEWED.search(reply) or gate.PLACEHOLDER.search(reply)
            or gate.THIRD_PERSON.search(reply) or re.search(r"^([cde]|重)|别|另|待|暂|先等等|不要|不动|不选|缓|以后|除|漏|放弃|去掉|换成|怎么|只看|先看|待改|不做|改成|跳过|取消|舍弃|重新", literal)
            or numbers and not re.search(r"剪|选|要|做|通过|可以|留|^b|^第?[0-9]", literal)):
        raise ValueError("请核对用户选择。全部用 A 或全部剪，部分用编号，补漏、改动或有疑义时先更新计划再选")
    snapshot = {"plan": plan, "ids": ids, "reply": reply,
                "sources": {item["id"]: inputs(item) for item in chosen}}
    snapshot["digest"] = digest(snapshot)
    save_new(folder / "selected.json", serialize(snapshot))
    print("已选", "、".join(ids))


def current(folder):
    snapshot = read(folder / "selected.json")
    if snapshot.pop("digest", "") != digest(snapshot):
        raise ValueError("选片记录已变更或属于旧版，停止沿用。请核对旧工程")
    episodes = validate(snapshot["plan"])
    if snapshot["plan"] != read(folder / "plan.json"):
        raise ValueError("计划已变，原选择仅适用于已确认版本。新版请用新批次目录")
    return [dict(item, reply=snapshot["reply"], batch=folder.name, type=snapshot["plan"]["type"], inputs=snapshot["sources"][item["id"]])
            for item in episodes if item["id"] in snapshot["ids"]]



MODES = {"keep": "保留原结构", "local": "局部优化", "rebuild": "整体重构"}
ROUTES = {"jianying": "剪映草稿仿写", "remotion": "Remotion 包装"}
STYLES = {"behind-word": "简单口播包装", "pip-board": "高级口播包装"}


def inputs(item):
    # 快速识别同路径重拍。母版/剪映媒体在各自交付检查中进一步核实。
    output = {}
    for seg in item["segments"]:
        p = Path(seg["source"]).resolve(strict=True)
        if not p.is_file():
            raise ValueError(f"缺少原片 {p}")
        st = p.stat()
        output[str(p)] = [st.st_size, st.st_mtime_ns]
    return output


def digest(obj):
    return hashlib.sha256(serialize(obj).encode()).hexdigest()


def choice(kind, value, reply, ids, *, whole_group=True):
    scoped = gate.scoped_reply(reply, len(ids) if kind == "route" and whole_group else None)
    literal = gate.norm(scoped)
    if (not literal or re.search(r"[/／~～至到–—-]", reply) or any(pattern.search(reply) for pattern in (
            gate.NEGATIVE, gate.AMBIGUOUS, gate.THIRD_PERSON, gate.NOT_REVIEWED, gate.PLACEHOLDER))
            or re.search(r"自动|随便|另|推荐|都行|都可以|或者|不要|不选|别用|待定|你选|你定|你决定|暂时|跳过|除了|除外|[不没否]|先别|[?？]", reply)):
        raise ValueError("需要本步骤用户明确的 A 或 B 选择")
    numbers = gate.reply_numbers(scoped)
    if numbers and (not {int(i) for i in ids} <= numbers if kind == "style" else numbers != {int(i) for i in ids}):
        raise ValueError("选择原话的编号与本次登记范围不一致，请按实际分组拆开")
    groups = ({"jianying": ("a","剪映草稿仿写","剪映草稿","剪映"), "remotion": ("b","remotion包装","remotion")}
              if kind == "route" else
              {"behind-word": ("a","简单口播包装","简单包装","简单"),
               "pip-board": ("b","高级口播包装","高级包装","高级")})
    # 只接收一组同义选项。字母只在本次问题内有效。
    stripped = re.sub(r"(?:这次|本次|统一|全都|全部|都|这|按|用|选择|选|走|采用|我|想|要|就|请|做|给|第|个|条|号|和|及|方案|路线|方式|风格|吧|[0-9]+)", "", literal)
    options = groups[value]
    if stripped not in (*options, *(options[0]+label for label in options[1:])):
        raise ValueError("请只摘录对应条目在这道选择题中的真实选项，不能用其他环节的回复")
    return reply.strip()


def routed(folder, item):
    path = folder / ("route-" + item["id"] + ".json")
    if not path.exists():
        return item
    record = read(path)
    if (record.pop("digest", "") != digest(record) or record["episode"] != digest(item)
            or record["route"] not in ROUTES):
        raise ValueError("路线记录有变化，请核对原计划和选择")
    return dict(item, route=record["route"], route_reply=record["reply"])


def set_routes(folder, chosen, args):
    ids = [e["id"] for e in chosen] if args.all else args.ids
    if len(set(ids)) != len(ids) or set(ids) - {e["id"] for e in chosen}:
        raise ValueError("只能给已经选中的编号指定路线")
    reply = choice("route", args.route, args.reply, ids, whole_group=len(ids) == len(chosen))
    records = {}
    for e in chosen:
        if e["id"] not in ids:
            continue
        if inputs(e) != e["inputs"]:
            raise ValueError(f'{e["id"]} 原片已变，先核对新版')
        old = routed(folder, e)
        if old.get("route"):
            if old["route"] != args.route:
                raise ValueError("本条已选其他路线。更换路线请保留原工程，在新批次重新登记本条")
            continue
        row = {"episode": digest(e), "route": args.route, "reply": reply}
        row["digest"] = digest(row)
        records[folder / ("route-" + e["id"] + ".json")] = serialize(row)
    for path, data in records.items():
        save_new(path, data)
    print("、".join(ids), ROUTES[args.route])


def bind(project, episode):
    if project.is_symlink() or project.parent.is_symlink():
        raise ValueError("工程不能是符号链接")
    folder = project / "_gate"
    if project.exists():
        if not (folder / "episode.json").exists() or read(folder / "episode.json") != episode:
            raise ValueError("工程已存在，不覆盖或借用其他条目")
    else:
        if episode["route"] == "remotion":
            import style
            style.init(project)
        folder.mkdir(exist_ok=True, parents=True)
    save_new(folder / "episode.json", serialize(episode))
    save_new(folder / "user_selected_clip.txt", episode["reply"] + "\n")
    print(f'{episode["id"]} 已绑定 {project.name}，原片区间见 _gate/episode.json')


def status(project, episode):
    if inputs(episode) != episode["inputs"]:
        return "原片已变，暂停该条并核对最新版"
    if not episode.get("route"):
        return "等待选择剪辑方式"
    binding = project / "_gate/episode.json"
    if not binding.exists():
        return "待接入"
    if read(binding) != episode:
        return "计划与工程不符，请核对"
    if episode["route"] == "jianying":
        import draft_flow
        return draft_flow.status(project, episode)
    stopped = gate.plan_change(project)
    if stopped:
        return f"待确认新计划（旧工程停用）　{stopped['reply']}"
    changes = sorted((project / "_gate/history").glob("*/request.json"))
    if changes:
        latest = read(changes[-1])
        if not (project / "_gate" / (latest["stage"] + ".json")).exists():
            name = {"plan": "新计划", "cut": "粗剪", "package": "精剪"}[latest["stage"]]
            return f"待修改（{name}）　{latest['reply']}"
    previous = None
    next_step = {"plan": "准备计划", "cut": "待粗剪", "preview": "等粗剪确认",
                 "package": "待精剪", "accept": "等精剪验收", "export": "精剪已验收，待高清导出和复核"}
    for stage in gate.STAGES:
        if stage == "package" and gate.project_style(project) not in STYLES:
            return "粗剪已确认，等待选择包装风格"
        problem, stamp = gate.stamp_problem(project, stage, previous)
        if problem:
            if problem == "还没有通过":
                return next_step[stage]
            return f"{next_step[stage]}（{problem}）"
        previous = stamp["seal"]
    return "已验收并导出"


def revise(project, episode, stage, reply):
    folder = project / "_gate"
    if gate.plan_change(project):
        raise ValueError("本条改计划，请保留旧工程并登记新批次")
    if not reply.strip() or read(folder / "episode.json") != episode:
        raise ValueError("请核对工程和真实修改意见")
    history = folder / "history" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    history.mkdir(parents=True)
    save_new(history / "request.json", serialize({"stage": stage, "reply": reply}))
    stages = gate.STAGES[gate.STAGES.index(stage):]
    for name in stages:
        for rel in (name + ".json", "log/" + name + ".json"):
            if (folder / rel).is_file():
                (history / rel).parent.mkdir(exist_ok=True)
                (folder / rel).rename(history / rel)
    # 仅收存旧记录。工程、原始素材、手剪源文件及导出文件均留在原地。
    for rel in ["rounds", "user_confirmed_package.txt", "user_confirmed_export.txt"] + (
            ["user_confirmed_cut.txt"] if "preview" in stages else []):
        if (folder / rel).exists():
            (folder / rel).rename(history / rel)
    print(f"已暂停本条，旧复核记录在 {history}。核对最新工程后，重新交付预览。")



def parse():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("show", "select", "route", "bind", "status", "revise", "style",
                 "jy-review", "jy-approve", "jy-lines", "jy-pack", "jy-export"):
        sub = commands.add_parser(name, **({"help":"按本条已确认粗剪的字幕顺序列出中英文，供 AI 翻译"} if name == "jy-lines" else {}))
        sub.add_argument("folder", type=Path, help="含 plan.json 的独立批次目录")
        if name in ("select", "route"):
            group = sub.add_mutually_exclusive_group(required=True)
            group.add_argument("--ids", nargs="+")
            group.add_argument("--all", action="store_true")
        elif name not in ("show", "status"):
            sub.add_argument("id")
        if name == "route":
            sub.add_argument("route", choices=ROUTES)
        if name == "style":
            sub.add_argument("style", choices=STYLES)
        if name == "revise":
            sub.add_argument("--stage", choices=("plan", "cut", "package"), required=True)
        if name in ("jy-review", "jy-approve"):
            sub.add_argument("stage", choices=("cut", "package"))
        if name == "jy-review":
            sub.add_argument("--draft", type=Path, required=True)
            sub.add_argument("--notes", type=Path, required=True, help="真实审片记录")
        if name == "jy-pack":
            sub.add_argument("spec", type=Path)
            sub.add_argument("--register", action="store_true")
        if name == "jy-export":
            group = sub.add_mutually_exclusive_group(required=True)
            group.add_argument("--output", type=Path)
            group.add_argument("--verify", type=Path)
            sub.add_argument("--manual-confirmation")
            sub.add_argument("--subtitle-review", type=Path, help="核对可疑时点后的本版成片逐点复核记录，仅 --verify")
            sub.add_argument("--catalog-revision")
            sub.add_argument("--studio-workspace", type=Path)
            sub.add_argument("--backend", choices=("auto","desktop","studio"), default="auto")
            sub.add_argument("--width", type=int, default=1080)
            sub.add_argument("--height", type=int, default=1920)
            sub.add_argument("--fps", type=float, default=30)
            sub.add_argument("--target-lufs", type=float, default=-13, help="与本条经确认的粗剪响度一致，默认 -13")
        if name in ("select", "route", "revise", "style", "jy-approve"):
            sub.add_argument("--reply", required=True)
    return parser, parser.parse_args()


def process(folder, args):
    action = args.action
    if action in ("show", "select"):
        plan = read(folder / "plan.json")
        episodes = validate(plan)
        if action == "select":
            select(folder, plan, args)
            return
        print(f'本次建议剪 {len(episodes)} 条')
        for item in episodes:
            print(f'{item["id"]}　{item["topic"]}　约 {item["seconds"]} 秒')
            print(f'开头「{item["opening"]}」　{item["structure"]}')
            print(MODES[item["edit_mode"]], item["reason"])
            for row in item["segments"]:
                print(f'  {Path(row["source"]).name}　{row["start"]}–{row["end"]} 秒')
        if not episodes:
            print("没有足够内容独立成片，说明缺口后停在分析阶段")
        return
    chosen = current(folder)
    if action == "route":
        return set_routes(folder, chosen, args)
    for entry in chosen:
        if action != "status" and args.id != entry["id"]:
            continue
        project = gate.ROOT / "projects" / f'{folder.name}-{entry["id"]}'
        if action == "status":
            try:
                item = routed(folder, entry)
                print(item["id"], item["topic"], ROUTES.get(item.get("route"), ""),
                      status(project, item), project.name, sep="　")
            except (OSError, ValueError, TypeError, KeyError, SystemExit) as exc:
                print(entry["id"], "本条需核对", exc)
            continue
        item = routed(folder, entry)
        if not item.get("route"):
            raise ValueError("请先询问并登记剪辑方式 A 剪映草稿仿写 / B Remotion 包装")
        if action != "revise" and inputs(item) != item["inputs"]:
            raise ValueError("原片已变，核对后给受影响条目更新计划")
        if action == "bind":
            return bind(project, item)
        if project.is_symlink() or read(project / "_gate/episode.json") != item:
            raise ValueError("工程与已确认的选片或路线不符")
        if action == "style":
            choice("style", args.style, args.reply, [item["id"]])
        if item["route"] == "jianying":
            import draft_flow
            return draft_flow.process(project, item, args)
        if action == "revise":
            return revise(project, item, args.stage, args.reply)
        if action == "style":
            import style
            return style.choose(project, args.style, args.reply)
        raise ValueError("本条采用 Remotion，不能写入剪映步骤")
    if action != "status":
        raise ValueError(f"编号 {args.id} 没在本次选择里")


def main():
    parser, args = parse()
    folder = args.folder.resolve()
    try:
        if not re.fullmatch(r"[\w-]{1,60}", folder.name) or folder.name in {".", ".."}:
            raise ValueError("批次目录名用文字、数字、下划线或短横线，不超过 60 字")
        lock = os.open(folder, os.O_RDONLY)
        try:
            # 同批短操作串行。不同条目的渲染或导出只锁本条，允许并行。
            if args.action in ("jy-lines", "jy-pack", "jy-export", "jy-review", "jy-approve", "revise", "style"):
                if not re.fullmatch(r"[0-9]{1,6}", args.id):
                    raise ValueError("请使用计划中给出的编号")
                with (folder / f".{args.id}.lock").open("a") as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    process(folder, args)
            else:
                fcntl.flock(lock, fcntl.LOCK_EX)
                process(folder, args)
        finally:
            os.close(lock)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"批次未完成：{exc}\n")


if __name__ == "__main__":
    main()
