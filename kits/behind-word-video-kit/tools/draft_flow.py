"""剪映独立成片。先锁定用户实际看到的版本，再加包装、验收和导出。"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime

import gate
import opening_style
import visual_review

JY = gate.ROOT / "skills/jianying-draft/scripts"
VISUAL = gate.ROOT / "skills/live-clip/scripts/jy_visual.py"
sys.path[:0] = [str(JY), str(VISUAL.parent)]


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_state(path, data):
    if path.exists():
        history = path.parent / "history" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        history.mkdir(parents=True)
        (history / path.name).write_bytes(path.read_bytes())
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def version(draft):
    result = gate.run([sys.executable, JY/"jy_export.py", draft, "--snapshot"], timeout=600)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or "读不到这份剪映草稿")
    snapshot = json.loads(result.stdout)
    missing = [Path(k).name for k, row in snapshot["media"].items()
               if row.get("file") is False and Path(k).suffix.lower() in {
                   ".mp4",".mov",".m4v",".mkv",".hevc",".webm",".aac",".mp3",".wav",".m4a",".aiff",
                   ".png",".jpg",".jpeg",".webp",".heic",".gif",".ttf",".otf",".ttc"}]
    if missing:
        raise ValueError("存在缺失素材或字体，请在剪映核对并重新链接后复查：" + "、".join(missing[:4]))
    return snapshot["sha256"]


def inspect(draft, item, base=None):
    import jy, jy_audio
    path, info = jy.load(str(draft))
    timefile = draft / "Timelines/project.json"
    if timefile.is_file():
        live = [t for t in read(timefile)["timelines"] if not t.get("is_marked_delete")]
        if len(live) != 1:
            raise ValueError("请使用该条实际保存的独立草稿，不能默认取合集第一条")
        target = draft / "Timelines" / live[0]["id"] / path.name
        if target.exists():
            _, timeline = jy.load(str(target))
            if any(info.get(k) != timeline.get(k) for k in ("tracks", "materials", "duration")):
                raise ValueError("根草稿与实际时间线不同步，先在剪映另存当前条目并重开检查")
    if not info.get("duration", 0) > 0:
        raise ValueError("空草稿")
    if base:
        ids = base["track_ids"]
        by_id = {t["id"]: t for t in info["tracks"]}
        if not all(k in by_id for k in ids):
            raise ValueError("原轨道已替换，请核对最新版本和字幕轨后再确认内容")
        info = dict(info, tracks=[by_id[k] for k in ids])
    main = next((t for t in info["tracks"] if t["type"] == "video" and t["segments"]), None)
    if not main:
        raise ValueError("草稿没有画面")
    # 文字轨可能混有标题。只在基本字幕的连续文字中查开头，检查画面原片与区间。
    lines = jy.text_segments(info)
    if not lines or not any(line[2] for line in lines):
        raise ValueError("未找到基础字幕，先完成粗剪并通读校对")
    opening = gate.norm(item["opening"])
    groups = {}
    for start, end, text, idx in lines:
        if end > start:
            groups.setdefault(idx, []).append((start, gate.norm(text)))
    candidates = [*groups.values(), sorted([line for group in groups.values() for line in group])]
    if not any(rows and rows[0][0] <= 3e6 and "".join(row[1] for row in rows).startswith(opening)
               for rows in candidates):
        raise ValueError("草稿前几秒字幕与确认的开头不符。核对字幕轨、原话或重新确认本条计划")
    expected = [(Path(seg["source"]).resolve(), seg["start"], seg["end"]) for seg in item["segments"]]
    media = jy.material_index(info)
    cursor, last_end = -1, None
    spans = []
    def interval(row):
        # 剪映会省略等于 0 的 start，保持等价区间一致，其他时间一微秒也不能擅自改动。
        return None if not row else (int(row.get("start", 0)), int(row["duration"]))
    for seg in sorted(main["segments"], key=lambda s: s["target_timerange"].get("start", 0)):
        m = media[seg["material_id"]][1]
        source = jy_audio.real_path(m.get("path", ""), draft)
        if not source or not seg.get("source_timerange"):
            raise ValueError("主轨含未展开的复合片段，先核对真实原片与内容再继续")
        span = seg["source_timerange"]
        a = span.get("start", 0)/1e6
        b = a+span["duration"]/1e6
        path = Path(source).resolve(strict=True)
        hit = next((i for i, (p, start, end) in enumerate(expected)
                    if i in (cursor, cursor+1) and p == path and start-0.1 <= a < b <= end+0.1
                    and (i != cursor or a >= last_end - .002)), None)
        if hit is None:
            raise ValueError(f"主画面与确认的来源或顺序不同：{path.name} {a:g}–{b:g}。核对用户实际修改和最新计划")
        cursor, last_end = hit, b
        spans.append((str(path), interval(span), interval(seg["target_timerange"]), float(seg.get("speed", 1))))
    if cursor != len(expected)-1:
        raise ValueError("计划中的原片段落缺失，请重新核对内容")
    tracks = [t["id"] for t in info["tracks"]]
    sound = [(media[seg["material_id"]][1].get("path"), interval(seg.get("source_timerange")), interval(seg["target_timerange"]))
             for tr in info["tracks"] if tr["type"] == "audio" for seg in tr["segments"]]
    signature = json.dumps([spans, lines, sound], sort_keys=True).encode()
    return {"duration_us": info["duration"], "text_segments": len(lines), "track_ids": tracks,
            "content": hashlib.sha256(signature).hexdigest()}


def assert_live(state, stage):
    record = state.get(stage)
    if not record:
        raise ValueError("先给本条当前版做可播放检查，再登记用户确认")
    draft = Path(record["draft"])
    if version(draft) != record["version"]:
        raise ValueError("草稿或关联时间线已有新改动，请重新检查最新版并提交验收")
    return draft


def approve(reply, item, stage):
    if not gate.approved_reply(reply, stage, item["id"]):
        raise ValueError("请只登记本条本次明确通过的用户原话，有修改先处理")


def style_ok(state):
    assert_live(state, "cut")
    if not state["cut"].get("reply"):
        raise ValueError("请等用户确认这条粗剪，之后才能选包装")


def require_notes(notes, stage):
    text = notes.read_text(encoding="utf-8-sig").strip()
    keys = ("开头", "字幕", "声音", "切口", "播放") if stage == "cut" else ("首轮", "复查", "字幕", "声音", "画面", "播放")
    outcome = re.sub(r"(?m)^首轮\s+\d+(?:\.\d+)?s\s*\|.*$", "", text) if stage == "package" else text
    # 保留首轮发现及修复说明，只拦明确未做的检查和仍未解决的故障。
    unresolved = re.compile(
        r"(?:未|待|没|跳过|不曾|没有|无法|不能|稍后|未能|未做|仍需|需要)[^，,。；;\n]{0,3}"
        r"(?:听|查|播放|看|审片|复核|确认|完成|核对|校对|验证|通过)"
        r"|不通过|(?<![无不])需返工|待处理|未解决|待修|仅有预览|(?<!没)有(?:错|问题|杂音|爆音|黑屏)"
        r"|(?:字幕|中英|口型|音画)(?:仍然?|还)?(?:没对齐|未对齐|不同步|错位|缺失|被挡)"
        r"|(?:声音|人声|音量)(?:仍然?|还)?(?:太小|过小|听不清|缺失)|(?:画面|开头|结尾)(?:仍然?|还)?黑屏"
        r"|(?:切口|声音|音频)(?:仍然?|还)?(?:爆音|吞字|断音)|音乐盖住?人声")
    faults = [m for m in unresolved.finditer(outcome) if not re.match(
        r"[，,\s]*(?:现已|已|已经)(?:解决|修复|修正|改正|纠正|改好|调整好|处理完|对齐|恢复正常)", outcome[m.end():])]
    if any(k not in text for k in keys) or gate.PLACEHOLDER.search(text) or faults:
        raise ValueError("请先实际查看并记录：" + "、".join(keys))
    return text


def verify_languages(draft, report, expected=None, notes=None):
    import jy, jy_bilingual
    record = report.get("bilingual")
    if not record:
        raise ValueError("当前精剪缺少双语字幕记录。保留旧稿，从核准的中文逐句配英文并复核双语版")
    _, info = jy.load(str(draft))
    verification = jy_bilingual.verify(info, record, expected=expected)
    if notes is not None:
        if not re.search(r"双语|中英|英文", notes):
            raise ValueError("精剪记录还需写明中英文对应、同步与可读性")
        # 中文微调可能无需更换英文，但不能默认译文仍然合用。
        kept = set(verification["changed_zh"]) - set(verification["changed_en"])
        seen = {int(i) for i in re.findall(r"(?m)^译文复核[ \t]+(\d+)[ \t]*\|[ \t]*\S[^\n]{4,}$", notes)}
        if kept - seen:
            indexes = "、".join(map(str, sorted(kept - seen)))
            raise ValueError(f"第 {indexes} 条中文已改，英文沿用了原译。请更新译文，或逐句写明「译文复核 序号 | 保留原译的具体依据」")
    return verification


def planned_visuals(writer, spec):
    primary = "keywords" if spec["style"] == gate.BEHIND_STYLE else "scenes"
    timed = []
    for key, role in ((primary, spec["style"]), ("visuals", "foreground")):
        for row in spec.get(key, []):
            a, b = writer.interval(row)
            entry = dict(role=role, at=a, to=b)
            if role == gate.PIP_STYLE and row.get("kind") == "motion":
                writer.motion_plan(row)
                entry["kind"] = "motion"
            timed.append(entry)
    return timed


def check_delivery(timed, visuals):
    def keys(rows):
        return sorted((v["role"], v["at"], v["to"], v.get("kind") == "motion") for v in rows
                      if v["role"] in (*gate.STYLES, "foreground"))
    if keys(timed) != keys(visuals):
        raise ValueError("实际生成的包装镜头与分镜种类或起止时间不符，请核对漏镜和错位")


def current_motion(draft, report):
    if not any(v.get("kind") == "motion" for v in report.get("visuals", [])):
        return []
    import jy
    return visual_review.motion_windows(jy.load(str(draft))[1], report["visuals"])


def current_opening(draft, report):
    import jy
    from jy_visual import verify_opening
    return verify_opening(jy.load(str(draft))[1], draft, report.get("opening"))


def reviewed_opening(record):
    checks = record.get("checks", {})
    title = checks.get("opening") or {}
    seen = {row["stage"] for row in checks.get("visual_checks", [])
            if title.get("en") and row.get("hand") == title["en"]}
    return title if seen == {"首轮", "复查"} else None


def package(project, state, args):
    style_ok(state)
    if not state.get("style"):
        raise ValueError("请先让用户选本条包装风格")
    if state.get("package") or state.get("built"):
        raise ValueError("已有精剪版。修改请先登记 revise 并核对已有手改")
    prior = state.get("previous")
    if prior and (prior.get("protected") or version(Path(prior["draft"])) != prior["generated"]):
        raise ValueError("精剪已有手动保存，请从最新稿另存并局部修改后 jy-review。不能用旧粗剪整条重做")
    before = gate.sha256(args.spec)
    spec = read(args.spec)
    if not isinstance(spec, dict):
        raise ValueError("包装方案需要包含 source、output、style、references、beats 和双语字幕")
    if not isinstance(spec.get("bilingual"), list) or not spec["bilingual"]:
        raise ValueError("请先用 jy-lines 读取核准版台词，由 AI 补齐 bilingual 的逐句英文译文")
    source = Path(state["cut"]["draft"])
    if (Path(spec["source"]).resolve() != source or spec.get("style") != state["style"]
            or not Path(spec["output"]).is_absolute()):
        raise ValueError("包装来源或风格不匹配。只能使用本条已确认的粗剪与选定风格，输出须为新草稿绝对路径")
    import jy
    _, info = jy.load(str(source))
    subtitles = [(a/1e6,b/1e6,t) for a,b,t,_ in jy.text_segments(info)]
    visual_review.design(spec, subtitles, info["duration"]/1e6)
    from jy_visual_title import opening_lines
    opening_lines(spec.get("title"))
    # 与生成端使用完全相同的台词锚点和 30 帧取整。创建草稿前先拦下空拍和抢标题。
    from jy_visual import VisualDraft
    with tempfile.TemporaryDirectory(dir=project) as scratch:
        writer = VisualDraft(spec, args.spec.resolve().parent, source, info, Path(scratch), Path(scratch))
        timed = planned_visuals(writer, spec)
        intro = writer.exact_time(min(float(spec["title"].get("end",3.3)),writer.TOTAL)) if spec.get("title") else 0
        visual_review.check_coverage(spec, timed, intro)
    out = Path(spec["output"])
    if out.exists() or out.is_symlink():
        raise ValueError("请另存新草稿，不覆盖任何旧版")
    cmd = [sys.executable, str(VISUAL), str(args.spec.resolve())]
    if args.register:
        cmd.append("--register")
    if before != gate.sha256(args.spec):
        raise ValueError("包装方案刚被修改，请按最新版复查后再生成")
    if subprocess.run(cmd).returncode:
        raise ValueError("包装未完成，请查上方原因；不切换路线或降级成普通字幕")
    style_ok(state)
    report = read(out / ".koubo-visual.json")
    if (before != gate.sha256(args.spec) or Path(report["source"]).resolve() != source
            or report["source_sha256"] != gate.sha256(Path(report["source_info"]))
            or report["draft_sha256"] != gate.sha256(out / "draft_info.json")
            or not report["new_tracks"] or report["style"] != state["style"]):
        raise ValueError("包装报告与已审版本不符，保留新稿但不沿用")
    check_delivery(timed, report["visuals"])
    visual_review.check_coverage(spec, report["visuals"], intro)
    current_motion(out, report)
    verify_languages(out, report, expected=spec["bilingual"])
    opening = current_opening(out, report)
    print(f"片头可在 {opening['sample']:.2f}s 左右检查。两轮都截整幅竖画面，写下手写英文实字及与人脸的位置关系")
    return {"draft": str(out.resolve()), "generated": version(out), "report": gate.sha256(out / ".koubo-visual.json"),
            "spec": before, "source": state["cut"]["version"]}


def status(project, item):
    f = project / "_gate/jianying.json"
    if not f.exists():
        return "待生成并检查剪映粗剪"
    state = read(f)
    if state["episode"] != gate.sha256(project / "_gate/episode.json"):
        return "选片有变，请核对"
    if state.get("request"):
        return "待修改 " + state["request"]["reply"]
    for stage, label in (("cut","粗剪"), ("package","精剪")):
        if not state.get(stage):
            if stage == "package" and state.get("built"):
                return "分镜已核对，草稿已生成，待剪映实看两轮"
            return "待检查" + label
        draft = assert_live(state, stage)
        if stage == "package" and not state[stage].get("checks", {}).get("bilingual"):
            return "历史精剪未核对双语字幕，请保留原稿，复核双语版后重新验收"
        if stage == "package" and not reviewed_opening(state[stage]):
            old = state.get("export")
            if (old and state[stage].get("reply") and Path(old["path"]).exists()
                    and gate.sha256(Path(old["path"])) == old["sha256"]):
                return f'历史高清成片 {old["path"]}。原验收保留，未按本版核对片头。续做请另存复查'
            return "历史精剪未核对当前片头。保留旧工程，按最新版另存核对后再交付"
        if not state[stage].get("reply"):
            return f"等待用户确认{label} {draft.name}"
        if stage == "cut" and not state.get("style"):
            return "粗剪已通过，等待选择包装风格"
    if not state.get("export"):
        return "精剪已通过，待高清导出和复核"
    exported = state["export"]
    if gate.sha256(Path(exported["path"])) != exported["sha256"]:
        return "成片已变，待重新核对"
    return f'可编辑草稿 {draft}　高清成片 {exported["path"]}'


def process(project, item, args):
    f = project / "_gate/jianying.json"
    episode = gate.sha256(project / "_gate/episode.json")
    state = read(f) if f.exists() else {"episode": episode}
    if state["episode"] != episode:
        raise ValueError("工程与已审计划不一致")
    action = args.action
    if state.get("request", {}).get("stage") == "plan":
        raise ValueError("本条改计划，请保留旧工程并登记新批次")
    if action == "revise":
        if not args.reply.strip():
            raise ValueError("请记录修改意见")
        if args.stage in ("plan", "cut"):
            earlier = state.get("built") or state.get("previous")
            baseline = state.get("base") or state.get("cut", {}).get("checks")
            state = {"episode": episode, "base": baseline}
            if earlier:
                state["previous"] = earlier
        else:
            state["previous"] = state.get("built") or state.get("previous")
            for key in ("built","package","export"):
                state.pop(key, None)
        state["request"] = {"stage":args.stage, "reply":args.reply}
    elif action == "jy-lines":
        import jy, jy_bilingual
        style_ok(state)
        draft = Path(state["cut"]["draft"])
        _, info = jy.load(str(draft))
        rows = jy_bilingual.rows(info)
        assert_live(state, "cut")
        print(json.dumps({"bilingual": rows}, ensure_ascii=False, indent=2))
        return
    elif action == "jy-review":
        draft = args.draft.resolve(strict=True)
        if not draft.is_dir():
            raise ValueError("需要独立的剪映草稿目录")
        before = version(draft)
        notes = require_notes(args.notes, args.stage)
        report = draft / ".koubo-visual.json"
        built = state.get("built") or state.get("previous")
        base = state.get("base") or state.get("cut", {}).get("checks")
        if args.stage == "cut":
            if report.exists():
                if not built or not base or gate.sha256(report) != built["report"]:
                    raise ValueError("已包装草稿仅能从本条同版精剪回审内容")
                # 继续用手调后的完整版本，回审时只校对原有口播轨和基础字幕。
                meta = inspect(draft, item, base)
                built = dict(built, draft=str(draft), protected=True, source=before)
                state = {"episode": episode, "previous": built, "resume": read(report)["style"]}
            else:
                if built and (built.get("protected") or version(Path(built["draft"])) != built["generated"]):
                    raise ValueError("精剪有手改，请用包含改动的最新精剪稿回审内容，不能回退到旧粗剪")
                state = {"episode": episode}
                meta = inspect(draft, item)
        else:
            cut = state.get("cut", {})
            if (state.get("resume") and built and cut.get("reply") and cut.get("draft") == str(draft)
                    and built["source"] == cut["version"] and before != cut["version"]
                    and gate.sha256(report) == built["report"]):
                if inspect(draft, item, cut["checks"])["content"] != cut["checks"]["content"]:
                    raise ValueError("当前版本内容有调整，请重新提交粗剪检查")
                cut["version"] = built["source"] = before
            style_ok(state)
            if not built or built["source"] != state["cut"]["version"]:
                raise ValueError("缺少本条正式分镜核对记录。单独生成的草稿仅供技术检查，请保留该稿，按最新确认内容另走 jy-pack")
            detail = read(report)
            if gate.sha256(report) != built["report"] or detail["style"] != state["style"]:
                raise ValueError("精剪不是本条原稿或有版本冲突，请确认实际另存的同源稿")
            meta = inspect(draft, item, state["cut"]["checks"])
            if meta["content"] != state["cut"]["checks"]["content"]:
                raise ValueError("口播或基础字幕有改动。先 revise --stage cut，用当前精剪稿 jy-review cut 重新确认内容")
            meta["bilingual"] = verify_languages(draft, detail, notes=notes)
            meta["opening"] = current_opening(draft, detail)
            meta["visual_checks"] = visual_review.evidence(notes, before, meta["duration_us"]/1e6,
                                                         state["style"], args.notes, current_motion(draft, detail),
                                                         opening=meta["opening"])
            state["built"] = dict(built, draft=str(draft),
                protected=bool(built.get("protected") or str(draft) != built["draft"] or before != built["generated"]))
            state.pop("previous", None)
        if before != version(draft):
            raise ValueError("审片时草稿又被保存，请读取新版本后复查")
        state[args.stage] = {"draft": str(draft), "version": before, "checks": meta, "notes": notes}
        state.pop("request", None)
        state.pop("export", None)
        print("本次预览版本", before[:12], "请停下并让用户检查")
    elif action == "jy-approve":
        if args.stage == "package":
            style_ok(state)
        assert_live(state, args.stage)
        if args.stage == "package" and not state["package"]["checks"].get("bilingual"):
            raise ValueError("请先复核并登记本条中英文双语精剪")
        if args.stage == "package" and not reviewed_opening(state["package"]):
            raise ValueError("当前片头还没经过两轮实看，请重新交精剪检查")
        if state[args.stage].get("reply"):
            raise ValueError("本次验收已登记，不重复写入")
        approve(args.reply.strip(), item, args.stage)
        state[args.stage]["reply"] = args.reply.strip()
    elif action == "style":
        style_ok(state)
        if state.get("built") or state.get("package"):
            raise ValueError("要换风格请先登记精剪返修，保留原版本")
        if state.get("resume") and state["resume"] != args.style:
            raise ValueError("此稿保留了用户手调包装。换风格前须先核对用户要保留的图层，另存独立新稿")
        state.update(style=args.style, style_reply=args.reply.strip())
    elif action == "jy-pack":
        state["built"] = package(project, state, args)
        state.pop("previous", None)
        state.pop("request", None)
    elif action == "jy-export":
        style_ok(state)
        draft = assert_live(state, "package")
        if not state["package"].get("reply"):
            raise ValueError("等待本条用户验收满意再导出")
        report = draft / ".koubo-visual.json"
        if (not state["package"]["checks"].get("bilingual") or
                gate.sha256(report) != state["built"]["report"]):
            raise ValueError("请重新核对精剪双语字幕与已验收的版本")
        detail = read(report)
        verify_languages(draft, detail, notes=state["package"]["notes"])
        opening = current_opening(draft, detail)
        if opening != reviewed_opening(state["package"]):
            raise ValueError("片头缺两轮复查或已改动，按当前草稿重新检查、验收")
        file = (args.output or args.verify).expanduser().resolve()
        if not -70 < args.target_lufs < 0:
            raise ValueError("请提供已确认的有效目标响度")
        if args.output and file.exists():
            raise ValueError("请使用新的输出文件名，保留已有文件")
        if args.verify and (not file.is_file() or file.stat().st_mtime_ns <= f.stat().st_mtime_ns):
            raise ValueError("核验需使用精剪确认后从当前草稿实际导出的新文件")
        command = [sys.executable, JY/"jy_export.py", draft, "--expected-sha256", state["package"]["version"],
                   "--output" if args.output else "--verify", file]
        if min(args.width, args.height) < 1080:
            raise ValueError("高清成片短边至少 1080 像素，不能使用代理预览")
        for name in ("manual_confirmation","backend","catalog_revision","studio_workspace","width","height","fps"):
            value = getattr(args, name)
            if value is not None:
                command.extend(["--"+name.replace("_","-"), str(value)])
        # 自动导出后只因抽查可疑而暂停时，保留原始收据。复查不冒充用户亲自导出。
        pending = project / "_gate" / "jy-screening.json"
        prior = read(pending) if args.verify and pending.is_file() else {}
        if (prior and prior["approval"] == gate.sha256(f) and prior["receipt"]["output"] == str(file)
                and prior["receipt"]["verification"]["file_sha256"] == gate.sha256(file)
                and prior["settings"] == [args.width,args.height,args.fps]):
            receipt = prior["receipt"]
        else:
            result = subprocess.run(command, stdout=subprocess.PIPE, text=True)
            if result.returncode or not file.is_file() or not file.stat().st_size:
                raise ValueError("高清导出或复核未通过，仍为待交付")
            receipt = json.loads(result.stdout)
        assert_live(state, "package")
        checksum = gate.sha256(file)
        if (not receipt.get("ok") or receipt["draft"]["sha256"] != state["package"]["version"]
                or receipt["verification"]["file_sha256"] != checksum
                or Path(receipt["output"]).resolve() != file):
            raise ValueError("导出记录、草稿或成片不匹配，暂不交付")
        if args.output:
            write_state(pending, {"approval":gate.sha256(f), "receipt":receipt,
                                  "settings":[args.width,args.height,args.fps]})
        lufs, peak = gate.measure_loudness(file)
        if (lufs is None or peak is None or not abs(lufs - args.target_lufs) <= 1.0 or not peak <= gate.PEAK_MAX):
            raise ValueError(f"成片响度 {lufs} LUFS，峰值 {peak} dB，目标 {args.target_lufs} LUFS。"
                             "核实声道、人声和配乐。若沿用用户已确认的特殊响度，按原目标 --target-lufs 复核；如改动声音需重新试听确认。")
        receipt["verification"].update(lufs=lufs, true_peak_db=peak)
        import subtitle_probe
        captions = subtitle_probe.inspect(file, draft, state["cut"]["checks"]["track_ids"])
        at = round(opening["sample"], 3)
        if not opening_style.visible_ink(file, second=at, box=opening["en_box"]):
            captions["warning"] = "，".join(filter(None,[captions["warning"], "请逐帧核对片头金色手写英文是否被挡或丢失"]))
            captions["suspect"] = sorted(set(captions["suspect"] + [at]))
            captions["opening_suspect"] = at
        if captions["warning"]:
            positions = [str(t) for t in captions["suspect"]]
            message = f'{captions["warning"]}。抽检时点（秒）{", ".join(positions) or "全片"}。成片 {checksum[:12]}'
            if not args.verify or not args.subtitle_review:
                raise ValueError(message + "。已保留视频，逐处复看。如确认是误报，用 --verify 和 --subtitle-review 复核，无需重导")
            note = args.subtitle_review.read_text(encoding="utf-8-sig")
            if "opening_suspect" in captions and not any(line.startswith(f"{at}s |")
                    and opening_style.observed(line, opening["en"]) for line in note.splitlines()):
                raise ValueError("成片片头可疑。请先看该帧，确为误报才在对应行写手写实字和实际位置")
            if (checksum[:12] not in note or gate.PLACEHOLDER.search(note) or
                    not all(any(line.startswith((t+"s" if t!="全片" else t)+" |") and len(gate.norm(line.split("|",1)[1]))>=5
                                for line in note.splitlines()) for t in (positions or ["全片"])) or
                    opening_style.reported_problem(note)):
                raise ValueError(message + "。记录本次视频指纹前 12 位、每个时点和实际可见文字及位置")
            captions["manual"] = note
        if gate.sha256(file) != checksum:
            raise ValueError("审片过程中视频已改变，需核对新版本")
        assert_live(state, "package")
        state["export"] = {"path":str(file), "sha256":checksum, "receipt": receipt, "subtitles": captions}
    else:
        raise ValueError("未知剪映操作")
    write_state(f, state)
    print(item["id"], status(project, item))
