#!/usr/bin/env python3
"""阶段闸门：每个阶段用脚本核对真实证据，通过后写 _gate/<stage>.json。

用法:
  python3 tools/style.py choose <工程> behind-word|pip-board --reply <原话>   # 通过 preview 再选风格
  python3 tools/gate.py receipt <工程> plan|cut|package [--case <案例目录名>]   # 出阅读抽查，package 必须选案例
  python3 tools/gate.py <工程> plan|cut|preview|package|accept
  python3 tools/gate.py round <工程> begin [--final]                          # 开一轮审片，生成带视觉码的联系表
  python3 tools/gate.py round <工程> commit                                   # 提交本轮问题或复查记录
  python3 tools/gate.py <工程> export --mp4 <成片.mp4>                         # 多条用 --mp4 c1=a.mp4 --mp4 c2=b.mp4
  python3 tools/gate.py report <工程>                                         # 生成逐条验收记录

退出码: 0 全部通过；1 有检查失败；2 用法错误。
片头复核用已有的 numpy、Pillow 和 ffmpeg，字体和音画偏移分别调用 fontTools、fix_av_sync.measure。
不要为了通过而修改本文件、_gate/*.json 或任何证据。

节奏阈值的标定（2026-11-21，5 个 cases 用占位口播渲染包装层，2fps、取 y110–740、跳过开头标题 7.5s）：
  案例        有包装占比  最长静止   亮像素≥50% 的帧占比
  01 创业      0.682      7.0s      0.070
  02 不选      0.639      7.0s      0.031
  03 痛苦      0.679      18.0s     0.089
  04 专注      0.638      18.0s     0.000
  05 面试      0.670      12.5s     0.105
  取值：有包装 ≥0.50；过满帧占比 ≤0.15；帧差 <0.10 算静止。
  静止时长不再是硬门槛（负责人 2026-11-22：看情况）。软阈值 BEHIND_STATIC_SOFT = 8s：案例 01、02 实测 7.0s 在阈值内，
  03、04、05（12.5–18s）超过。超过的每一段要在 review.md 的「## 静止段」写明这个时间段为什么该停住，闸门只报警告。
相似度标定：5 个案例两两 5-gram Jaccard 最高 0.133，被包含率最高 0.407（模板与样片对案例）。取 Jaccard ≥0.30 或被包含率 ≥0.60 判近似抄袭。

新工程的 plan、cut、preview 独立于风格。包装只接收本次 preview 通过后登记的选择；旧工程保留原来的封印方式。

高级口播包装节奏标定（2026-11-22，cases/pip-board 5 个案例，口播换纯色占位，2fps，取 y660–1400，跳过开头 7.5s）：
  案例        版式   最长静止   亮像素≥1% 的帧占比   亮像素≥50% 的帧占比
  01 顺风局   圆窗   6.0s      0.608               0.000
  02 挣钱     圆窗   5.5s      0.376               0.000
  03 不接广告 圆窗   3.0s      0.535               0.000
  04 百度     演讲   31.5s     0.403               0.000
  05 FDE      演讲   11.0s     0.435               0.000
  取值：帧差 <0.25 算静止（颗粒噪声 p10 为 0.07–0.09）；有包装 ≥0.30；过满 ≤0.10。
  静止软阈值：圆窗版 PIP_STATIC_SOFT_BOARD = 7s（三个圆窗案例最长 6.0s），演讲版 PIP_STATIC_SOFT_SPEECH = 12s（案例 05 为 11.0s，案例 04 的 31.5s 要写理由）。
  超过软阈值不判失败，但每一段都要在 review.md 的「## 静止段」写理由。全屏演讲补测头顶动效，低于 30% 时可排除有充分理由的长停顿复核。
  单段圆窗上限 19s（案例最长 18.8s）。两两 5-gram Jaccard 最高 0.095、被包含率最高 0.384，沿用同一相似度阈值。
"""
try: import kit_python  # noqa: E701,F401  没进 .venv 时自动转过去，见 tools/kit_python.py
except ImportError: pass  # noqa: E701
import argparse
import ast
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import sys
import unicodedata
from collections import Counter
from difflib import SequenceMatcher
from datetime import datetime, timezone
from pathlib import Path
from subtitle_text import subtitle_english
import opening_style
from opening_style import require_chinese, require_english

STAGES = ["plan", "cut", "preview", "package", "accept", "export"]
ROOT = Path(__file__).resolve().parents[1]
GATE_FILE = Path(__file__).resolve()
AV_SYNC = ROOT / "skills/behind-word-viz/scripts/fix_av_sync.py"
MATTE_QA = ROOT / "skills/behind-word-viz/scripts/matte_qa.py"
TEMPLATE_C1 = ROOT / "skills/behind-word-viz/assets/template/src/C1.tsx"

FPS = 30
SAMPLES_PER_FRAME = 1600
LUFS_MIN, LUFS_MAX = -14.0, -12.0
PEAK_MAX = -0.1
QA_TEXT_RATIO_MIN = 0.90
QA_LUFS_TOLERANCE = 0.5
AV_OFFSET_MAX = 0.010
MAX_SUB_WIDTH = 11
BEHIND_MIN, BEHIND_MAX = 3, 7
OPENING_MATCH_CHARS = 6
SHEET_W, SHEET_H = 2916, 2304
SHEET_FRAMES = 36
SHEET_MIN_CONTRAST = 30
REVIEW_MIN_CHARS = 10
RECEIPT_LINES = 3
RECEIPT_MIN_RATIO = 0.85
RECEIPT_MIN_CHARS = 8
RECEIPT_DOCS = {
    "plan": ["skills/hook-opening/SKILL.md", "skills/hook-opening/references/hook-patterns.md",
             "skills/live-clip/references/selection.md"],
    "cut": ["skills/live-clip/references/editing-rules.md"],
    "package": ["skills/behind-word-viz/SKILL.md", "skills/behind-word-viz/references/style-rules.md",
                "skills/behind-word-viz/references/user-prefs.md", "skills/behind-word-viz/references/components.md"],
}
BEAT_SECONDS = 15
BEAT_MIN = 1  # 短片可由一个完整的动作讲清，长片沿用原有的时长要求。
ANSWER_MIN_CHARS = 6
TITLE_SECONDS = 7.5
RHYTHM_FPS = 2
RHYTHM_W, RHYTHM_H = 64, 36
INK_LEVEL = 40
PRESENT_INK = 0.01
PRESENT_MIN = 0.50
CROWD_INK = 0.50
CROWD_MAX = 0.15
STATIC_DIFF = 0.10
BEHIND_STATIC_SOFT = 8.0
HOLD_RANGE_TOLERANCE = 0.5
HOLD_REASON_MIN = 12
HOLD_QUOTE_MIN = 4
HOLD_OWN_MIN = 6
SIM_JACCARD = 0.30
SIM_CONTAIN = 0.60
SHINGLE = 5
MIN_ROUNDS = 2
BEHIND_STYLE, PIP_STYLE = "behind-word", "pip-board"
STYLES = (BEHIND_STYLE, PIP_STYLE)
STYLE_FILE = "_gate/style.json"
PIP_PACK = ROOT / "skills/pip-board-viz"
PIP_CASES = ROOT / "cases/pip-board"
PIP_TEMPLATE = PIP_PACK / "assets/template"
PIP_CHECK_INPUT = PIP_PACK / "scripts/check_input.py"
PIP_FONT_CHECK = PIP_PACK / "scripts/font_check.py"
PIP_RECEIPT_DOCS = ["skills/pip-board-viz/SKILL.md", "skills/pip-board-viz/references/style-rules.md", "skills/pip-board-viz/references/user-prefs.md",
                    "skills/pip-board-viz/references/components.md", "skills/pip-board-viz/references/motifs.md"]
PIP_MODES = {"FULL", "PIP", "BACK"}
PIP_FACE_MIN = 2 / 3
PIP_RUN_MAX = 19.0
PIP_TP_MAX = -1.0
PIP_QA_STEP = 2.0
PIP_SHEET_CELLS = 12
PIP_SHEET_W, PIP_SHEET_H = 2592, 1536
PIP_RHYTHM_DIFF = 0.25
PIP_INK_LEVEL = 120
PIP_STATIC_SOFT_BOARD = 7.0
PIP_STATIC_SOFT_SPEECH = 12.0
PIP_PRESENT_MIN = 0.30
PIP_CROWD_MAX = 0.10
COMPARE_LABELS = ("版式", "字号", "密度", "动效", "画质", "字幕安全", "画面增量", "人物层次", "声画落点")
SCAFFOLD = {"Clip", "Appear", "Sfx", "AbsoluteFill", "Sequence", "Audio", "Bgm", "Scrim", "ARoll", "Shade", "Behind",
            "PersonFront", "Subtitles", "Title", "Img", "Video", "OffthreadVideo", "React"}
GENERIC = {"Pill", "Card", "Ticker", "Bubble", "Stamp", "FallAway", "People", "Count"}
DIGITS = ["01110 10001 10011 10101 11001 10001 01110", "00100 01100 00100 00100 00100 00100 01110",
          "01110 10001 00001 00110 01000 10000 11111", "11110 00001 00001 01110 00001 00001 11110",
          "00010 00110 01010 10010 11111 00010 00010", "11111 10000 11110 00001 00001 10001 01110",
          "00110 01000 10000 11110 10001 10001 01110", "11111 00001 00010 00100 01000 01000 01000",
          "01110 10001 10001 01110 10001 10001 01110", "01110 10001 10001 01111 00001 00010 01100"]
NO_LINE_START = set("的了着地得")
NUMERALS = set("零一二两三四五六七八九十百千万亿")
SENT = set("。？！?!")
COMMA = set("，,、；;：:")
GLOSSARY = ROOT / "skills/remotion-cut/glossary.tsv"
PROOF_WINDOW = 2.0
PROOF_SKIP_FINAL = {"删除", "藏字幕"}
HOLD_GENERIC = re.compile(r"节奏|需要|合适|没问题|没有问题|故意|特意|留白|保持|停留|停住|静止|不动|画面|这里|这段|这一段|此处|可以|应该|正确|就是|因为|所以|好看|稳定|合理|效果|更好|观众|符合|风格|设计|如此|这样|时间|比较|觉得|认为|我们|本片")

PLACEHOLDER = re.compile(r"TODO|FIXME|TBD|待补|待填|占位|示例|x{3,}|lorem", re.I)
# 保留数字和专名内部的符号，与圆窗 overlay.tsx 一致。
THIRD_PERSON = re.compile(r"(用户|使用者|user).{0,6}(已|确认|同意|confirmed|approved)", re.I)
AMBIGUOUS = re.compile(r"吗|么[？?]?$|是否|能否|可不可以|[?？]|没满意|没确认|没有通过|没同意|没有满意|待定|暂缓|全自动|full.?auto|别剪|不剪|不要|不想|不算|不太|不够|不怎么|还没|不确定|未通过|不同意|不认可|暂不|还得|先不|还需|重做|修改|调整|我.{0,3}调|再.{0,4}改|补漏|漏了|漏掉|重.{0,3}理|再.{0,3}看|重.{0,3}排|先等|等一下|再说|继续改|还要调|重调|要改|得改|改改|不希望|不需要|不准|不能|不导|不够|不算|没法|差一点|有问题|等会|先停|暂时别|不予|没过|未看|未听|先不|不接受|先看|再听|不完全|没看完|还差|重来|不想|部分通过", re.I)
NEGATIVE = re.compile(r"不行|不对|不确认|不通过|不可以|不满意|没通过|没看|没听|先别|别导|重剪|再改|还要改|自己改|自己调|需要改|需要调|改一下|重新梳理|有遗漏|等等")
APPROVAL = re.compile(r"通过|满意|确认|同意|可以|没问题|继续|定稿|就这样|很好|没意见|认可|开始包装|进入精剪|^好[的了]?$|^行$|^ok$|^a$|^全部过$|^过$|^a全通过$|^a全部满意$|^[0-9]+过$|^全过$|^都过$|^全部都过$|^都过了$|^可以了$", re.I)
AUTOMATION_ONLY = re.compile(r"(?:请|就|直接|这次|后面)*(?:全自动|fullauto)(?:执行|剪辑|剪|处理|做|就好)*")
NOT_REVIEWED = re.compile(r"还没看|没看完|先看看|我看看|待确认|等我看|稍后.{0,4}看")
STOCK = re.compile(r"你知道吗|你敢信|\d+\s*%\s*的人|今天教大家|今天给大家|一定要看到最后|建议收藏|大家好|不会还有人|震惊|绝了|炸裂|在这个.{0,12}的时代|让我们一起|不得不说")
TEMPLATE_LEFTOVERS = ("第一行标题", "第二行标题", "示例分镜", "示例时间点", "先想事", "再找人", "一次只出一个")
PLAN_FORMAT = (
    "plan.md 写 ## 内容地图 / ## 切片表（表头含 时间段、时长、核心观点）/ "
    "## 开头（第一句：「原话」，备选按需用 ### 分版，可写 兑现句：「原话」）/ ## 风险表（表格）。"
    "角度、观众动作、开头备选、发布文案按素材和需求选用。"
)


def norm(text):
    return re.sub(r"[^\w]|_", "", text).lower()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def pnpm_project(project):
    """只用本版本锁定的 pnpm 项目，不拿其他工程恰好同名的命令继续。"""
    project = Path(project)
    lock = project / "pnpm-lock.yaml"
    pinned = ROOT / "tools/pnpm-lock.yaml"
    installed = project / "node_modules/.pnpm/lock.yaml"
    return (lock.is_file() and not lock.is_symlink() and pinned.is_file()
            and installed.is_file() and sha256(installed) == sha256(pinned)
            and sha256(lock) == sha256(pinned)
            and (project / "node_modules/.modules.yaml").is_file()
            and not any((project / name).exists() for name in
                        ("package-lock.json", "node_modules/.package-lock.json", "yarn.lock", "bun.lock", "bun.lockb", "npm-shrinkwrap.json")))


def pnpm_hint(project):
    return (f"用 pnpm 共享仓准备依赖。普通终端用 python3 tools/render_helper.py --install-project '{project}'，"
            f"沙箱用 python3 tools/render_request.py install 'projects/{Path(project).name}'")


def mtime(path):
    return path.stat().st_mtime_ns


def run(cmd, timeout=1800, cwd=None):
    try:
        return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace", timeout=timeout, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired) as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def seal_of(stamp):
    body = {k: stamp.get(k) for k in ("stage", "gate_sha256", "prev", "files", "style")}
    if "outputs" in stamp:
        body["outputs"] = stamp["outputs"]
    if "opening_boxes" in stamp:
        body["opening_boxes"] = stamp["opening_boxes"]
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class Gate:
    def __init__(self, project, stage):
        self.project = project
        self.stage = stage
        self.dir = project / "_gate"
        self.failed = 0
        self.files = set()
        self.opening_boxes = {}
        self.failures = []
        self.warnings = []
        self.style = None
        self.cmd = f"python3 tools/gate.py {project} {stage}"

    def warn(self, label):
        print(f"⚠️ {label}")
        self.warnings.append(label)

    def check(self, ok, label, fix=""):
        ok = bool(ok)
        print(f"✅ {label}" if ok else f"❌ {label}")
        if not ok:
            self.failed += 1
            self.failures.append(label)
            if fix:
                print(f"   修复：{fix}")
        return ok

    def path(self, rel):
        return self.project / rel

    def need(self, rel, fix, track=True):
        p = self.path(rel)
        ok = self.check(p.is_file() and p.stat().st_size > 0, f"文件存在且非空：{rel}", fix)
        if ok and track:
            self.files.add(rel)
        return p if ok else None

    def load_json(self, rel, fix, track=True):
        p = self.need(rel, fix, track)
        if not p:
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            self.check(False, f"JSON 可解析：{rel}（{e}）", fix)
            return None

    def newer(self, a, b, fix):
        pa, pb = self.path(a), self.path(b)
        if not (pa.exists() and pb.exists()):
            return self.check(False, f"{a} 比 {b} 新", fix)
        return self.check(mtime(pa) > mtime(pb), f"{a} 比 {b} 新", fix)


def declared_style(project):
    """读 _gate/style.json：没声明返回 None，内容不对返回 "invalid"。"""
    path = project / STYLE_FILE
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get("style")
    except (ValueError, UnicodeDecodeError, AttributeError):
        return "invalid"
    return value if value in STYLES else "invalid"


def sealed_style(project):
    """plan 戳记里封印的风格；没有有效 plan 戳记时返回 None。"""
    path = project / "_gate/plan.json"
    try:
        stamp = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(stamp, dict) or stamp.get("seal") != seal_of(stamp):
        return None
    return stamp.get("style") if stamp.get("style") in STYLES else None


def read_record(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def deferred(project):
    return ((project / "_gate/neutral.json").exists()
            or read_record(project / "_gate/episode.json").get("route") == "remotion")


def style_reply(project, text):
    """每条只登记指向本条的选择原话，混合回复按原文分句保存。"""
    if (not isinstance(text, str) or not text or text.startswith("FULL_AUTO:") or any(pattern.search(text)
            for pattern in (AMBIGUOUS, NEGATIVE, THIRD_PERSON, PLACEHOLDER, NOT_REVIEWED))):
        return None
    text = scoped_reply(text)
    if re.search(r"[/／~～至到–—]|[0-9]\s*-\s*[0-9]", text):
        return None
    episode = read_record(project / "_gate/episode.json")
    numbers = reply_numbers(text)
    if numbers and (not str(episode.get("id", "")).isdigit() or int(episode["id"]) not in numbers):
        return None
    literal = re.sub(r"这次|本次|统一|全都|全部|都|这|按|用|选择|选|走|采用|我|想|要|就|请|做|给|第|个|条|号|和|及|方案|路线|方式|风格|吧|[0-9]+", "", norm(text))
    if re.fullmatch(r"a|a?(?:简单(?:口播包装|包装)?|behindword)", literal):
        return BEHIND_STYLE
    if re.fullmatch(r"b|b?(?:高级(?:口播包装|包装)?|pipboard)", literal):
        return PIP_STYLE
    return None


def project_style(project):
    if deferred(project):
        choice = read_record(project / STYLE_FILE)
        preview = read_record(project / "_gate/preview.json")
        style = choice.get("style")
        if (style not in STYLES or not preview or preview.get("seal") != seal_of(preview)
                or choice.get("preview_seal") != preview["seal"]
                or choice.get("preview_passed_at") != preview.get("passed_at")
                or not isinstance(choice.get("reply"), str)
                or style_reply(project, choice["reply"]) != style
                or (style == PIP_STYLE) != (project / "src/pipkit.tsx").is_file()):
            return None
        return style
    declared = declared_style(project)
    return sealed_style(project) or (declared if declared in STYLES else BEHIND_STYLE)


def check_packaging(g):
    g.style = project_style(g.project)
    if not g.check(g.style in STYLES, "已按本次通过的粗剪明确选择包装",
                   "确认粗剪后，用 tools/style.py choose 登记这条的简单或高级口播包装选择"):
        return False
    if deferred(g.project):
        g.files.add(STYLE_FILE)
    return True


def check_style(g):
    """新工程只登记路线，原有工程保留旧风格声明和验证逻辑。"""
    if deferred(g.project):
        g.style = None
        g.need("_gate/neutral.json", "从批次新建独立的 Remotion 粗剪工程")
        return
    declared = declared_style(g.project)
    is_pip = g.path("src/pipkit.tsx").is_file()
    fix = f"运行 python3 tools/gate.py style {g.project} pip-board（或 behind-word），声明后重过 plan"
    if declared == "invalid":
        g.check(False, f"{STYLE_FILE} 内容有效", fix)
        return
    if declared is None:
        g.check(not is_pip, "圆窗工程已声明风格", fix)
        g.style = BEHIND_STYLE
        return
    g.files.add(STYLE_FILE)
    g.style = declared
    g.check((declared == PIP_STYLE) == is_pip, f"风格声明 {declared} 与工程模板一致", fix)


def cmd_style(project, style):
    if deferred(project):
        print("新工程须先确认粗剪，再用 tools/style.py choose 登记包装选择")
        return 1
    before = declared_style(project)
    (project / "_gate").mkdir(exist_ok=True)
    (project / STYLE_FILE).write_text(json.dumps({"style": style}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"✅ 包装风格：{style}")
    if before != style and (project / "_gate/plan.json").is_file():
        print(f"⚠️ 风格变了，plan 戳记作废，要从 python3 tools/gate.py {project} plan 重新往下过")
    return 0


def package_assets(project):
    """验收绑定实际会播放的画面、声音和素材，包括后来新加的资源。"""
    return {str(p.relative_to(project)) for directory in ("src", "public")
            for p in (project / directory).rglob("*") if p.is_file() and p.name != ".DS_Store"}


def stamp_problem(project, stage, prev_seal):
    path = project / "_gate" / f"{stage}.json"
    if not path.is_file():
        return "还没有通过", None
    try:
        stamp = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        return "戳记已损坏", None
    if not isinstance(stamp, dict) or not isinstance(stamp.get("files"), dict) or stamp.get("stage") != stage:
        return "戳记内容不对", None
    if stamp.get("seal") != seal_of(stamp):
        return "戳记被改过（封印不符）", None
    if deferred(project):
        if stage in ("plan", "cut", "preview"):
            if stamp.get("style") is not None:
                return "粗剪阶段不能预设包装风格", None
        elif stamp.get("style") not in STYLES or stamp["style"] != project_style(project):
            return "包装选择与本次通过的粗剪不匹配，请核对风格", None
    elif stamp.get("style") not in STYLES or declared_style(project) not in (None, stamp["style"]):
        return "原有工程的风格和戳记不一致", None
    if stamp.get("gate_sha256") != sha256(GATE_FILE):
        return "检查工具版本变化，请保留原工程和确认记录，从受影响阶段按当前内容重查，勿改写旧凭证", None
    if stamp.get("prev") != prev_seal:
        return "上一阶段重新通过过，本阶段要重查", None
    if stage == "package" and package_assets(project) - stamp["files"].keys():
        return "包装新增了文件，请复查并重新给使用者看", None
    if stage == "package" and any(str(p.relative_to(project)) not in stamp["files"]
                                  for p in (project/"_gate/rounds").glob("round-*/round.json")):
        return "包装确认后又提交了审片记录。请按最新终审轮重新核对包装和确认版本", None
    for rel, digest in stamp["files"].items():
        p = project / rel
        if not p.is_file():
            return f"文件不见了：{rel}", None
        if sha256(p) != digest:
            return f"文件改过：{rel}", None
    for output in stamp.get("outputs", {}).values():
        path = Path(output["path"])
        if not path.is_file() or sha256(path) != output["sha256"]:
            return f"导出的文件已移动或改过：{path}", None
    return None, stamp


def plan_change(project):
    """计划改动只在新批次确认。返修记录属于原工程，后续意见不能让它重新生效。"""
    for path in (project / "_gate/history").glob("*/request.json"):
        request = read_record(path)
        if request.get("stage") == "plan":
            return request
    return None


def check_chain(g):
    if plan_change(g.project):
        g.check(False, "本条旧计划已停用", "保留旧工程，在新批次确认更改后的内容")
        return None, None
    prev_seal = None
    stamps = {}
    for stage in STAGES[:STAGES.index(g.stage)]:
        problem, stamp = stamp_problem(g.project, stage, prev_seal)
        if not g.check(problem is None, f"上一阶段戳记有效：{stage}" + (f"（{problem}）" if problem else ""),
                       f"修好后重跑 python3 tools/gate.py {g.project} {stage}，再按顺序往下跑"):
            return None, None
        prev_seal = stamp["seal"]
        stamps[stage] = stamp
    return prev_seal, stamps


def require_previous(project, stage):
    """在生成粗剪或精剪素材前检查已经通过的前置阶段。"""
    g = Gate(project, stage)
    _, stamps = check_chain(g)
    if stamps is None or (stage == "package" and not check_packaging(g)):
        raise SystemExit(1)
    return g.style


def check_tool_integrity(g):
    """工具包是 git 仓库时，闸门和测量脚本必须与已提交版本一致。"""
    inside = run(["git", "-C", ROOT, "rev-parse", "--show-toplevel"], 20)
    if inside.returncode != 0 or Path(inside.stdout.strip()).resolve() != ROOT:
        g.check(True, "闸门完整性：工具包不是 git 仓库，无法比对提交版本")
        return
    tools = (GATE_FILE, ROOT / "tools/opening_style.py", AV_SYNC, MATTE_QA) + ((PIP_CHECK_INPUT, PIP_FONT_CHECK, PIP_TEMPLATE / "qa.mjs") if project_style(g.project) == PIP_STYLE else ())
    rels = [str(p.relative_to(ROOT)) for p in tools]
    tracked = run(["git", "-C", ROOT, "ls-files", "--error-unmatch", *rels], 20).returncode == 0
    clean = run(["git", "-C", ROOT, "diff", "--quiet", "HEAD", "--", *rels], 20).returncode == 0
    g.check(tracked and clean, "审片、片头与音画检查脚本与已安装版本一致",
            "恢复这些文件：git checkout -- " + " ".join(rels) + "；不要靠改闸门通过")


# ---------- plan ----------

def sections(text):
    found, name, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m and not line.startswith("###"):
            if name:
                found[name] = "\n".join(buf).strip()
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        found[name] = "\n".join(buf).strip()
    return found


def table_rows(text):
    rows = [l.strip() for l in text.splitlines() if l.strip().startswith("|")]
    rows = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c or "") for c in r)]
    return rows[0] if rows else [], rows[1:]


def opening_quotes(body):
    parts = re.split(r"^###\s+.+$", body, flags=re.M)[1:] or [body]
    quotes = []
    for part in parts:
        m = re.search(r"第一句[:：]\s*[「“\"](.+?)[」”\"]", part)
        quotes.append(m.group(1).strip() if m else "")
    return quotes


def corrected_transcript(g):
    """只读附在原词上的逐字校对，保留原始词序；cut 仍逐条检查改字依据和复听结果。"""
    script = g.path("_cut/script.txt")
    tokens = g.load_json("_cut/tokens.json", "请先接入原片")
    if not tokens or not script.exists():
        return ""
    rows, error = parse_script(script, tokens)
    if error:
        return ""
    return norm("".join(t["show"] or t["t"] for row in rows for t in row))


def stage_plan(g):
    check_style(g)
    selection_fix = "列出总条数、选题和开头原话，等使用者确认全部或部分编号。每个已选成片单独建工程，记录针对本条的原话"
    selected = g.need("_gate/user_selected_clip.txt", selection_fix)
    if selected:
        choice = selected.read_text(encoding="utf-8").strip()
        g.check(bool(norm(choice)) and not choice.startswith("FULL_AUTO:")
                and not AUTOMATION_ONLY.fullmatch(norm(choice)) and not NEGATIVE.search(choice) and not AMBIGUOUS.search(choice)
                and not PLACEHOLDER.search(choice) and not THIRD_PERSON.search(choice),
                "记录了包含本条的计划确认原话", selection_fix)
    fix = "写 _gate/plan.md。" + PLAN_FORMAT
    plan = g.need("_gate/plan.md", fix)
    lines = g.need("_cut/lines.tsv", "先运行 rc_ingest.py 生成逐字稿")
    check_receipt(g)
    if not plan:
        return
    text = plan.read_text(encoding="utf-8")
    hits = sorted({m.group(0) for m in PLACEHOLDER.finditer(text)})
    g.check(not hits, f"没有占位内容{('：' + '、'.join(hits)) if hits else ''}", "把占位内容换成根据这条素材写出的真实内容")
    sec = sections(text)
    for name in ("内容地图", "切片表", "开头", "风险表"):
        g.check(bool(sec.get(name)), f"章节有内容：{name}", f"补全 ## {name}。{PLAN_FORMAT}")
    head, rows = table_rows(sec.get("切片表", ""))
    g.check(all(any(w in c for c in head) for w in ("时间段", "时长", "核心观点")) and len(rows) == 1,
            "每个工程对应一条成片，可含多个来源区间", "切片表只列本条，时间段单元格可写多个文件和区间")
    _, risk = table_rows(sec.get("风险表", ""))
    g.check(bool(risk), "风险表至少一行", "用 Markdown 表格列风险；确实没有也写一行并说明判断依据")
    quotes = opening_quotes(sec.get("开头", ""))
    g.check(bool(quotes and quotes[0]), "已提供实际开头", "写 第一句：「原话」")
    if not lines:
        return
    transcript = norm("".join(l.split("\t")[-1] for l in lines.read_text(encoding="utf-8").splitlines()))
    normed = [norm(q) for q in quotes]
    corrected = corrected_transcript(g)
    if corrected:
        transcript += "|" + corrected
    if g.path("_gate/episode.json").exists():
        episode = g.load_json("_gate/episode.json", "从已确认的批次重新核对本条计划")
        if isinstance(episode, dict):
            fix_input = "接入的原片、区间或文件已变。重新核对本条，按确认版本在新工程接入"
            source = g.load_json("_cut/ingest.json", fix_input)
            if isinstance(source, dict):
                if deferred(g.project):
                    g.check(source.get("episode_sha256") == sha256(g.path("_gate/episode.json")),
                            "接入时的选片计划与当前这一条相同", fix_input)
                expected = [{"source": str(Path(row["source"]).resolve()), "start": row["start"], "end": row["end"]}
                            for row in episode["segments"]]
                g.check(source.get("segments") == expected, "接入的每一段原片、区间和顺序与选片计划相同", fix_input)
                master = g.need("_cut/master.mp4", fix_input)
                if master:
                    g.check(sha256(master) == source.get("master_sha256"), "母版与接入记录一致", fix_input)
                if source.get("mode") == "assembled":
                    mapping = g.need("_cut/source-map.json", fix_input)
                    if mapping:
                        g.check(sha256(mapping) == source.get("source_map_sha256"), "拼接映射与接入记录一致", fix_input)
            if deferred(g.project):
                g.check(episode.get("route") == "remotion" and bool(episode.get("route_reply"))
                        and not episode.get("style"), "已选择 Remotion 路线，未提前指定包装", selection_fix)
                g.check(episode.get("edit_mode") in ("keep", "local", "rebuild")
                        and bool(norm(episode.get("reason", ""))), "已逐条分析剪法并记录依据",
                        "内容完整就保留，局部有问题才微调，确有必要才重构，并写明理由")
            else:
                g.check(episode.get("style") == g.style, "工程风格对应已选条目", "改风格时请用目标风格的独立工程")
            g.check(normed and norm(episode["opening"]) == normed[0], "首选开头与用户看到的计划一致", "把确认过的开头原话放在第一版")
            g.check(selected and episode.get("reply") == choice, "本条与同批计划的选择回复一致", selection_fix)
    g.check(len(set(normed)) == len(normed), "各版开头第一句不重复", "每版用不同的原话开头")
    for i, (raw, q) in enumerate(zip(quotes, normed), 1):
        if not g.check(bool(q), f"开头 {i} 写了第一句", "写成 第一句：「逐字稿原话」"):
            continue
        g.check(q in transcript, f"开头 {i} 在实拍逐字稿或逐字校对稿里：「{raw}」", "对照原声，转写错字先在 script.txt 用 字{改字} 校正")
    check_plan_quality(g, sec, transcript)


# ---------- cut ----------

def parse_cell(cell):
    if cell.startswith("[") and cell.endswith("]"):
        return cell[1:-1], False, ""
    m = re.fullmatch(r"(.+?)\{(.*)\}", cell)
    return (m.group(1), True, m.group(2)) if m else (cell, True, cell)


def parse_script(path, tokens):
    """与 rc_cut.parse_script 同一语法；返回 (每行 token 列表, 错误)。"""
    rows, cursor = [], 0
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        body = raw.split("#", 1)[0].strip()
        if not body:
            continue
        dropped = body.startswith("~")
        body = body.lstrip("~").strip()
        line_stop = body[-1:] in SENT
        body = body.rstrip("".join(SENT | COMMA))
        row = []
        for cell in filter(None, body.split("|")):
            stop = cell[-1:] in SENT
            cell = cell.rstrip("".join(SENT | COMMA))
            text, keep, shown = parse_cell(cell)
            if cursor >= len(tokens) or tokens[cursor]["t"] != text:
                return None, f"第 {line_no} 行「{text}」与 tokens.json 对不上"
            row.append({"i": cursor, "t": text, "w": tokens[cursor].get("w"), "keep": keep and not dropped, "show": "" if dropped or not keep else shown, "stop": stop})
            cursor += 1
        if row:
            row[-1]["stop"] = row[-1]["stop"] or line_stop
            rows.append(row)
    if cursor != len(tokens):
        return None, f"少了词：写到 {cursor}，应有 {len(tokens)}"
    return rows, None


def sub_width(text):
    return sum(0.55 if c.isascii() else 1 for c in text)


def measure_loudness(path):
    err = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af", "ebur128=peak=true:framelog=quiet", "-f", "null", "-"]).stderr
    lufs = re.findall(r"I:\s+(-?(?:[\d.]+|inf)) LUFS", err)
    peak = re.findall(r"Peak:\s+(-?(?:[\d.]+|inf)) dBFS", err)
    return (float(lufs[-1]), float(peak[-1])) if lufs and peak else (None, None)


def check_subtitles(g, subs, rows):
    texts = [s[2] for s in subs]
    wide = [t for t in texts if sub_width(t) > MAX_SUB_WIDTH]
    g.check(not wide, f"字幕每行 ≤{MAX_SUB_WIDTH} 字宽" + (f"（超长：{wide[:3]}）" if wide else ""), "在 script.txt 按意群断行后重跑 rc_cut.py、rc_qa.py")
    chars = []
    for row in rows:
        for t in row:
            if t["keep"]:
                chars += [(t["i"], t["w"], t["stop"], t["t"])] * len(norm(t["show"]))
    joined = "".join(norm(t) for t in texts)
    shown = "".join(norm(t["show"]) for row in rows for t in row if t["keep"])
    if not g.check(joined == shown, "字幕内容与断句稿一致", "不要手改 subs.json；改 script.txt 后重跑 rc_cut.py"):
        return
    split, bad_start, pos = [], [], 0
    for text in texts:
        n = len(norm(text))
        if n and pos:
            left, right = chars[pos - 1], chars[pos]
            # 句号、问号、叹号是人定的句界。jieba 在无标点逐字稿上会把算式结果和下一句连成一组（实测「等于二|好的」），数字收尾的断行不算拆词
            numeral_end = left[3] in NUMERALS or left[3].isdigit()
            if left[0] == right[0] or (left[1] is not None and left[1] == right[1] and not left[2] and not numeral_end):
                split.append(text)
        if n and text[0] in NO_LINE_START:
            compound = n > 1 and chars[pos][1] is not None and chars[pos][1] == chars[pos + 1][1]
            if not compound:
                bad_start.append(text)
        pos += n
    g.check(not bad_start, "行首没有虚词 的了着地得" + (f"（{bad_start[:3]}）" if bad_start else ""), "把虚词移到上一行末尾；「得到」「了解」这类完整词不算")
    g.check(not split, "没有把词拆到两行" + (f"（{split[:3]}）" if split else ""), "调整断句，让同一个词留在一行")


def load_glossary():
    """术语表 skills/remotion-cut/glossary.tsv：每行 错词<TAB>正词[<TAB>英文须含]。没有文件就是空表。"""
    rows = []
    if not GLOSSARY.is_file():
        return rows
    for line in GLOSSARY.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.split("#", 1)[0].split("\t")]
        if len(cells) >= 2 and cells[0] and cells[1] and cells[0] != cells[1]:
            rows.append((cells[0], cells[1], cells[2] if len(cells) > 2 else ""))
    return rows


def check_glossary(g, subs):
    shown = norm("".join(s[2] for s in subs))
    left = [f"{wrong}→{right}" for wrong, right, _ in load_glossary() if norm(wrong) in shown]
    g.check(not left, "字幕里没有术语表列出的错词" + (f"（{'、'.join(left)}）" if left else ""),
            "在 script.txt 用 字{改字} 改成正词后重跑 rc_cut.py、rc_qa.py；确实不是错词就请使用者改 skills/remotion-cut/glossary.tsv")


def check_proofread(g, subs, rows, tokens):
    """同音字校对记录：疑点要对得上逐字稿时间和定稿字幕，改过的字必须逐个登记，通读声明要对得上当前字幕。"""
    fix = ("通读 _cut/subs.json 全文，对照上下文查同音字、人名、数字，写 _gate/proofread.md：一行「通读：共 N 条字幕，首行「…」，末行「…」」，"
           "再放 ## 疑点 表格（时间 | 听到 | 定稿 | 理由），时间写逐字稿秒数；没有疑点写「无疑点：理由」。字幕变过就要重读重写")
    p = g.need("_gate/proofread.md", fix)
    if not p:
        return
    g.newer("_gate/proofread.md", "_cut/subs.json", "字幕重新生成过，校对记录过期。" + fix)
    text = p.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "proofread.md 没有占位内容", fix)
    read = re.search(r"通读[:：]\s*共\s*(\d+)\s*条字幕.*?首行[「“\"](.+?)[」”\"].*?末行[「“\"](.+?)[」”\"]", text)
    current = read and int(read.group(1)) == len(subs) and norm(read.group(2)) == norm(subs[0][2]) and norm(read.group(3)) == norm(subs[-1][2])
    g.check(current, f"通读声明对得上当前字幕（{len(subs)} 条，首行「{subs[0][2]}」，末行「{subs[-1][2]}」）", "字幕变了或没写通读声明。" + fix)
    head, found = table_rows(sections(text).get("疑点", ""))
    cols = [column(head, x) for x in ("时间", "听到", "定稿", "理由")]
    shown = norm("".join(s[2] for s in subs))
    listed = []
    if found or head:
        if not g.check(None not in cols, "疑点表头含 时间、听到、定稿、理由", fix):
            return
        t, heard, final, why = cols
        bad = []
        for row in found:
            if len(row) <= max(cols):
                bad.append(" | ".join(row))
                continue
            try:
                at = float(row[t].rstrip("s秒"))
            except ValueError:
                bad.append(f"{row[t]}：时间不是秒数")
                continue
            said, fixed = norm(row[heard]), norm(row[final])
            near = norm("".join(x["t"] for x in tokens if at - PROOF_WINDOW <= x["s"] <= at + PROOF_WINDOW))
            if not said or said not in near:
                bad.append(f"{row[t]}：逐字稿这个时间附近没有「{row[heard]}」")
            elif row[final].strip() not in PROOF_SKIP_FINAL and (not fixed or fixed not in shown):
                bad.append(f"{row[t]}：定稿「{row[final]}」不在当前字幕里")
            elif len(norm(row[why])) < ANSWER_MIN_CHARS:
                bad.append(f"{row[t]}：理由太短")
            listed.append((at, said, fixed))
        g.check(not bad, "疑点逐条对得上逐字稿和定稿字幕" + (f"（{'；'.join(bad[:3])}）" if bad else ""), fix)
    else:
        none = re.search(r"无疑点[:：]\s*(.+)", text)
        g.check(none and len(norm(none.group(1))) >= REVIEW_MIN_CHARS, "没有疑点时写了「无疑点：理由」", fix)
    missed = []
    for row in rows:
        for tok in row:
            if not tok["keep"] or tok["show"] in ("", tok["t"]):
                continue
            at, was, now = tokens[tok["i"]]["s"], norm(tok["t"]), norm(tok["show"])
            if not any(abs(a - at) <= PROOF_WINDOW and was in said and (now in fixed or fixed in now) for a, said, fixed in listed if fixed):
                missed.append(f"{at:.2f}s {tok['t']}→{tok['show']}")
    g.check(not missed, "改过的字都登记在疑点表" + (f"（漏：{'、'.join(missed[:4])}）" if missed else ""), fix)


def stage_cut(g):
    check_receipt(g)
    g.need("_cut/master.mp4", "核对本次剪辑使用的原始画面和人声")
    g.need("_cut/words_out.json", "重跑 rc_cut.py 生成卡点时间")
    if g.path("_cut/source-map.json").exists():
        g.need("_cut/source-map.json", "核对多素材时间映射")
    script = g.need("_cut/script.txt", "先运行 rc_ingest.py")
    raw = g.need("_cut/script.raw.txt", "用当前版本 rc_ingest.py 重新转写；不要把 script.txt 复制成 raw")
    tokens = g.load_json("_cut/tokens.json", "先运行 rc_ingest.py")
    edl = g.load_json("_cut/edl.json", "运行 rc_cut.py")
    subs = g.load_json("_cut/subs.json", "运行 rc_cut.py")
    qa = g.load_json("_cut/qa.json", "运行 rc_qa.py")
    rows = None
    if script and raw and tokens:
        rows, err = parse_script(script, tokens)
        g.check(rows is not None, "script.txt 能对上逐字词表" + (f"（{err}）" if err else ""), "词序不能变，只能用 []、{}、~、标点和换行修改")
        raw_rows, err = parse_script(raw, tokens)
        g.check(raw_rows is not None, "script.raw.txt 是原始转写" + (f"（{err}）" if err else ""), "重新运行 rc_ingest.py，不要手写 raw")
        if rows and edl and edl.get("profile", {}).get("keep_timing"):
            g.need("_gate/manual-edit.txt", "登记使用者实际交回的手剪文件版本及其要求")
            g.check(all(t["keep"] for row in rows for t in row)
                    and edl["segs"] == [{"at": 0, "from": 0, "to": edl["frames"]}],
                    "手剪版保留连续时间轴和全部原话", "按手剪文件重做字幕，不改刀口")
        elif g.path("_gate/manual-edit.txt").exists():
            g.check(False, "手剪版没有被自动二次剪辑", "对使用者最新手剪版重跑 rc_cut.py --keep-timing")
    if script and edl and subs:
        for rel in ("_cut/edl.json", "_cut/subs.json"):
            g.newer(rel, "_cut/script.txt", "改完 script.txt 后重跑 rc_cut.py")
    if edl and subs and qa:
        for rel in ("_cut/edl.json", "_cut/subs.json"):
            g.newer("_cut/qa.json", rel, "重跑 rc_qa.py")
    if qa and edl:
        if deferred(g.project):
            inputs = ("public/cut_audio.wav", "_cut/edl.json", "_cut/subs.json", "_cut/words_out.json")
            g.check(all(g.path(f).is_file() and qa.get("inputs", {}).get(f) == sha256(g.path(f)) for f in inputs)
                    and qa.get("audio_frames_measured") == edl.get("frames", 0) * SAMPLES_PER_FRAME,
                    "复听记录对应本次声音、字幕、切点和逐词时间", "对最新版重跑 rc_qa.py")
        g.check(qa.get("frames") == edl.get("frames") and qa.get("segments") == len(edl.get("segs", [])), "qa.json 的帧数和段数对应当前 EDL", "重跑 rc_qa.py")
        g.check(qa.get("audio_frames_expected") == edl.get("frames", 0) * SAMPLES_PER_FRAME, "qa 音频样本数等于 帧数×1600", "重跑 rc_cut.py、rc_qa.py")
        ratio = qa.get("text_ratio")
        g.check(isinstance(ratio, (int, float)) and ratio >= QA_TEXT_RATIO_MIN, f"复听文字匹配率 ≥{QA_TEXT_RATIO_MIN}（现在 {ratio}）", "查 missing_or_changed，修 script.txt 后重跑")
        flags = qa.get("peak_cut_flags")
        g.check(flags == [], f"没有切在波峰的刀口（现在 {len(flags) if isinstance(flags, list) else '无字段'}）", "按 peak_cut_flags 调整断句后重跑 rc_cut.py、rc_qa.py")
    if edl:
        audio_rel = f"public/{edl.get('audio', '')}"
        audio = g.need(audio_rel, "运行 rc_cut.py 生成音频")
        canon = g.need("public/cut_audio.wav", "运行 rc_cut.py 生成音频")
        if audio and canon:
            g.check(sha256(audio) == sha256(canon), "EDL 音频就是 cut_audio.wav", "重跑 rc_cut.py")
        if audio:
            info = run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration_ts,sample_rate", "-of", "json", audio]).stdout
            try:
                st = json.loads(info)["streams"][0]
                samples, rate = int(st["duration_ts"]), int(st["sample_rate"])
            except (ValueError, KeyError, IndexError):
                samples, rate = None, None
            want = edl.get("frames", 0) * SAMPLES_PER_FRAME
            g.check(rate == 48000 and samples == want, f"音频样本数与 EDL 一致（{samples}/{want}）", "重跑 rc_cut.py")
            lufs, peak = measure_loudness(audio)
            g.check(lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX, f"实测响度 {LUFS_MIN} 到 {LUFS_MAX} LUFS（现在 {lufs}）", "重跑 rc_cut.py；仍不对就查母版音轨")
            g.check(peak is not None and peak <= PEAK_MAX, f"实测峰值 ≤{PEAK_MAX} dBFS（现在 {peak}）", "重跑 rc_cut.py")
            if qa and lufs is not None:
                g.check(isinstance(qa.get("lufs"), (int, float)) and abs(qa["lufs"] - lufs) <= QA_LUFS_TOLERANCE, "qa.json 响度与实测一致", "重跑 rc_qa.py，不要手写 qa.json")
    if subs and rows:
        check_subtitles(g, subs, rows)
        check_glossary(g, subs)
        check_proofread(g, subs, rows, tokens)
        plan = (g.project / "_gate/plan.md").read_text(encoding="utf-8")
        openings = [norm(q) for q in opening_quotes(sections(plan).get("开头", ""))]
        shown = norm("".join(s[2] for s in subs))
        spoken = norm("".join(t["t"] for row in rows for t in row if t["keep"]))
        if g.path("_gate/episode.json").exists():
            opening = openings[0]
            g.check(shown.startswith(opening) or spoken.startswith(opening),
                    "粗剪完整使用计划确认的开头", "核对第一句话的实际声音和校对字幕；换开头先确认变更")
        g.check(any(shown.startswith(o[:OPENING_MATCH_CHARS]) or spoken.startswith(o[:OPENING_MATCH_CHARS]) for o in openings if o),
                "成片开头用的是 plan.md 里的一版", "把选定开头放到最前；换了开头就先更新 plan.md 并重跑 plan")
        check_payoff(g, plan, subs, rows)
    check_rough_media(g, edl, subs)


def check_rough_media(g, edl, subs):
    fix = "重跑 rc_cut.py 生成与当前切点、人声和基础字幕一致的 A-气口预览"
    g.need("public/cut_source.mp4", "从已选素材运行 rc_ingest.py 生成粗剪预览的源画面")
    g.need("src/EdlPreview.tsx", "运行 rc_ingest.py 安装粗剪预览组件")
    p = g.need("src/edl_preview.ts", fix)
    if p and edl is not None and subs is not None:
        text = p.read_text(encoding="utf-8")
        edit = re.search(r"^export const EDL = (\{.+\});$", text, re.M)
        captions = re.search(r"^export const EDL_SUBS:[^=]*= (\[.*\]);$", text, re.M)
        try:
            preview_edit = json.loads(edit.group(1)) if edit else None
            preview_subs = json.loads(captions.group(1)) if captions else None
        except ValueError:
            preview_edit = preview_subs = None
        expected = {key: edl.get(key) for key in ("fps", "frames", "audio", "segs")}
        g.check(preview_edit == expected and preview_subs == subs, "粗剪预览使用本次切点、人声和基础字幕", fix)


# ---------- confirmations ----------

def literal_message(path):
    return "\n".join(l for l in path.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#")).strip()


def numbered_text(text):
    text = unicodedata.normalize("NFKC", text)
    digits = "零一二三四五六七八九"
    def chinese(m):
        value = m[0].replace("两", "二")
        if "十" in value:
            tens, unit = value.split("十")
            return str((digits.index(tens) if tens else 1) * 10 + (digits.index(unit) if unit else 0))
        return str(digits.index(value))
    return re.sub(r"[一二两三四五六七八九]?十[一二三四五六七八九]?|(?<!统)[一二两三四五六七八九](?=条|个|号|、|和|及|都|确认|通过|选|用|满意|$)", chinese, text)


def scoped_reply(text, group_size=None):
    """数量只对可核实的整组有效。逐条验收只收编号或当前题的直接答复。"""
    value = numbered_text(text).strip()
    count = re.fullmatch(
        r"([^0-9第]*?)(?:这次|本次|这|那|一共|总共|共)?\s*([0-9]+)\s*(?:条|个)"
        r"(?:视频|选题)?[,\s]*(.*)", value, re.S)
    if count:
        prefix, size, answer = count.groups()
        # 保留选项字母，避免把“A，两条都用 Remotion”误认为一致的选择。
        if group_size == int(size) and re.match(r"都|全|统一|一起|一并", answer) and not reply_numbers(answer):
            return prefix + answer
        return ""
    # 数量混在其他语句里同样不能当成单个编号。
    if re.search(r"(?:两|(?:这|那|共)\s*[0-9]+)\s*(?:条|个)", text):
        return ""
    return value


def reply_numbers(text):
    return {int(n) for n in re.findall(r"[0-9]+", numbered_text(text))}


def approved_reply(text, stage, episode_id):
    """只接受本次问题的明确同意。混合意见按条摘录原句，不能凭一句中的肯定词通过整句。"""
    if stage not in ("cut", "package") or not isinstance(text, str) or not text.strip():
        return False
    text = scoped_reply(text)
    if (len(text) > 200 or re.search(r"[/／~～至到–—-]", text)
            or any(p.search(text) for p in (NEGATIVE, AMBIGUOUS, THIRD_PERSON, PLACEHOLDER, NOT_REVIEWED))):
        return False
    text = re.sub(r"mp4", "视频", text, flags=re.I)
    numbers = reply_numbers(text)
    if numbers and (episode_id is None or not str(episode_id).isdigit() or int(episode_id) not in numbers):
        return False
    # 只在句首剥离编号，一句里先表态、再提另一条的回复不整批采用。
    body = re.sub(r"^\s*(?:第?\s*[0-9]+\s*(?:条|个|号)?[\s、,，和及:：]*)+", "", text)
    literal = norm(body)
    if re.search(r"[0-9]", literal):
        return False
    literal = re.sub(r"^(?:我|已看完了|看完了|看过了|已经|这条|这个版本|好嘞|都|全部|全都|全|非常|很|挺)*", "", literal)
    literal = re.sub(r"^(?:粗剪|试听)" if stage == "cut" else r"^(?:精剪|成片|包装)", "", literal)
    if literal.startswith("a"):
        literal = re.sub(r"^a(?:全部|全都|全|都)?", "", literal)
        if not literal:
            return True
    yes = r"(?:确认|认可|同意|满意|通过|过|定稿|没问题|就这样|可以|ok|好|行)(?:了|啦|的)?"
    if stage == "cut":
        return bool(re.fullmatch(yes + r"(?:(?:并|可以)?(?:继续|进入|开始)(?:精剪|包装))?", literal))
    # 精剪题明确把“满意”和“导出高清成片”作为同一项，任何额外条件均不自动执行。
    deliver = r"(?:就|直接|可以|请|并|同意|确认|现在|开始|帮我)*(?:导出|输出|出片|生成)(?:高清|视频|成片|吧|啦|了)*"
    return bool(re.fullmatch(yes + r"(?:" + deliver + r")?", literal) or re.fullmatch(deliver, literal))


def check_confirmation(g, rel, prior):
    what = {"cut": "粗剪试听", "package": "精剪验收", "accept": "导出"}[prior["stage"]]
    fix = f"等使用者明确通过本条的{what}，只把针对本条的原话写入 {rel}。有修改意见就先修订、再交付检查。"
    p = g.need(rel, fix)
    if not p:
        return False
    text = literal_message(p)
    g.check(bool(norm(text)) and not PLACEHOLDER.search(text) and not THIRD_PERSON.search(text),
            "确认文件含使用者原话", fix)
    g.check(not text.startswith("FULL_AUTO:") and not AUTOMATION_ONLY.fullmatch(norm(text))
            and not NOT_REVIEWED.search(text) and not NEGATIVE.search(text) and not AMBIGUOUS.search(text), "没有待审或待改意见", fix)
    episode_id = read_record(g.path("_gate/episode.json")).get("id")
    if prior["stage"] == "accept":
        g.check(approved_reply(text, "package", episode_id)
                and re.search(r"导出|出片|输出成片|生成成片", text), "明确同意导出本条", fix)
    else:
        g.check(approved_reply(text, prior["stage"], episode_id), f"明确通过本条的{what}", fix)
    newest = max([mtime(g.dir / (prior["stage"] + ".json"))] + [mtime(g.path(f)) for f in prior["files"]])
    return g.check(mtime(p) > newest, f"确认晚于最新的{what}证据", f"内容变过，要重新给使用者看。{fix}")


def preview_root(original):
    if "EdlPreview" in original:
        return original
    if "<>" not in original or not re.search(r"^import .*$", original, re.M):
        raise SystemExit("Root.tsx 结构不识别，请核对粗剪工程")
    last = list(re.finditer(r"^import .*$", original, re.M))[-1]
    text = original[:last.end()] + '\nimport { EdlPreview } from "./EdlPreview";\nimport { EDL } from "./edl_preview";' + original[last.end():]
    return text.replace("<>", '<>\n    <Composition id="A-气口预览" component={EdlPreview} durationInFrames={EDL.frames} fps={EDL.fps} width={1080} height={1920} defaultProps={{ showMarkers: true }} />', 1)


def stage_preview(g, stamps):
    check_confirmation(g, "_gate/user_confirmed_cut.txt", stamps["cut"])
    root = g.need("src/Root.tsx", "工程缺 Root.tsx", track=False)
    if root:
        g.check('id="A-气口预览"' in root.read_text(encoding="utf-8"), "Root 里有 A-气口预览", "重跑 rc_ingest.py 或手动补 Composition")


# ---------- package ----------

def ts_const(text, name):
    m = re.search(rf"export const {name}\b[^=]*=\s*(.+?);\s*$", text, re.M)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def strip_comments(code):
    code = re.sub(r"\{\s*/\*.*?\*/\s*\}", "", code, flags=re.S)
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
    return re.sub(r"(^|\s)//.*$", "", code, flags=re.M)


def has_foreground(code):
    m = re.search(r"<Clip\b.*?>(.*)</Clip>", code, re.S)
    if not m and all(tag in code for tag in ("<Behind ", "<PersonFront ", "<Subtitles ")):
        # 原作前两例直接分层合成，后几例用 Clip 封装。
        m = re.search(r"<AbsoluteFill\b.*?>(.*)</AbsoluteFill>", code, re.S)
    if not m:
        return False
    for block in re.findall(r"<Appear\b.*?>(.*?)</Appear>", m.group(1), re.S):
        if re.search(r"<(?!Sfx\b)[A-Z]\w*|<(?:path|circle|rect|image|canvas|img)\b", block):
            return True
    return False


def font_cmaps(paths):
    code = ("import json,sys\nfrom fontTools.ttLib import TTFont\n"
            "fonts={p:TTFont(p, lazy=True) for p in sys.argv[1:]}\n"
            "print(json.dumps({p: [f['name'].getDebugName(6), sorted(f.getBestCmap())] for p,f in fonts.items()}))")
    r = run([sys.executable, "-c", code, *paths], 120, cwd=ROOT)
    if r.returncode:
        return None, r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "fontTools 运行失败"
    maps = {}
    for p, (face, chars) in json.loads(r.stdout).items():
        expected = "HouZunSongTi" if Path(p).name.startswith("houzun") else "Cherolina" if p.endswith(".otf") else "SourceHanSansCN-Regular"
        if face != expected:
            return None, f"{Path(p).name} 的实际字体是 {face}，应为 {expected}"
        maps[p] = set(chars)
    return maps, None


def visible(chars):
    return {c for c in chars if not c.isspace() and c.isprintable()}


def is_cjk(c):
    return "\u3400" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff"


def check_fonts(g, clips, data_text, behind_items):
    fv = g.need("src/fontVersion.ts", "运行 subset_font.sh")
    if not fv:
        return
    names = dict(re.findall(r"(houzun|sub):\s*\"([^\"]+)\"", fv.read_text(encoding="utf-8")))
    rels = {k: f"public/fonts/{names.get(k, '缺失')}" for k in ("houzun", "sub")}
    rels["en"] = "public/fonts/Cherolina.otf"
    if not all([g.need(r, "运行 subset_font.sh") for r in rels.values()]):
        return
    cmaps, err = font_cmaps([str(g.path(r)) for r in rels.values()])
    if not g.check(cmaps is not None, "能读取字体字符表" + (f"（{err}）" if err else ""), "运行 ./setup.sh 安装 fonttools 和 brotli"):
        return
    has = {k: cmaps[str(g.path(r))] for k, r in rels.items()}
    need_sub, need_key, need_en, other = set(), set(), set(), set()
    for n in clips:
        subs = ts_const(data_text, f"{n.upper()}_SUBS") or []
        if not isinstance(subs, list) or not all(isinstance(s, list) and len(s) == 4 and
                                                isinstance(s[2], str) and isinstance(s[3], str) for s in subs):
            g.check(False, f"{n} 双语字幕表格式不完整", "请补齐每行中英文并运行 make_data.py")
            return
        for s in subs:
            need_sub |= visible(s[2]) | visible(s[3])
        code = strip_comments(g.path(f"src/{n.upper()}.tsx").read_text(encoding="utf-8")) if g.path(f"src/{n.upper()}.tsx").exists() else ""
        try:
            first, second, hand = clip_title(code)
            need_key |= visible(first + second)
            need_en |= visible(hand)
        except ValueError as exc:
            g.check(False, f"{n} 片头题字不完整", str(exc))
        other |= {c for c in code if is_cjk(c)}
    for item in behind_items:
        need_key |= visible(item.get("zh", ""))
        need_en |= visible(str(item.get("en", "")).lower())
    def report(label, chars, available):
        miss = sorted(c for c in chars if ord(c) not in available)
        fix = "Cherolina 没有这些字形，请替换相应符号或改写英文短语" if label == "Cherolina " else "重跑 subset_font.sh；原字体缺字请换用同义表达"
        g.check(not miss, f"{label}覆盖全部字符（{len(chars)} 个）" + (f"，缺：{''.join(miss[:12])}" if miss else ""), fix)
    report("字幕字体 ", need_sub, has["sub"])
    report("猴尊宋体 ", need_key, has["houzun"])
    report("Cherolina ", need_en, has["en"])
    report("前景文字字体 ", other, has["houzun"] | has["sub"])


def image_info(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", path], 30)
    try:
        w, h = r.stdout.strip().split(",")[:2]
        size = (int(w), int(h))
    except ValueError:
        return None, 0
    stats = run(["ffmpeg", "-v", "info", "-i", path, "-vf", "signalstats,metadata=print:file=-", "-frames:v", "1", "-f", "null", "-"], 60).stdout
    lo = re.search(r"YMIN=(\d+)", stats)
    hi = re.search(r"YMAX=(\d+)", stats)
    return size, int(hi.group(1)) - int(lo.group(1)) if lo and hi else 0


def review_sections(text):
    found, name, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"^#{2,4}\s+(sheet_\S+\.jpg)\s*$", line)
        if m:
            if name:
                found[name] = "\n".join(buf)
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        found[name] = "\n".join(buf)
    return found


def check_review(g, clips, frames_by_clip, sources):
    fix = "运行 review.sh，用能看图的工具逐张看，再写 _gate/review.md（每张：### sheet_c1_0.jpg / 检查：… / 修复：…）。看不了图就停下告诉使用者"
    sheets = []
    for n in clips:
        got = sorted(g.path("out/seq").glob(f"sheet_{n}_*.jpg")) if g.path("out/seq").is_dir() else []
        frames = frames_by_clip.get(n, 0)
        want = math.ceil(math.ceil(frames / 30) / SHEET_FRAMES) if frames else 0
        g.check(want > 0 and len(got) == want, f"{n} 联系表数量正确（{len(got)}/{want}）", f"删掉 out/seq/sheet_{n}_*.jpg 后重跑 review.sh")
        sheets += got
    newest_src = max((mtime(g.path(s)) for s in sources if g.path(s).exists()), default=0)
    for s in sheets:
        rel = str(s.relative_to(g.project))
        g.files.add(rel)
        g.check(mtime(s) > newest_src, f"{s.name} 比 src 和包装数据新", "代码改过，重跑 review.sh 并重新看图")
        size, contrast = image_info(s)
        g.check(size == (SHEET_W, SHEET_H) and contrast >= SHEET_MIN_CONTRAST, f"{s.name} 是真实联系表（尺寸 {size}，亮度范围 {contrast}）", "只能用 review.sh 生成，不能放假图")
    check_review_notes(g, sheets, fix)


def check_review_notes(g, sheets, fix):
    review = g.need("_gate/review.md", fix)
    if not review:
        return
    if sheets:
        for s in sheets:
            g.newer("_gate/review.md", str(s.relative_to(g.project)), "看完最新联系表后更新 review.md")
    text = review.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "review.md 没有占位内容", fix)
    listed = review_sections(text)
    names = {s.name for s in sheets}
    g.check(set(listed) == names, "review.md 逐张列出全部联系表", fix)
    seen = []
    for name in sorted(names):
        body = listed.get(name, "")
        checked = re.search(r"检查[:：]\s*(.+)", body)
        fixed = re.search(r"修复[:：]\s*(.+)", body)
        ok = checked and len(norm(checked.group(1))) >= REVIEW_MIN_CHARS and fixed and fixed.group(1).strip()
        g.check(ok, f"{name} 写了检查内容和修复情况", fix)
        if checked:
            seen.append(norm(checked.group(1)))
    g.check(len(seen) == len(set(seen)), "每张联系表的检查记录不是复制粘贴", "按每张实际画面分别写")


def split_pair(line):
    """「中文字幕 | English」或用 Tab 分隔；没有分隔符时中文部分为空。"""
    m = re.match(r"^(.*?)\s*(?:\t|\|)\s*(.*)$", line)
    return (m.group(1).strip(), m.group(2).strip()) if m else ("", line.strip())


def check_glossary_en(g, n, zh_lines, en_lines):
    """术语表第三列：中文字幕出现正词时，这一行或相邻行的英文要含指定译法。"""
    if len(zh_lines) != len(en_lines):
        return
    for _, right, english in load_glossary():
        if not english:
            continue
        bad = []
        for i, zh in enumerate(zh_lines):
            near = " ".join(en_lines[max(0, i - 1):i + 2]).lower()
            if norm(right) in norm(zh) and english.lower() not in near:
                bad.append(zh)
        g.check(not bad, f"{n} 「{right}」的英文用了 {english}" + (f"（没有：{bad[:3]}）" if bad else ""), f"这几行英文按术语表改成含 {english} 的译法")


def check_finalized(g):
    if not deferred(g.project):
        return True
    fix = "用已确认粗剪重跑 rc_finalize.py，保留母版口播，再更新抠像或人脸跟踪"
    record = g.load_json("_work/finalized.json", fix)
    aroll = g.need("public/aroll.mp4" if g.style == PIP_STYLE else "public/aroll_c1.mp4", fix)
    if not isinstance(record, dict) or not aroll:
        return g.check(False, "已从确认的粗剪生成包装底片", fix)
    return g.check(record.get("style") == g.style and record.get("preview") == sha256(g.dir / "preview.json")
                   and record.get("aroll") == sha256(aroll), "包装底片是本次已确认的粗剪版本", fix)


def word_limits(duration):
    # 原案例为长片。短片不靠缩短停留时间凑三组。
    return (1, max(1, math.ceil(duration / 20))) if duration < 60 else (BEHIND_MIN, BEHIND_MAX)


def pip_title(title):
    """声明用于核对实字，动画、位置、分行均交给本片。"""
    if not isinstance(title, dict) or not all(isinstance(title.get(k), str) for k in ("l1", "l2")):
        raise ValueError("片头填写 l1、l2 和 en，单行时 l2 留空串")
    a, b = title["l1"].strip(), title["l2"].strip()
    if not norm(a) or any(s in a+b for s in TEMPLATE_LEFTOVERS[:2]):
        raise ValueError("片头请填写与本片相关的中文标题")
    require_chinese(a+b)
    for key in ("top", "end"):
        x = title.get(key, 1)
        if type(x) not in (int, float) or not -math.inf < x < math.inf or (key == "end" and x <= 0):
            raise ValueError(f"片头 {key} 数值无效")
    return a, b, require_english(title.get("en"))


def clip_title(code):
    """保留原作的直接分层与 Clip 两种写法。自定义动效可用同文件 OPENING_TITLE 声明实字。"""
    code = strip_comments(code)
    tag = re.search(r"<Clip\b[^>]*?\btitle\s*=\s*\{\s*(\[[^}]*\]|[\w$]+)\s*\}", code, re.S)
    value = tag[1] if tag else "OPENING_TITLE"
    if not value.startswith("["):
        ref = re.search(r"\bconst\s+" + re.escape(value) + r"\b[^=;\n]*=\s*(\[[^\]]*\])", code, re.S)
        if not ref:
            ref = re.search(r"\bconst\s+OPENING_TITLE\b[^=;\n]*=\s*(\[[^\]]*\])", code, re.S)
        value = ref[1] if ref else ""
    if value:
        try:
            parts = ast.literal_eval(value)
        except (SyntaxError, ValueError):
            parts = None
        if isinstance(parts, list) and len(parts) == 3:
            return pip_title(dict(zip(("l1", "l2", "en"), parts)))
    direct = re.search(r"<Title\b([^>]*)>", code, re.S)
    if direct:
        return pip_title({k: s for k, _, s in re.findall(r"""\b(l1|l2|en)\s*=\s*\{?\s*(["'])(.*?)\2""", direct[1])})
    raise ValueError("Clip 的 title 需填写 [中文第一行, 第二行或空串, 手写英文]。自定义片头可在同文件用 const OPENING_TITLE 声明这三个值")


def title_end(code):
    end = re.search(r'\btitleEnd\s*=\s*\{\s*([^{}]+?)\s*\}', code)
    if not end:
        end = re.search(r'<Title\b[^>]*?\bend\s*=\s*\{\s*([^{}]+?)\s*\}', code)
    if not end and re.search(r'\bconst\s+OPENING_TITLE\b', code):
        end = re.search(r'<[\w$.]+Title\b[^>]*?\bend\s*=\s*\{\s*([^{}]+?)\s*\}', code)
        if not end:
            end = re.search(r'\bconst\s+OPENING_END(?:\s*:\s*number)?\s*=\s*([^;\n]+)', code)
    if not end:
        return TITLE_SECONDS
    value = end[1]
    if re.fullmatch(r'[a-zA-Z_$][\w$]*', value):
        const = re.search(r'\bconst\s+'+re.escape(value)+r'(?:\s*:\s*number)?\s*=\s*([\d.]+)\s*(?:;|\n|$)', code)
        if const:
            value = const[1]
    if not re.fullmatch(r'\d+\.?\d*|\.\d+', value):
        raise ValueError("无法核对标题退场位置。请把 titleEnd 或自定义片头的 OPENING_END 写为秒数或同文件数字常量")
    if not 0 < float(value) < math.inf:
        raise ValueError("请给片头留出可见的展示时间")
    return float(value)


def word_timing_problem(items, intro, duration):
    last = intro
    for row in sorted(items, key=lambda i: i["from_"]):
        start, end = row["from_"], row["to"]
        if not 0 <= start < end <= duration + 1/FPS or start < last:
            return f"「{row.get('zh','')}」{start:g}–{end:g}s，标题或上一词到 {last:g}s，片长 {duration:g}s"
        last = end
    return ""


# 和节奏检查一样只在临时入口抽样。按实际文字、字形、颜色和显示位置核对，不指定组件、分镜或动画。
OPENING_PROBE = r"""
const [a,b,hand] = __TITLE__.map((s:string)=>s.replace(/\s/g,""));
const spoken: string[][] = __SUBS__;
const report = () => {
  const loaded = new Set(Array.from(document.fonts).filter(f=>f.status==="loaded").map(f=>f.family));
  const visible = (el:Element) => {
    let opacity = 1;
    for (let e:Element|null=el; e; e=e.parentElement) {
      const s=getComputedStyle(e);
      opacity *= Number(s.opacity);
      if (s.visibility!=="visible" || s.display==="none" || opacity<.25 || s.filter.includes("opacity(0)")) return false;
      if (/^(circle|ellipse)\(0(px|%)/.test(s.clipPath)) return false;
      const inset=s.clipPath.match(/^inset\(([\d.%px ]+)/);
      if (inset) {
        const box=e.getBoundingClientRect();
        const [t,r=t,b=t,l=r]=inset[1].trim().split(/\s+/);
        const px=(v:string,n:number)=>parseFloat(v)*(v.endsWith("%")?n/100:1);
        if (px(t,box.height)+px(b,box.height)>=box.height || px(l,box.width)+px(r,box.width)>=box.width) return false;
      }
    }
    return true;
  };
  const rgba=(color:string)=>(color.match(/[\d.]+/g)||[]).map(Number);
  const white=([r,g,b,a=1]:number[])=>a>.25 && Math.min(r,g,b)>=205 && Math.max(r,g,b)-Math.min(r,g,b)<35;
  const yellow=([r,g,b,a=1]:number[])=>a>.25 && r>=170 && g>=r*.73 && g>b+18 && r>=g-10;
  const shaded=(el:Element)=>{
    for (let e:Element|null=el; e; e=e.parentElement) {
      const s=getComputedStyle(e);
      if (s.backgroundClip!=="text" || !s.backgroundImage.includes("gradient(")) continue;
      const stops=(s.backgroundImage.match(/rgba?\([^)]+\)/g)||[]).map(rgba);
      return stops.some(white) && stops.some(yellow);
    }
    return false;
  };
  let first="",second="",top=false,bottom=false;
  const line1:DOMRect[]=[], line2:DOMRect[]=[];
  const hands:{rect:DOMRect,text:string}[]=[], subs:typeof hands=[];
  for (const el of document.body.querySelectorAll("*:not(script):not(style)")) {
    const s=getComputedStyle(el);
    if (s.backgroundImage.includes("gradient(") && visible(el)) {
      const r=el.getBoundingClientRect();
      const stops=s.backgroundImage.match(/rgba?\([^)]+\)/g)||[];
      const dark=(color:string)=>/^rgba?\(\d{1,2}, \d{1,2}, \d{1,2}(?:\)|, (?:1|0\.[2-9]))/.test(color);
      if (s.backgroundImage.startsWith("linear-gradient(0deg")) stops.reverse();
      if (r.left<=30 && r.right>=1050 && r.height>=80 && stops.length>=2) {
        top ||= r.top<=30 && r.bottom>=100 && dark(stops[0]);
        bottom ||= r.bottom>=1890 && r.top<=1820 && dark(stops[stops.length-1]);
      }
    }
    const font=s.fontFamily.split(",")[0].replace(/['"]/g,"");
    if (!loaded.has(font) || !visible(el)) continue;
    for (const node of el.childNodes) {
      if (node.nodeType!==Node.TEXT_NODE) continue;
      const raw=(node.textContent||"").replace(/\s/g,"");
      const text=s.textTransform==="lowercase"?raw.toLowerCase():raw;
      if (!text) continue;
      const range=document.createRange(); range.selectNodeContents(node);
      const r=range.getBoundingClientRect();
      if (r.width<1 || r.height<12 || r.top<0 || r.bottom>1920 || r.left<0 || r.right>1080) continue;
      const fill=rgba(s.webkitTextFillColor);
      const alpha=fill[3]??1;
      if (font==="HouZun" && r.top<960 && r.height>=36) {
        if (white(fill)) {line1.push(r); first+=text;}
        if (alpha<.25 && shaded(el)) {line2.push(r); second+=text;}
      }
      if (font==="Cherolina" && r.top>=12 && r.top<960 && r.left>=12 && r.right<=1068 && r.height>=32 && parseFloat(s.fontSize)>=36 &&
          yellow(fill) && !/uppercase|capitalize/.test(s.textTransform)) {
        hands.push({rect:r,text});
      }
      if (font==="SubCN" && r.top>970 && alpha>.25) subs.push({rect:r,text});
    }
  }
  const overlap=(x:DOMRect,y:DOMRect)=>Math.min(x.right,y.right)-Math.max(x.left,y.left)>.85*Math.min(x.width,y.width) &&
      Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>.85*Math.min(x.height,y.height);
  const heads=line1.concat(line2);
  const nearby=hands.filter(({rect:r})=>heads.some(h=>Math.max(r.top-h.bottom,h.top-r.bottom)<160 &&
      Math.max(r.left-h.right,h.left-r.right)<300) && !heads.some(h=>overlap(h,r)));
  const exact=nearby.find(x=>x.text===hand);
  const script=!!exact || (nearby.length>0 && nearby.map(x=>x.text).join("")===hand);
  const letters=exact?[exact]:nearby;
  const box=script?[Math.min(...letters.map(x=>x.rect.left)),Math.min(...letters.map(x=>x.rect.top)),
                    Math.max(...letters.map(x=>x.rect.right)),Math.max(...letters.map(x=>x.rect.bottom))].map(Math.round):[];
  const separate=!line1.some(x=>line2.some(y=>overlap(x,y)));
  const line=(r:DOMRect)=>subs.filter(x=>Math.abs(x.rect.top-r.top)<6).map(x=>x.text).join("");
  const bilingual=subs.some(({rect:x})=>subs.some(({rect:y})=>y.top>=x.top+x.height*.6 && y.height<x.height &&
      spoken.some(([cn,eng])=>line(x)===cn && line(y)===eng)));
  console.warn("__TOKEN__"+[first.includes(a)||(!b&&second.includes(a)), !b||(separate&&second.includes(b)), script, top&&bottom, bilingual].map(Number).join("")+":"+box.join(","));
};
new MutationObserver(report).observe(document.body,{childList:true,subtree:true,attributes:true,characterData:true});
document.fonts.addEventListener("loadingdone",report);
"""


def check_opening_render(g, comp, title, end, frames, subs):
    """用当前工程短抽帧，检查真实挂载的字层。位置遮挡、与脸的关系仍需看原图。"""
    limit = min(frames, math.ceil(min(end, frames / FPS) * FPS))
    if not g.check(limit >= 2, "片头有可抽查的画面", "请留出能看清题字的时间"):
        return
    step = max(1, limit // 14)
    spoken = [[re.sub(r"\s+", "", line) for line in (zh, en)] for a,b,zh,en in subs
              if any(a <= i/FPS < b for i in range(0, limit, step))]
    token = secrets.token_hex(12)
    index = g.need("src/index.ts", "请恢复当前成片的渲染入口")
    if not index:
        return
    entry = index.read_text(encoding="utf-8")
    entry = re.sub(r"""(\bfrom\s*["'])\./""", r"\1../../src/", entry)
    body = OPENING_PROBE.replace("__TOKEN__", token).replace("__SUBS__", json.dumps(spoken)).replace("__TITLE__", json.dumps(title))
    probe = entry + "\n{\n" + body + "\n}\n"
    with tempfile.TemporaryDirectory(prefix="opening-",dir=g.dir) as tmp:
        rel = Path(tmp).relative_to(g.project)
        (Path(tmp)/"probe.ts").write_text(probe, encoding="utf-8")
        result = run([g.path("node_modules/.bin/remotion"), "render", rel/"probe.ts", comp, rel/"check",
                      "--sequence", f"--frames=0-{limit-1}", f"--every-nth-frame={step}", "--scale=0.25",
                      "--muted","--image-format=jpeg","--concurrency=2","--log=warn"], 300, cwd=g.project)
        output = result.stdout + result.stderr
        rows = re.findall(token + r"([01]{5})", output)
        rects = re.findall(token + r"1111[01]:(\d+),(\d+),(\d+),(\d+)", output)
        if not g.check(result.returncode==0 and rows and any((Path(tmp)/"check").glob("*.jpeg")),
                       f"{comp} 片头抽帧可读", "修正片头渲染：" + output[:500]):
            return
    labels = ["首行白色猴尊宋体","次行白至淡黄渐变猴尊宋体","与题字同屏的黄色 Cherolina 小写英文","上下黑透"]
    if spoken:
        labels.append("中文在上、英文小一号在下的口播字幕")
    absent = [label for i,label in enumerate(labels) if not any(row[i]=="1" for row in rows)]
    if not absent and not any(row.startswith("1111") for row in rows):
        absent.append("中文各行、英文手写字和上下黑透同时可见的完整片头")
    if not absent:
        if not rects:
            absent.append("手写英文的实际显示区域")
        else:
            key = comp.split("-")[0].lower()
            g.opening_boxes[key] = sorted({tuple(map(int, rect)) for rect in rects})
    g.check(not absent, f"{comp} 片头可见图层" + ("，未检出 " + "、".join(absent) if absent else ""),
            "对照片头实字、字体、颜色、停留时间、可见区域和字幕层；不要只写入配置。")


def stage_package(g):
    check_receipt(g)
    subs_files = sorted(g.path("_work").glob("*_subs.json")) if g.path("_work").is_dir() else []
    clips = [f.name.split("_")[0] for f in subs_files]
    if deferred(g.project):
        g.check(clips == ["c1"], "本条只使用同一份已确认的粗剪底片", "不要混入其他工程的旧字幕")
    if not g.check(bool(clips), "找到切片字幕 _work/<id>_subs.json", "运行 rc_finalize.py <工程> c1"):
        return
    data_path = g.need("src/data.ts", "运行 make_data.py")
    data_text = data_path.read_text(encoding="utf-8") if data_path else ""
    spec = g.load_json("_work/behind_spec.json", "写 _work/behind_spec.json") or {}
    behind_path = g.need("src/behind.ts", "运行 behind_place.py")
    behind_text = behind_path.read_text(encoding="utf-8") if behind_path else ""
    cut_subs = json.loads(g.path("_cut/subs.json").read_text(encoding="utf-8"))
    template = TEMPLATE_C1.read_text(encoding="utf-8") if TEMPLATE_C1.exists() else None
    root_path = g.need("src/Root.tsx", "工程缺 Root.tsx")
    root = root_path.read_text(encoding="utf-8") if root_path else ""
    ids = re.findall(r'<Composition\s+id="([^"]+)"', root)
    g.check(not any("示例" in i for i in ids), f"Root id 已改名（{ids}）", "把 C1-示例 改成 C1-片名")
    frames_by_clip, behind_items = {}, []
    for n in clips:
        up = n.upper()
        subs_rel = f"_work/{n}_subs.json"
        subs = g.load_json(subs_rel, "运行 rc_finalize.py") or []
        g.load_json(f"_work/{n}_segs.json", "运行 rc_finalize.py")
        if n == "c1":
            g.check(subs == cut_subs, "包装字幕与确认版气口、时间一致", "重跑 rc_finalize.py；改字要回到 script.txt")
        en = g.need(f"_work/en/{n}.txt", f"按字幕逐行写 _work/en/{n}.txt，每行：中文字幕 | English")
        pairs = [split_pair(l) for l in en.read_text(encoding="utf-8").strip().split("\n")] if en else []
        en_lines = [subtitle_english(e) for _, e in pairs]
        g.check(bool(subs) and len(en_lines) == len(subs) and all(en_lines), f"{n} 每条字幕都配有英文（{sum(map(bool, en_lines))}/{len(subs)}）", "一条字幕对应一行，写成：中文字幕 | English，不留空行或占位文字")
        stale = [f"第 {i} 行「{z}」≠「{s[2]}」" for i, ((z, _), s) in enumerate(zip(pairs, subs), 1) if z != s[2]]
        g.check(len(pairs) == len(subs) and not stale, f"{n} 英文对应当前中文字幕" + (f"（过期：{'；'.join(stale[:3])}）" if stale else ""),
                f"中文改过，英文要重翻。_work/en/{n}.txt 每行写成：当前中文字幕 | English，逐行对着中文重写后跑 make_data.py")
        check_glossary_en(g, n, [s[2] for s in subs], en_lines)
        table = ts_const(data_text, f"{up}_SUBS")
        expected = [[round(a, 3), round(b, 3), text, en] for (a, b, text), en in zip(subs, en_lines)]
        g.check(table == expected,
                f"{n} data.ts 与字幕、英文一致", "运行 make_data.py")
        dur = ts_const(data_text, f"{up}_DUR")
        if g.check(isinstance(dur, (int, float)) and dur > 0, f"{n} data.ts 有时长", "运行 make_data.py"):
            frames_by_clip[n] = math.floor(dur * FPS + 0.5)
        items = spec.get(n, []) if isinstance(spec, dict) else []
        minimum, maximum = word_limits(frames_by_clip.get(n, 0) / FPS)
        g.check(minimum <= len(items) <= maximum, f"{n} 关键词 {minimum}–{maximum} 个（现在 {len(items)}）", "在 behind_spec.json 选判断词和金句，再跑 behind_place.py")
        placed = ts_const(behind_text, f"BEHIND_{up}")
        g.check(placed is not None and [x.get("zh") for x in placed] == [x.get("zh") for x in items], f"{n} behind.ts 已按 spec 生成全部大字", "运行 behind_place.py，处理被跳过的词")
        behind_items += items
        c_rel = f"src/{up}.tsx"
        c_path = g.need(c_rel, f"重写 {c_rel}")
        if c_path:
            source = c_path.read_text(encoding="utf-8")
            code = strip_comments(source)
            left = [w for w in TEMPLATE_LEFTOVERS if w in source]
            g.check(template is not None and source.split() != template.split() and not left, f"{c_rel} 已按本片重写" + (f"（残留：{left}）" if left else ""), "按台词重写分镜，删掉模板内容")
            g.check(has_foreground(code), f"{c_rel} 有前景画面", "用 Appear 安排本片的真图或原创动效")
            try:
                intro = title_end(code)
            except ValueError as exc:
                g.check(False, f"{n} 片头退场时间无效", str(exc))
                return
            if placed and n in frames_by_clip:
                issue = word_timing_problem(placed, intro, frames_by_clip[n] / FPS)
                g.check(not issue, f"{n} 标题和关键词依次出现", issue + "。给标题留退场时间，短片可设 titleEnd={秒数}")
            check_originality(g, c_rel, source, subs)
            matte = run([sys.executable, MATTE_QA, g.project, n], timeout=1800)
            g.check(matte.returncode == 0, f"{n} 当前包装实际使用的人物层逐帧对齐、遮罩有效",
                    (matte.stderr or matte.stdout).strip()[-300:] + "。按实际时段重新抠像，核对 Clip 的 matte 设置")
        g.check(any(i.startswith(f"{up}-") for i in ids), f"Root 有 {up}-片名", f"在 Root.tsx 加 {up}-片名")
    for rel in sorted(str(p.relative_to(g.project)) for p in g.path("src").glob("*.ts*")):
        g.files.add(rel)
    tsc = g.path("node_modules/.bin/tsc")
    if g.check(pnpm_project(g.project) and tsc.exists(), "工程已安装 TypeScript", pnpm_hint(g.project)):
        r = run([tsc, "--noEmit", "-p", g.project], 300, cwd=g.project)
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[:8])
        g.check(r.returncode == 0, "tsc 通过", f"修掉这些类型错误：\n{tail}")
    check_fonts(g, clips, data_text, behind_items)
    if g.failed:
        return
    if g.path("src/fontVersion.ts").exists():
        names = re.findall(r"\"([^\"]+\.woff2)\"", g.path("src/fontVersion.ts").read_text(encoding="utf-8"))
        g.files.update(f"public/fonts/{x}" for x in names if g.path(f"public/fonts/{x}").exists())
    sources = sorted(g.files - {"_gate/review.md"})
    sources = [s for s in sources if s.startswith("src/") or s.startswith("_work/")]
    check_review(g, clips, frames_by_clip, sources)
    placed_by_clip = {n: ts_const(behind_text, f"BEHIND_{n.upper()}") or [] for n in clips}
    subs_by_clip = {n: json.loads(g.path(f"_work/{n}_subs.json").read_text(encoding="utf-8")) for n in clips}
    check_storyboard(g, clips, subs_by_clip, placed_by_clip, frames_by_clip)
    for n in clips:
        comp = next((i for i in ids if i.startswith(f"{n.upper()}-")), None)
        if comp:
            code = strip_comments(g.path(f"src/{n.upper()}.tsx").read_text(encoding="utf-8"))
            check_opening_render(g, comp, clip_title(code), title_end(code), frames_by_clip[n], ts_const(data_text, f"{n.upper()}_SUBS"))
            check_rhythm(g, n, comp, subs_by_clip[n])
    check_rounds(g)


# ---------- export ----------

def av_offset(final, aroll):
    code = ("import sys\nsys.path.insert(0, sys.argv[1])\nfrom fix_av_sync import measure\n"
            "print(measure(sys.argv[2], sys.argv[3]))")
    r = run([sys.executable, "-c", code, AV_SYNC.parent, final, aroll], 300, cwd=AV_SYNC.parent)
    if r.returncode:
        return None, (r.stderr.strip().splitlines() or ["测量失败"])[-1]
    try:
        return float(r.stdout.strip().splitlines()[-1]), None
    except (ValueError, IndexError):
        return None, "测量没有输出"


def parse_mp4_args(values, clips):
    mapping = {}
    for value in values or []:
        if "=" in value and value.split("=", 1)[0] in clips:
            k, v = value.split("=", 1)
            mapping[k] = v
        elif len(clips) == 1:
            mapping[clips[0]] = value
    return mapping


def check_delivery(g, stamps):
    # 新工程的最终问题同时说明高清交付，accept 已封存原话。旧工程沿用独立导出授权。
    if not deferred(g.project):
        check_confirmation(g, "_gate/user_confirmed_export.txt", stamps["accept"])
    else:
        check_confirmation(g, "_gate/user_confirmed_package.txt", stamps["package"])
        later = g.path("_gate/user_confirmed_export.txt")
        if later.exists() and mtime(later) > mtime(g.path("_gate/accept.json")):
            check_confirmation(g, "_gate/user_confirmed_export.txt", stamps["accept"])


def stage_export(g, stamps, mp4_args):
    check_delivery(g, stamps)
    is_pip = g.style == PIP_STYLE
    clips = ["main"] if is_pip else sorted(f.name.split("_")[0] for f in g.path("_work").glob("*_subs.json"))
    mapping = parse_mp4_args(mp4_args, clips)
    if not g.check(set(mapping) == set(clips), f"每条切片都给了成片（{sorted(mapping)}/{clips}）", "加参数：--mp4 <成片>；多条用 --mp4 c1=a.mp4 --mp4 c2=b.mp4"):
        return {}
    data_text = "" if is_pip else g.path("src/data.ts").read_text(encoding="utf-8")
    confirm = g.path("_gate/user_confirmed_export.txt")
    newest = max([mtime(g.dir / "accept.json")] + [mtime(g.path(f)) for f in stamps["package"]["files"]] + ([mtime(confirm)] if confirm.exists() else []))
    external = {}
    rounds = committed_rounds(g.project)
    shots = rounds[-1].get("opening", {}) if rounds else {}
    for n, value in mapping.items():
        mp4 = Path(value).expanduser().resolve()
        if not g.check(mp4.is_file() and mp4.stat().st_size > 0, f"{n} 成片存在：{mp4}", "先运行 export.sh"):
            continue
        if deferred(g.project):
            physical_source = g.path("public/aroll.mp4" if is_pip else f"public/aroll_{n}.mp4")
            if not g.check(sha256(mp4) != sha256(physical_source), f"{n} 交付文件已经包装",
                           "请交付正式包装的成片，不能用口播底片代替"):
                continue
        external[n] = mp4
        shot = shots.get(n)
        box = stamps["package"].get("opening_boxes", {}).get(n)
        g.check(shot and box and opening_style.visible_ink(mp4, second=shot["at"], box=box, reference=g.path(shot["file"])),
                f"{n} 成片与同一时刻审片图的浅金笔画位置相符",
                "核对交付文件与审片帧。检查艺术字是否被挡、错色或没导出，必要时选可辨的时点重新复查")
        g.check(mtime(mp4) > newest, f"{n} 成片晚于最新包装和导出确认", "改过内容后要重新导出")
        info = run(["ffprobe", "-v", "error", "-count_packets", "-show_streams", "-of", "json", mp4], 600).stdout
        try:
            streams = json.loads(info)["streams"]
        except (ValueError, KeyError):
            streams = []
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        g.check((video.get("width"), video.get("height")) == (1080, 1920), f"{n} 分辨率 1080×1920（现在 {video.get('width')}×{video.get('height')}）", "用 export.sh 按原生分辨率导出")
        g.check(video.get("r_frame_rate") == "30/1" and video.get("avg_frame_rate") == "30/1", f"{n} 帧率 30fps（现在 {video.get('avg_frame_rate')}）", "用 export.sh 重新导出")
        if is_pip:
            want = pip_config_frames(g.project)
        else:
            dur = ts_const(data_text, f"{n.upper()}_DUR")
            want = math.floor(dur * FPS + 0.5) if isinstance(dur, (int, float)) else None
        got = int(video.get("nb_read_packets", -1))
        g.check(got == want, f"{n} 帧数等于 Composition（{got}/{want}）", "重新导出，或运行 sync_duration.py 后重过 package")
        colors = (video.get("color_space"), video.get("color_transfer"), video.get("color_primaries"))
        g.check(colors == ("bt709", "bt709", "bt709"), f"{n} BT.709（现在 {colors}）", "用 export.sh（--color-space=bt709）重新导出")
        if not g.check(audio is not None, f"{n} 有音轨", "重新导出并带上人声"):
            continue
        decode = run(["ffmpeg", "-v", "error", "-xerror", "-i", mp4, "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], 3600)
        g.check(decode.returncode == 0 and not decode.stderr.strip(), f"{n} 整条解码无错误", "重新导出；报错摘要：" + decode.stderr.strip()[:200])
        lufs, peak = measure_loudness(mp4)
        g.check(lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX, f"{n} 响度 {LUFS_MIN} 到 {LUFS_MAX} LUFS（现在 {lufs}）", "调整人声或 BGM 音量后重新导出")
        g.check(peak is not None and peak <= PEAK_MAX, f"{n} 峰值 ≤{PEAK_MAX} dBFS（现在 {peak}）", "压低峰值后重新导出")
        aroll_rel = "public/aroll.mp4" if is_pip else f"public/aroll_{n}.mp4"
        aroll = g.need(aroll_rel, "运行 rc_finalize.py")
        if aroll:
            offset, err = av_offset(mp4, aroll)
            shown = "无法测量" if offset is None else f"{offset * 1000:+.1f} ms"
            g.check(offset is not None and abs(offset) <= AV_OFFSET_MAX, f"{n} 音画偏移 ≤10 ms（{shown}）", "用 export.sh 重新导出；" + (err or "不要手改音轨"))
    return external


# ---------- 阅读回执 ----------

def case_sources(style, case):
    if not case or Path(case).name != case or not re.match(r"^0[1-5]-", case):
        return []
    if style == PIP_STYLE:
        return sorted((PIP_CASES / case / "src/scenes").glob("*.tsx"))
    return sorted((ROOT / "cases" / case / "src").glob("C*.tsx"))


def receipt_docs(stage, case, style=BEHIND_STYLE):
    docs = list(PIP_RECEIPT_DOCS if stage == "package" and style == PIP_STYLE else RECEIPT_DOCS.get(stage, []))
    if stage == "package" and case:
        found = case_sources(style, case)
        docs += [str(found[0].relative_to(ROOT))] if found else []
    return docs


def cmd_receipt(project, stage, case):
    if stage not in RECEIPT_DOCS:
        print(f"❌ {stage} 阶段不需要阅读回执")
        return 2
    style = project_style(project)
    if stage == "package":
        require_previous(project, "package")
    if stage == "package" and not case_sources(style, case):
        names = "、".join(p.name for p in sorted((PIP_CASES if style == PIP_STYLE else ROOT / "cases").glob("0*")))
        print(f"❌ package 要用 --case 选一个案例：{names}")
        return 2
    rng = secrets.SystemRandom()
    items = []
    for rel in receipt_docs(stage, case, style):
        path = ROOT / rel
        if not path.is_file():
            print(f"❌ 缺文档：{rel}")
            return 1
        lines = path.read_text(encoding="utf-8").splitlines()
        pool = [i for i, l in enumerate(lines, 1) if len(norm(l)) >= RECEIPT_MIN_CHARS]
        items.append({"doc": rel, "sha256": sha256(path), "lines": sorted(rng.sample(pool, min(RECEIPT_LINES, len(pool))))})
    out = project / "_gate/receipts"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stage}.challenge.json").write_text(json.dumps({"stage": stage, "case": case, "style": style, "items": items}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / f"{stage}.md").unlink(missing_ok=True)
    print(f"读完下面的文档，把每行内容写进 {out / (stage + '.md')}，格式：- 文档路径:行号: 这一行写了什么")
    for item in items:
        print(f"{item['doc']}: {', '.join(map(str, item['lines']))}")
    return 0


def check_receipt(g):
    rel = f"_gate/receipts/{g.stage}.challenge.json"
    fix = f"运行 python3 tools/gate.py receipt {g.project} {g.stage}" + (" --case <案例>" if g.stage == "package" else "") + "，读文档后写回执"
    challenge = g.load_json(rel, fix)
    answer = g.need(f"_gate/receipts/{g.stage}.md", fix)
    if not challenge or not answer:
        return None
    if g.stage == "package":
        g.check(challenge.get("style", BEHIND_STYLE) == g.style, f"阅读回执对应当前风格 {g.style}", fix)
    text = answer.read_text(encoding="utf-8")
    for item in challenge.get("items", []):
        path = ROOT / item["doc"]
        if not g.check(path.is_file() and sha256(path) == item["sha256"], f"回执文档未变：{item['doc']}", fix):
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        wrong = []
        for n in item["lines"]:
            m = re.search(rf"^\s*[-*]?\s*{re.escape(item['doc'])}:{n}[:：]\s*(.+)$", text, re.M)
            said = norm(m.group(1)) if m else ""
            if SequenceMatcher(None, said, norm(lines[n - 1]), autojunk=False).ratio() < RECEIPT_MIN_RATIO:
                wrong.append(n)
        g.check(not wrong, f"回执内容正确：{item['doc']}" + (f"（第 {wrong} 行不对）" if wrong else ""), "打开文档读对应行，按原意写回")
    return challenge


# ---------- 内容质量 ----------

def column(head, name):
    return next((i for i, c in enumerate(head) if name in c), None)


def opening_parts(body):
    parts = re.split(r"^###\s+.+$", body, flags=re.M)[1:] or [body]
    found = []
    for first, part in zip(opening_quotes(body), parts):
        payoff = re.search(r"兑现句[:：]\s*[「“\"](.+?)[」”\"]", part)
        found.append({"first": first, "payoff": payoff.group(1) if payoff else ""})
    return found


def check_plan_quality(g, sec, transcript):
    """只检查确实选用的分析项。原片已经顺畅时不强求增加角度、重排或改词。"""
    for name, required in (("候选角度", ("角度", "结论", "理由")), ("观众动作", ("动作", "回答", "原话"))):
        if not sec.get(name):
            continue
        head, rows = table_rows(sec[name])
        cols = [column(head, key) for key in required]
        if not g.check(rows and None not in cols and all(len(row) > max(cols) for row in rows),
                       f"{name}表头和内容齐全", "表头写 " + "、".join(required)):
            continue
        a, b, c = cols
        g.check(all(norm(row[a]) and norm(row[b]) and norm(row[c]) for row in rows),
                f"{name}有具体依据", "只保留实际分析过的内容")
        if name == "候选角度":
            g.check(len({norm(row[a]) for row in rows}) == len(rows), "候选角度互不重复", "合并同一个角度")
        else:
            g.check(all(norm(row[c]) in transcript for row in rows), "观众动作引用了真实原话", "对照录音和逐字稿")
    for i, item in enumerate(opening_parts(sec.get("开头", "")), 1):
        if item["payoff"]:
            said = norm(item["payoff"])
            g.check(bool(said) and said in transcript, f"开头 {i} 兑现句在逐字稿里", "写 兑现句：「逐字稿原话」")
        if STOCK.search(item["first"]):
            g.warn(f"开头 {i} 有常见套话，结合原片判断是否影响理解和停留")


def check_payoff(g, plan_text, subs, rows):
    parts = opening_parts(sections(plan_text).get("开头", ""))
    shown = norm("".join(s[2] for s in subs))
    spoken = norm("".join(t["t"] for row in rows for t in row if t["keep"]))
    used = next((o for o in parts if norm(o["first"]) and (shown.startswith(norm(o["first"])[:OPENING_MATCH_CHARS]) or spoken.startswith(norm(o["first"])[:OPENING_MATCH_CHARS]))), None)
    if not used or not used["payoff"]:
        return
    at = shown.find(norm(used["payoff"]))
    if at < 0:   # 兑现句引的是逐字稿，字幕可能用 字{改字} 校过：按词映射回字幕位置
        spoken_at = spoken.find(norm(used["payoff"]))
        if spoken_at >= 0:
            heard = seen = 0
            for t in (t for row in rows for t in row if t["keep"]):
                if heard + len(norm(t["t"])) > spoken_at:
                    at = seen
                    break
                heard += len(norm(t["t"]))
                seen += len(norm(t["show"]))
    when, pos = None, 0
    if at >= 0:
        for s in subs:
            pos += len(norm(s[2]))
            if pos > at:
                when = s[0]
                break
    g.check(when is not None, f"粗剪保留了计划承诺的兑现句（实际 {when}）", "检查是否误删关键内容，核对原话和字幕")


# ---------- 分镜 ----------

def beat_time(text):
    m = re.fullmatch(r"\s*([\d.]+)\s*s?\s*[-–~到]\s*([\d.]+)\s*s?\s*", text)
    return (float(m.group(1)), float(m.group(2))) if m else None


def window_text(subs, a, b):
    return norm("".join(s[2] for s in subs if s[1] >= a and s[0] <= b))


def beat_matches(spoken, subs, span, tolerance=1):
    a, b = span
    if re.match(r"^\s*无(?:台词|对白)(?:$|[\s，,.:。…：、（(])", spoken):
        return not any(start < b and end > a for start, end, *_ in subs)
    spoken = norm(spoken)
    return bool(spoken) and spoken in window_text(subs, a-tolerance, b+tolerance)


def is_subsequence(word, text):
    it = iter(text)
    return all(c in it for c in word)


def keyword_table(sec, clip):
    key = f"{clip} 关键词"
    if key in sec:
        return table_rows(sec[key])
    # 旧工程按同一条目的完整表头识别。多张候选表时不猜测。
    matches = []
    for heading, body in sec.items():
        if heading.startswith(f"{clip} "):
            head, rows = table_rows(body)
            if head == ["词", "时间", "原话", "判断理由"]:
                matches.append((head, rows))
    return matches[0] if len(matches) == 1 else ([], [])


def check_storyboard(g, clips, subs_by_clip, placed_by_clip, frames_by_clip):
    fix = "写 _gate/storyboard.md：每条 ## c1 下放表格（时间 | 口播 | 画面 | 画面比耳朵多给了什么），## c1 关键词 下放表格（词 | 时间 | 原话 | 判断理由）"
    p = g.need("_gate/storyboard.md", fix)
    if not p:
        return
    text = p.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "分镜没有占位内容", fix)
    sec = sections(text)
    for n in clips:
        subs = subs_by_clip[n]
        dur = frames_by_clip.get(n, 0) / FPS
        head, rows = table_rows(sec.get(n, ""))
        cols = [column(head, x) for x in ("时间", "口播", "画面", "多给")]
        if not g.check(None not in cols, f"{n} 分镜表头完整", fix):
            continue
        t, say, vis, gain = cols
        need = max(BEAT_MIN, math.ceil(dur / BEAT_SECONDS))
        g.check(len(rows) >= need, f"{n} 分镜 ≥{need} 拍（现在 {len(rows)}）", "按台词补全分镜")
        answers, repeat, empty, offbeat, bad_time = [], [], [], [], []
        for row in rows:
            span = beat_time(row[t])
            if not span or span[0] >= span[1] or span[1] > dur + 0.5:
                bad_time.append(row[t])
                continue
            spoken, visual, answer = norm(row[say]), norm(row[vis]), norm(row[gain])
            if not beat_matches(row[say], subs, span):
                offbeat.append(row[t])
            if not visual or visual == spoken:
                repeat.append(row[t])
            if not answer or answer in {spoken, visual}:
                empty.append(row[t])
            answers.append(answer)
        g.check(not bad_time, f"{n} 分镜时间有效" + (f"（{bad_time[:3]}）" if bad_time else ""), "时间写成 12.0-15.5，且不超过片长")
        g.check(not offbeat, f"{n} 每拍口播对得上该时段字幕" + (f"（{offbeat[:3]}）" if offbeat else ""), "从该时段字幕逐字引用")
        g.check(not repeat, f"{n} 画面不是字幕复述" + (f"（{repeat[:3]}）" if repeat else ""), "写观众看到的东西，不要把台词再打一遍")
        g.check(not empty, f"{n} 每拍回答了画面多给什么" + (f"（{empty[:3]}）" if empty else ""), "写清耳朵听不到、画面补上的信息")
        g.check(len(set(answers)) == len(answers), f"{n} 各拍回答不重复", "按每拍实际内容分别写")
        word_head, word_rows = keyword_table(sec, n)
        w, why = column(word_head, "词"), column(word_head, "理由")
        for item in placed_by_clip.get(n, []):
            zh = norm(item.get("zh", ""))
            spoken = window_text(subs, item.get("from_", 0) - 3, item.get("to", 0) + 0.5)
            g.check(zh and is_subsequence(zh, spoken), f"{n} 关键词「{item.get('zh')}」来自该时段口播", "从这段台词里取判断词，或调整出现时间")
            row = next((x for x in word_rows if w is not None and w < len(x) and norm(x[w]) == zh), None)
            g.check(row and why is not None and why < len(row) and len(norm(row[why])) >= ANSWER_MIN_CHARS, f"{n} 关键词「{item.get('zh')}」写了判断理由", "说明它为什么是判断词")


# ---------- 节奏 ----------

def static_runs(frames, size, limit, offset=TITLE_SECONDS, upper=()):
    """连续静止段 [(起秒, 止秒)]，成片时间（已跳过开头标题）。"""
    runs, start = [], None
    for i, (a, b) in enumerate(zip(frames, frames[1:])):
        still = sum(abs(x - y) for x, y in zip(a, b)) / size < limit
        if still and upper:
            top, following = upper[i], upper[i+1]
            still = len(top) == len(following) and (not top or
                    sum(d for x,y in zip(top, following) if (d := abs(x-y)) > 8) / len(top) < limit)
        if still and start is None:
            start = i
        if not still and start is not None:
            runs.append((start, i))
            start = None
    if start is not None:
        runs.append((start, len(frames) - 1))
    return [(offset + a / RHYTHM_FPS, offset + b / RHYTHM_FPS) for a, b in runs]


def hold_reason_problem(reason, spoken):
    """静止理由是否具体：够长、引了这段字幕原话（这段有字幕时）、去掉引文和套话后还有自己的判断。返回问题或 None。"""
    text = norm(reason)
    if len(text) < HOLD_REASON_MIN:
        return f"理由不足 {HOLD_REASON_MIN} 字"
    own = text
    if len(spoken) >= HOLD_QUOTE_MIN:
        match = SequenceMatcher(None, text, spoken, autojunk=False).find_longest_match(0, len(text), 0, len(spoken))
        if match.size < HOLD_QUOTE_MIN:
            return f"没有引用这个时间段的字幕原话（至少连续 {HOLD_QUOTE_MIN} 字）"
        while match.size >= HOLD_QUOTE_MIN:
            own = own[:match.a] + own[match.a + match.size:]
            match = SequenceMatcher(None, own, spoken, autojunk=False).find_longest_match(0, len(own), 0, len(spoken))
    own = HOLD_GENERIC.sub("", own)
    if len(own) < HOLD_OWN_MIN:
        return "理由是套话，没说清这一段为什么该停住"
    return None


def check_static(g, n, runs, soft, subs, label=""):
    """静止不再是硬门槛：超过软阈值的每一段都要在 review.md「## 静止段」写针对这个时间段的理由，写了就只报警告。"""
    long_runs = [(a, b) for a, b in runs if b - a > soft]
    if not long_runs:
        g.check(True, f"{n} 包装没有超过软阈值 {soft:g}s 的静止段{label}")
        return []
    review = g.path("_gate/review.md")
    head, rows = table_rows(sections(review.read_text(encoding="utf-8")).get("静止段", "")) if review.is_file() else ([], [])
    c, t, why = column(head, "切片"), column(head, "时间"), column(head, "理由")
    written = []
    for row in rows if None not in (c, t, why) else []:
        span = beat_time(row[t]) if len(row) > max(c, t, why) else None
        if span and row[c].strip().lower() == n:
            written.append((span, row[why]))
    reasons = [norm(r) for _, r in written]
    reviewed = []
    for a, b in long_runs:
        span = f"{a:g}-{b:g}"
        fix = (f"先判断这一段该不该动：该动就加动作或换图；该停住就在 _gate/review.md 的「## 静止段」表（切片 | 时间段 | 理由）加一行 | {n} | {span} | 理由 |，"
               f"理由要引这段字幕原话并说清为什么停住是对的")
        row = next((r for (x, y), r in written if abs(x - a) <= HOLD_RANGE_TOLERANCE and abs(y - b) <= HOLD_RANGE_TOLERANCE), None)
        if not g.check(row is not None, f"{n} 静止段 {span}s（{b - a:g}s，软阈值 {soft:g}s{label}）写了理由", fix):
            continue
        problem = hold_reason_problem(row, window_text(subs, a, b))
        if not g.check(problem is None and reasons.count(norm(row)) == 1, f"{n} 静止段 {span}s 的理由具体" + (f"（{problem or '和别的静止段理由重复'}）"), fix):
            continue
        g.warn(f"{n} 静止段 {span}s（{b - a:g}s）超过软阈值 {soft:g}s{label}，理由：{row.strip()}")
        reviewed.append((a,b))
    return reviewed


def rhythm_metrics(folder, intro=TITLE_SECONDS):
    names = sorted(Path(folder).glob("*.jpeg"))
    if not names:
        return None
    raw = subprocess.run(["ffmpeg", "-v", "error", "-framerate", str(RHYTHM_FPS), "-pattern_type", "glob", "-i", "*.jpeg", "-vf",
                          f"crop=iw:ih*630/1920:0:ih*110/1920,scale={RHYTHM_W}:{RHYTHM_H},format=gray", "-f", "rawvideo", "-"],
                         cwd=folder, capture_output=True).stdout
    size = RHYTHM_W * RHYTHM_H
    # 解码失败或短于开头时不再直接给满分。
    if len(raw) < size or len(raw) % size:
        return None
    skip = max(0, min(math.ceil(intro * RHYTHM_FPS), len(raw) // size - 2))
    frames = [raw[i:i + size] for i in range(skip * size, len(raw), size)]
    if len(frames) < 2:
        return None
    ink = [sum(x > INK_LEVEL for x in f) / size for f in frames]
    runs = static_runs(frames, size, STATIC_DIFF, skip / RHYTHM_FPS)
    return {"present": round(sum(i >= PRESENT_INK for i in ink) / len(ink), 3), "crowded": round(sum(i >= CROWD_INK for i in ink) / len(ink), 3),
            "static": max((b - a for a, b in runs), default=0.0), "runs": runs, "samples": len(frames)}


def check_rhythm(g, n, comp, subs):
    remotion = g.path("node_modules/.bin/remotion")
    if not g.check(pnpm_project(g.project) and remotion.exists(), f"{n} 能渲染包装层", pnpm_hint(g.project)):
        return
    tmp = g.path("_gate/rhythm_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        r = run([remotion, "render", "src/index.ts", comp, f"_gate/rhythm_tmp/{n}", "--sequence", f"--every-nth-frame={FPS // RHYTHM_FPS}", "--image-format=jpeg",
                 "--scale=0.25", "--muted", "--concurrency=4", '--props={"overlayOnly":true}', "--log=error"], 3600, cwd=g.project)
        intro = title_end(strip_comments(g.path(f"src/{n.upper()}.tsx").read_text(encoding="utf-8")))
        m = rhythm_metrics(tmp / n, min(intro, TITLE_SECONDS)) if r.returncode == 0 else None
        if not g.check(m is not None, f"{n} 包装层渲染成功", "修掉渲染错误：" + (r.stderr or r.stdout).strip()[:200]):
            return
        check_static(g, n, m["runs"], BEHIND_STATIC_SOFT, subs)
        g.check(m["present"] >= PRESENT_MIN, f"{n} 包装出现占比 ≥{PRESENT_MIN}（现在 {m['present']}）", "补上半区母题和真图")
        g.check(m["crowded"] <= CROWD_MAX, f"{n} 过满帧占比 ≤{CROWD_MAX}（现在 {m['crowded']}）", "减少同屏元素，上方少字")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------- 反模板 ----------

def code_tokens(code):
    return re.findall(r'"[^"\n]*"|[A-Za-z_]\w*|\d+\.?\d*|[^\s\w]', strip_comments(code))


def shingles(tokens):
    return {tuple(tokens[i:i + SHINGLE]) for i in range(max(0, len(tokens) - SHINGLE + 1))}


def check_originality(g, rel, source, subs):
    mine = shingles(code_tokens(source))
    refs = ([TEMPLATE_C1] if TEMPLATE_C1.exists() else []) + sorted(ROOT.glob("cases/*/src/C*.tsx"))
    worst, worst_name = 0.0, ""
    own_text = norm("".join(s[2] for s in subs))
    lines = g.path("_cut/lines.tsv")
    if lines.exists():
        own_text += norm(lines.read_text(encoding="utf-8"))
    mine_copy = set(re.findall(r"[一-鿿]{4,}", strip_comments(source)))
    reused = set()
    for ref in refs:
        code = ref.read_text(encoding="utf-8")
        other = shingles(code_tokens(code))
        common = len(mine & other)
        jac, contain = common / max(1, len(mine | other)), common / max(1, len(mine))
        if max(jac / SIM_JACCARD, contain / SIM_CONTAIN) > worst:
            worst, worst_name = max(jac / SIM_JACCARD, contain / SIM_CONTAIN), f"{ref.parent.parent.name}（Jaccard {jac:.2f}，被包含 {contain:.2f}）"
        if ref != TEMPLATE_C1:
            reused |= {x for x in mine_copy & set(re.findall(r"[一-鿿]{4,}", strip_comments(code))) if x not in own_text}
    g.check(worst < 1, f"{rel} 不是模板或案例的近似复制" + (f"：{worst_name}" if worst >= 1 else ""), "按这条台词重写分镜，不要改几个字照搬")
    g.check(not reused, f"{rel} 没有沿用案例文案" + (f"（{sorted(reused)[:3]}）" if reused else ""), "屏幕文字要来自这条内容")
    code = strip_comments(source)
    tags = Counter(t for t in re.findall(r"<([A-Z]\w*)", code) if t not in SCAFFOLD)
    recurring = any(v >= 2 for v in tags.values())
    specific = any(t not in GENERIC for t in tags)
    if not (recurring and specific):
        g.warn(f"{rel} 未识别到重复使用的专属图形。连播检查画面与原话的关系和镜头衔接，不必为次数拆开连续动作。")


# ---------- 审片轮次 ----------

def src_digest(project):
    h = hashlib.sha256()
    assets = package_assets(project)
    # 圆窗从 src 外直接读取字幕，改译文也要重新审片。
    if (project / "_work/subtitles.json").is_file():
        assets.add("_work/subtitles.json")
    for rel in sorted(assets):
        h.update(rel.encode("utf-8") + sha256(project / rel).encode())
    return h.hexdigest()


def current_sheets(project):
    if project_style(project) == PIP_STYLE:
        return sorted((project / "_work/qa").glob("sheet_*.jpg")) if (project / "_work/qa").is_dir() else []
    return sorted((project / "out/seq").glob("sheet_*.jpg")) if (project / "out/seq").is_dir() else []


def sheet_digest(sheets):
    h = hashlib.sha256()
    for f in sheets:
        h.update(f.name.encode("utf-8") + sha256(f).encode())
    return h.hexdigest()


def committed_rounds(project):
    rounds, n = [], 1
    while (project / f"_gate/rounds/round-{n}/round.json").is_file():
        rounds.append(json.loads((project / f"_gate/rounds/round-{n}/round.json").read_text(encoding="utf-8")))
        n += 1
    return rounds


def stamp_code(sheet, code, out, sheet_w=SHEET_W, sheet_h=SHEET_H):
    """把两位视觉码烧进联系表副本的随机位置：读不出图就过不了这一轮。"""
    scale, rows = 10, []
    glyphs = [DIGITS[int(c)].split() for c in code]
    for y in range(7):
        rows.append("0".join(g[y] for g in glyphs))
    w, h = len(rows[0]) * scale + 40, 7 * scale + 40
    pixels = bytearray(b"\x00" * (w * h))
    for y, row in enumerate(rows):
        for x, c in enumerate(row):
            if c == "1":
                for yy in range(20 + y * scale, 20 + (y + 1) * scale):
                    pixels[20 + x * scale + yy * w:20 + (x + 1) * scale + yy * w] = b"\xff" * scale
    badge = out.with_suffix(".pgm")
    badge.write_bytes(f"P5\n{w} {h}\n255\n".encode() + bytes(pixels))
    rng = secrets.SystemRandom()
    x, y = rng.randrange(0, sheet_w - w), rng.randrange(0, sheet_h - h)
    r = run(["ffmpeg", "-v", "error", "-y", "-i", sheet, "-i", badge, "-filter_complex", f"overlay={x}:{y}", "-q:v", "3", out], 60)
    badge.unlink(missing_ok=True)
    return r.returncode == 0


def build_compare(project, case, out):
    """本片和所选案例各取 6 帧并排。案例没有原片，用 prepare_case 的占位口播渲染。"""
    frames = sorted(p for d in (project / "out/seq").iterdir() if d.is_dir() for p in d.glob("*.jpeg"))
    if not frames:
        return "没有 review.sh 渲染的帧"
    tmp = project / "_gate/case_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        shutil.copy2(ROOT / "cases/prepare_case.py", tmp / "prepare_case.py")
        shutil.copytree(ROOT / "cases" / case, tmp / "case", ignore=shutil.ignore_patterns("node_modules", "out"))
        r = run([sys.executable, "prepare_case.py", "case"], 600, cwd=tmp)
        if r.returncode:
            return "案例占位文件生成失败：" + r.stderr.strip()[-160:]
        (tmp / "case/node_modules").symlink_to((project / "node_modules").resolve())
        root = (tmp / "case/src/Root.tsx").read_text(encoding="utf-8")
        data = (tmp / "case/src/data.ts").read_text(encoding="utf-8")
        comp = re.search(r'id="(C\d+-[^"]+)"', root)
        dur = re.search(r"C\d+_DUR = ([\d.]+)", data)
        if not comp or not dur:
            return "案例没有 Composition 或时长"
        nth = max(1, int(float(dur.group(1)) * FPS / 6))
        r = run([tmp / "case/node_modules/.bin/remotion", "render", "src/index.ts", comp.group(1), "rf_frames", "--sequence", f"--every-nth-frame={nth}",
                 "--image-format=jpeg", "--scale=0.3", "--muted", "--concurrency=4", "--log=error"], 1800, cwd=tmp / "case")
        theirs = sorted((tmp / "case/rf_frames").glob("*.jpeg"))
        if r.returncode or not theirs:
            return "案例渲染失败：" + (r.stderr or r.stdout).strip()[:160]
        return tile_compare(frames, theirs, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def tile_compare(frames, theirs, out):
    pick = lambda items: [items[int(i * len(items) / 6)] for i in range(6)]
    chosen = pick(frames) + pick(theirs)
    args = ["ffmpeg", "-v", "error", "-y"]
    for f in chosen:
        args += ["-i", f]
    chains = "".join(f"[{i}:v]scale=270:480,setsar=1[v{i}];" for i in range(12))
    chains += "".join(f"[v{i}]" for i in range(6)) + "hstack=6[a];" + "".join(f"[v{i}]" for i in range(6, 12)) + "hstack=6[b];[a][b]vstack[out]"
    r = run(args + ["-filter_complex", chains, "-map", "[out]", "-frames:v", "1", "-q:v", "3", out], 120)
    return None if r.returncode == 0 else "拼图失败：" + r.stderr.strip()[:160]


def link_tree(src, dst, skip=()):
    """用硬链接铺一份目录（同盘不占空间），跨盘时退回复制。"""
    for f in src.rglob("*"):
        rel = f.relative_to(src)
        if str(rel) in skip or not f.is_file():
            continue
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(f.resolve(), target)
        except OSError:
            shutil.copy2(f, target)


def placeholder_aroll(path, frames):
    return run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x3a3f4a:s=270x480:r=30", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                "-frames:v", frames, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", path], 300)


def build_compare_pip(project, case, out):
    """本片 QA 帧和圆窗案例各取 6 帧并排。案例没有原片，口播用纯色占位。"""
    frames = sorted((project / "_work/qa").glob("[0-9]*.jpg"))
    if not frames:
        return "没有 qa.mjs 渲染的帧"
    source = PIP_CASES / case
    tmp = project / "_gate/case_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        tmp.mkdir(parents=True)
        shutil.copytree(source, tmp / "case", ignore=shutil.ignore_patterns("node_modules", "out", "aroll.mp4"))
        count = pip_config_frames(tmp / "case")
        if not count:
            return "案例 config.ts 没有 DURATION_FRAMES"
        public = tmp / "case/public"
        link_tree(PIP_PACK / "assets/sfx", public / "sfx")
        (public / "fonts").mkdir(parents=True, exist_ok=True)
        shutil.copy2(PIP_PACK / "assets/fonts/Cherolina.otf", public / "fonts/Cherolina.otf")
        if placeholder_aroll(public / "aroll.mp4", count).returncode:
            return "案例占位口播生成失败"
        (tmp / "case/node_modules").symlink_to((project / "node_modules").resolve())
        nth = max(1, count // 6)
        r = run([tmp / "case/node_modules/.bin/remotion", "render", "src/index.ts", "Main", "rf_frames", "--sequence", f"--every-nth-frame={nth}",
                 "--image-format=jpeg", "--scale=0.3", "--muted", "--concurrency=4", "--log=error"], 1800, cwd=tmp / "case")
        theirs = sorted((tmp / "case/rf_frames").glob("*.jpeg"))
        if r.returncode or len(theirs) < 6:
            return "案例渲染失败：" + (r.stderr or r.stdout).strip()[:160]
        return tile_compare(frames, theirs, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def round_begin(project, final):
    g = Gate(project, "package")
    _, stamps = check_chain(g)
    if stamps is None or not check_packaging(g):
        return 1
    if not g.check(pnpm_project(project), "案例和工程共用锁定的 pnpm 依赖", pnpm_hint(project)):
        return 1
    sheets = current_sheets(project)
    is_pip = project_style(project) == PIP_STYLE
    tool = "qa.mjs" if is_pip else "review.sh"
    if not g.check(bool(sheets), f"有 {tool} 生成的联系表", "先运行 node qa.mjs range 0 <片长秒> 2" if is_pip else "先运行 review.sh"):
        return 1
    rounds = committed_rounds(project)
    n = len(rounds) + 1
    src, sheet = src_digest(project), sheet_digest(sheets)
    if rounds and rounds[-1]["defects"]:
        g.check(src != rounds[-1]["src"], f"第 {n} 轮已修改上一轮发现的问题", "先修复，再开始下一轮")
        g.check(sheet != rounds[-1]["sheets"], f"第 {n} 轮联系表已更新", f"改完重跑 {tool}")
    if final:
        g.check(n >= MIN_ROUNDS, f"最终轮至少是第 {MIN_ROUNDS} 轮（现在第 {n} 轮）", "先逐张审片并提交检查结果")
    challenge = project / "_gate/receipts/package.challenge.json"
    case = json.loads(challenge.read_text(encoding="utf-8")).get("case") if challenge.exists() else None
    if final:
        g.check(bool(case), "已通过 package 回执选定对照案例", f"运行 python3 tools/gate.py receipt {project} package --case <案例>")
    if g.failed:
        return 1
    folder = project / f"_gate/rounds/round-{n}"
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "look").mkdir(parents=True)
    codes = {}
    for s in sheets:
        code = f"{secrets.randbelow(100):02d}"
        if not g.check(stamp_code(s, code, folder / "look" / s.name, *((PIP_SHEET_W, PIP_SHEET_H) if is_pip else (SHEET_W, SHEET_H))), f"生成看图材料：{s.name}", "检查 ffmpeg"):
            return 1
        salt = secrets.token_hex(8)
        codes[s.name] = {"salt": salt, "sha256": hashlib.sha256((salt + code).encode()).hexdigest()}
    if final:
        err = (build_compare_pip if is_pip else build_compare)(project, case, folder / "compare.jpg")
        if not g.check(err is None, f"生成与案例 {case} 的并排对比", err or ""):
            return 1
    (folder / "open.json").write_text(json.dumps({"n": n, "final": final, "case": case, "src": src, "sheets": sheet, "codes": codes}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"✅ 第 {n} 轮已开。用能看图的工具逐张打开 {folder / 'look'}" + ("，再看 compare.jpg（上排本片，下排案例）" if final else ""))
    print(f"写 {folder / 'round.md'}：看图工具：<工具名> / ## 视觉码（- sheet_c1_0.jpg=两位数）/ ## 缺陷（表头 时间 | 帧 | 问题 | 修复）。没发现问题时改写 ## 复查（表头 时间 | 帧 | 检查结果），记录真实画面。" + (" / ## 对比（版式 字号 密度 动效 画质 字幕安全 画面增量 人物层次 声画落点 各一行）" if final else ""))
    print("无待修问题时，每条在复查表中选一张片头实帧，写下「手写」及画面实际英文和位置。没有看图工具就停下。")
    return 0


def review_titles(project, is_pip):
    if is_pip:
        title = json.loads((project/"src/title.json").read_text(encoding="utf-8"))
        return {"main": (pip_title(title)[2], float(title.get("end", TITLE_SECONDS)))}
    names = [f.stem.split("_")[0] for f in (project/"_work").glob("*_subs.json")]
    if not names:
        raise ValueError("缺少当前口播的字幕清单")
    result = {}
    for name in names:
        code = strip_comments((project/f"src/{name.upper()}.tsx").read_text(encoding="utf-8"))
        result[name] = clip_title(code)[2], title_end(code)
    return result


def round_commit(project):
    g = Gate(project, "package")
    is_pip = project_style(project) == PIP_STYLE
    rounds = committed_rounds(project)
    n = len(rounds) + 1
    folder = project / f"_gate/rounds/round-{n}"
    if not g.check((folder / "open.json").is_file(), f"第 {n} 轮已开始", f"运行 python3 tools/gate.py round {project} begin"):
        return 1
    state = json.loads((folder / "open.json").read_text(encoding="utf-8"))
    md = folder / "round.md"
    if not g.check(md.is_file(), "round.md 已写", "按 begin 的提示写"):
        return 1
    text = md.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "round.md 没有占位内容", "写真实看到的问题")
    tool = re.search(r"看图工具[:：]\s*(.+)", text)
    name = tool.group(1).strip() if tool else ""
    if not g.check(name and not re.fullmatch(r"(无|没有|none|n/?a)", name, re.I), "声明了能看图的工具", "没有看图工具：停下告诉使用者，这一步不能通过"):
        return 1
    sheets = current_sheets(project)
    g.check(src_digest(project) == state["src"] and sheet_digest(sheets) == state["sheets"], "开轮后 src 和联系表没变", "重新运行 round begin")
    sec = sections(text)
    answers = dict(re.findall(r"(sheet_\S+?\.jpg)\s*=\s*(\d{2})", sec.get("视觉码", "")))
    for sheet, c in state["codes"].items():
        said = answers.get(sheet, "")
        g.check(hashlib.sha256((c["salt"] + said).encode()).hexdigest() == c["sha256"], f"读对 {sheet} 的视觉码", "用看图工具打开 look/ 里这张图；看不了图就停下告诉使用者")
    head, rows = table_rows(sec.get("缺陷", ""))
    clean = "复查" in sec and not rows
    if clean:
        head, rows = table_rows(sec["复查"])
    labels = ("时间", "帧", "检查结果") if clean else ("时间", "帧", "问题", "修复")
    cols = [column(head, x) for x in labels]
    defects = []
    observations = []
    openings = {}
    try:
        titles = review_titles(project, is_pip) if clean else {}
    except (OSError, ValueError) as exc:
        g.check(False, "读取本轮片头", str(exc))
        return 1
    if g.check(None not in cols, "审片表头完整", "表头：" + " | ".join(labels)):
        t, fr, issue = cols[:3]
        frame_dir = (project / ("_work/qa" if is_pip else "out/seq")).resolve()
        for row in rows:
            if not g.check(len(row) > max(cols), "审片记录列完整", "请补齐 " + " | ".join(labels)):
                continue
            try:
                sec_at = float(row[t].rstrip("s"))
            except ValueError:
                sec_at = None
            frame = project / row[fr].strip("` ")
            fmt = r"(?:opening-)?(\d+)\.jpg" if is_pip else r"(?:element-|opening-)?(\d+)\.jpe?g"
            number = re.findall("^"+fmt+"$", frame.name)
            # 短片头可补交 opening-帧号.jpg，不必为抽查网格改变创作节奏。
            by_frame = is_pip or frame.name.startswith("opening-")
            frame_sec = (int(number[-1]) / FPS if by_frame else int(number[-1])) if number else None
            near = sec_at is not None and frame_sec is not None and abs(frame_sec - sec_at) <= 1
            note = norm(row[issue])
            detail = len(note) >= REVIEW_MIN_CHARS if clean else len(note) >= 4 and len(norm(row[cols[3]])) >= 2
            ok = (near and frame.is_file() and not frame.is_symlink() and frame.resolve().is_relative_to(frame_dir)
                  and frame.resolve().parent == (frame_dir if is_pip else frame_dir / frame.parent.name) and detail)
            g.check(ok, f"审片记录有效：{row[t]} {row[fr]}", f"用 {frame_dir} 里对应秒数的单帧，写具体所见或问题和修复")
            clip = "main" if is_pip else frame.resolve().parent.name
            if ok and clip in titles:
                hand, end = titles[clip]
                if frame.name.startswith("opening-"):
                    latest = max((mtime(project/p) for p in package_assets(project)), default=0)
                    if not g.check(mtime(frame) >= latest, "补帧取自本版", "修改后按当前版本重出片头帧"):
                        continue
                elif is_pip:
                    manifest = g.load_json("_work/qa/manifest.json", "重出审片实图")
                    if not g.check(isinstance(manifest, dict) and isinstance(manifest.get("frames"), list)
                                   and int(number[-1]) in manifest["frames"],
                                   "片头帧在本轮抽帧清单内", "用 qa.mjs 生成本轮画面或补 opening-帧号.jpg"):
                        continue
                if (0 <= frame_sec < end and abs(sec_at-frame_sec) <= .1
                        and opening_style.observed(row[issue], hand) and opening_style.visible_ink(frame)):
                    openings[clip] = {"en":hand, "at":frame_sec, "file":str(frame.resolve().relative_to(project.resolve())),
                                      "sha256":sha256(frame)}
            (observations if clean else defects).append(note)
        notes = observations or defects
        g.check(len(set(notes)) == len(notes), "审片记录不重复", "逐帧写真实情况")
    g.check(bool(rows), "有本轮实际检查记录", "无缺陷时写 ## 复查 表，至少一条具体的 时间 | 帧 | 检查结果")
    for clip in titles:
        g.check(clip in openings, f"{clip} 复查看到当前片头手写实字",
                "看实际片头帧，记录时间、图片和手写英文原词及位置，检查金色笔画是否清楚。短片头可补 opening-帧号.jpg")
    if state["final"]:
        g.check((folder / "compare.jpg").is_file(), "有并排对比图", "运行 round begin --final")
        notes = []
        for label in COMPARE_LABELS:
            m = re.search(rf"{label}[:：]\s*(.+)", sec.get("对比", ""))
            note = norm(m.group(1)) if m else ""
            g.check(len(note) >= REVIEW_MIN_CHARS, f"对比写了{label}", "逐项写本片和案例的具体差异")
            notes.append(note)
        g.check(len(set(notes)) == len(notes), "各项对比互不重复", "按各项分别写")
    if g.failed:
        print(f"❌ 第 {n} 轮未提交：{g.failed} 项失败")
        return 1
    if rows:
        (folder / "frames").mkdir(exist_ok=True)
        for row in rows:
            frame = project / row[cols[1]].strip("` ")
            shutil.copy2(frame, folder / "frames" / f"{frame.parent.name}_{frame.name}")
    record = {"n": n, "final": state["final"], "case": state["case"], "src": state["src"], "sheets": state["sheets"], "defects": len(defects), "tool": name, "md": sha256(md),
              "opening": openings, "compare": sha256(folder / "compare.jpg") if state["final"] else None}
    (folder / "round.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"✅ 第 {n} 轮已提交：{len(defects)} 个缺陷")
    if defects:
        print("先修复并重新出图，继续审片。最后一轮要确认没有待修问题。")
    return 0


def check_rounds(g):
    fix = f"用 python3 tools/gate.py round {g.project} begin/commit 完成至少 {MIN_ROUNDS} 轮，最后一轮加 --final"
    rounds = committed_rounds(g.project)
    if not g.check(len(rounds) >= MIN_ROUNDS, f"审片至少 {MIN_ROUNDS} 轮（现在 {len(rounds)}）", fix):
        return
    for a, b in zip(rounds, rounds[1:]):
        if a["defects"]:
            g.check(a["src"] != b["src"] and a["sheets"] != b["sheets"], f"第 {b['n']} 轮已针对问题修改并重出联系表", fix)
    for r in rounds:
        folder = g.path(f"_gate/rounds/round-{r['n']}")
        md = folder / "round.md"
        g.check(md.is_file() and sha256(md) == r["md"], f"第 {r['n']} 轮记录未被改动", "不要改已提交的轮次")
        g.files.add(str((folder / "round.json").relative_to(g.project)))
        if md.is_file():
            g.files.add(str(md.relative_to(g.project)))
    last = rounds[-1]
    try:
        titles = review_titles(g.project, project_style(g.project) == PIP_STYLE)
    except (OSError, ValueError) as exc:
        g.check(False, "当前工程片头不完整", str(exc))
        return
    for clip, (hand, end) in titles.items():
        shot = last.get("opening", {}).get(clip, {})
        image = g.path(shot.get("file", ""))
        valid = (shot.get("en") == hand and 0 <= shot.get("at", -1) < end and image.is_file()
                 and image.resolve().is_relative_to(g.project.resolve()) and sha256(image) == shot.get("sha256"))
        if g.check(valid, f"{clip} 片头复查实图与本版一致", fix):
            g.files.add(shot["file"])
            if clip in g.opening_boxes:
                box = opening_style.reviewed_box(image, g.opening_boxes[clip])
                if g.check(box, f"{clip} 审片图与英文实际位置相符", "核对遮挡、出场和退场，选取本版英文清楚的一帧"):
                    g.opening_boxes[clip] = box
    g.check(last["final"], "最后一轮是 --final", fix)
    g.check(last["defects"] == 0, "最后一轮没有待修问题", "修完问题再出图并提交新一轮 --final 对比")
    compare = g.path(f"_gate/rounds/round-{last['n']}/compare.jpg")
    if g.check(compare.is_file() and last["compare"] == sha256(compare), "最后一轮的并排对比图有效", fix):
        g.files.add(str(compare.relative_to(g.project)))
    g.check(last["src"] == src_digest(g.project), "最后一轮审的就是当前 src", "改过代码要再审一轮")
    g.check(last["sheets"] == sheet_digest(current_sheets(g.project)), "最后一轮审的就是当前联系表", "重出联系表后要再审一轮")


# ---------- 高级口播包装 package ----------

def pip_config_frames(project):
    path = project / "src/config.ts"
    m = re.search(r"DURATION_FRAMES = (\d+)", path.read_text(encoding="utf-8")) if path.is_file() else None
    return int(m.group(1)) if m else None


def pip_track(code):
    """只读模板的运镜时间表。无法解析时整表退回，防止跳过中间一段。"""
    row = r"""\[\s*(\d+(?:\.\d*)?|\.\d+)\s*,\s*["'](\w+)["']\s*,?\s*\]"""
    m = re.search(r"AROLL_TRACK\b[^=]*=\s*\[((?:\s*" + row + r"\s*,?)*)\s*\]", strip_comments(code))
    return [(float(a), b) for a, b in re.findall(row, m.group(1))] if m else []


def pip_spans(track, dur):
    ends = [t for t, _ in track[1:]] + [dur]
    return [(t, min(end, dur), mode) for (t, mode), end in zip(track, ends) if t < dur]


def pip_scene_files(project):
    return sorted((project / "src/scenes").glob("*.tsx")) if (project / "src/scenes").is_dir() else []


def pip_title_valid(title):
    try:
        pip_title(title)
        return True
    except ValueError:
        return False


def pip_windows(track, dur):
    """连续圆窗按一次计算，镜头内部可自由变换。"""
    windows = []
    for a, b, mode in pip_spans(track, dur):
        if mode == "PIP":
            if windows and windows[-1][1] == a:
                windows[-1] = (windows[-1][0], b)
            else:
                windows.append((a, b))
    return windows


def pip_layout_problems(track, dur, scene_code):
    """检查运镜结构和空场景。原创组件和动画的实际出场由渲染帧核验。"""
    spans = pip_spans(track, dur)
    problems = []
    if not spans or spans[0][0] != 0 or any(m not in PIP_MODES for _, m in track):
        return "board", ["AROLL_TRACK 要从 0 秒开始，形态只能是 FULL、PIP、BACK"]
    if any(not math.isfinite(t) or t > dur for t, _ in track) or any(b <= a for a, b, _ in spans):
        problems.append("运镜时点要在片内严格递增")
    windows = [(a, b) for a, b, m in spans if m == "PIP"]
    layout = "board" if windows else "speech"
    back = sum(b - a for a, b, m in spans if m == "BACK")
    if dur and (dur - back) / dur < PIP_FACE_MIN:
        problems.append(f"人脸（FULL+PIP）占比 {(dur - back) / dur:.2f}，低于 2/3")
    longest = max((b - a for a, b in pip_windows(track, dur)), default=0)
    if longest > PIP_RUN_MAX:
        problems.append(f"单段圆窗 {longest:.1f}s，超过 {PIP_RUN_MAX:.0f}s")
    code = re.sub(r"""(["'\x60])(?:\\.|(?!\1).)*\1""", "''", strip_comments(scene_code), flags=re.S)
    # 只否决明确的空白和纯文字。任何组件名本身都不能证明有画面。
    tags = set(re.findall(r"<([a-zA-Z][\w.:-]*)(?=[\s/>])", code))
    if not tags.difference({"div", "span", "p", "strong", "b", "text", "tspan", "AbsoluteFill", "svg", "g"}) and not re.search(
            r"(?:createElement|jsx[s]?)\s*\(|\bexport\s+(?:\*|\{)|\b(?:className|style|css)\s*=", code):
        problems.append("分镜为空或只有文字，需将原创画面实际接入成片")
    return layout, problems


def check_pip_input(g, cut_subs, edl):
    r = run([sys.executable, PIP_CHECK_INPUT, g.project], 180)
    said = (r.stdout + r.stderr).strip().splitlines()
    ok = g.check(r.returncode == 0, "输入契约通过 check_input.py" + (f"（{said[-1]}）" if said and r.returncode else ""), "运行 rc_finalize.py <工程> c1 --target pip，然后 new_project.sh <工程> --adopt")
    for rel in ("public/aroll.mp4", "_work/tokens.txt", "_work/subtitles.json"):
        if g.path(rel).is_file():
            g.files.add(rel)
    if not ok:
        return None
    rows = json.loads(g.path("_work/subtitles.json").read_text(encoding="utf-8"))
    en_lines = [subtitle_english(r.get("en")) for r in rows]
    missing = [i for i, text in enumerate(en_lines, 1) if not text]
    if g.check(bool(rows) and not missing, f"圆窗每条字幕都配有英文（{len(rows) - len(missing)}/{len(rows)}）",
               f"按当前中文逐行补全 _work/subtitles.json 的 en，先核对这些行号 {missing[:10]}"):
        check_glossary_en(g, "main", [r["zh"] for r in rows], en_lines)
    same = [r["zh"] for r in rows] == [s[2] for s in cut_subs] and all(abs(r["start"] - s[0]) < 0.002 and abs(r["end"] - s[1]) < 0.002 for r, s in zip(rows, cut_subs))
    g.check(same, "圆窗字幕与确认版气口一致", "重跑 rc_finalize.py --target pip；改字要回到 script.txt")
    words = g.path("_cut/words_out.json")
    if words.is_file():
        want = [f"{w}|{t}" for w, t in json.loads(words.read_text(encoding="utf-8"))]
        have = [x.strip() for x in g.path("_work/tokens.txt").read_text(encoding="utf-8").splitlines() if x.strip()]
        g.check(want == have, "tokens.txt 与确认版逐词时间一致", "重跑 rc_finalize.py --target pip")
    count = run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", g.path("public/aroll.mp4")], 300).stdout.strip().split(",")[0]
    frames = pip_config_frames(g.project)
    g.check(count.isdigit() and int(count) == frames == edl.get("frames"), f"口播帧数 = config = EDL（{count}/{frames}/{edl.get('frames')}）", "new_project.sh <工程> --adopt 同步 DURATION_FRAMES；口播要来自当前 EDL")
    lufs, peak = measure_loudness(g.path("public/aroll.mp4"))
    g.check(lufs is not None and LUFS_MIN <= lufs <= LUFS_MAX, f"口播响度 {LUFS_MIN} 到 {LUFS_MAX} LUFS（现在 {lufs}）", "重跑 rc_cut.py、rc_finalize.py")
    g.check(peak is not None and peak <= PIP_TP_MAX, f"口播真峰值 ≤{PIP_TP_MAX} dBTP（现在 {peak}）", "重跑 rc_cut.py、rc_finalize.py")
    return rows


def check_pip_originality(g, scene_code, subs):
    mine = shingles(code_tokens(scene_code))
    refs = {"模板示例": (PIP_TEMPLATE / "src/scenes/Example.tsx").read_text(encoding="utf-8")} if (PIP_TEMPLATE / "src/scenes/Example.tsx").is_file() else {}
    for case in sorted(PIP_CASES.glob("0*")):
        refs[case.name] = "\n".join(f.read_text(encoding="utf-8") for f in sorted((case / "src/scenes").glob("*.tsx")))
    own_text = norm("".join(s["zh"] for s in subs))
    if g.path("_cut/lines.tsv").exists():
        own_text += norm(g.path("_cut/lines.tsv").read_text(encoding="utf-8"))
    mine_copy = set(re.findall(r"[一-鿿]{4,}", strip_comments(scene_code)))
    worst, worst_name, reused = 0.0, "", set()
    for name, code in refs.items():
        other = shingles(code_tokens(code))
        common = len(mine & other)
        jac, contain = common / max(1, len(mine | other)), common / max(1, len(mine))
        score = max(jac / SIM_JACCARD, contain / SIM_CONTAIN)
        if score > worst:
            worst, worst_name = score, f"{name}（Jaccard {jac:.2f}，被包含 {contain:.2f}）"
        if name != "模板示例":
            reused |= {x for x in mine_copy & set(re.findall(r"[一-鿿]{4,}", strip_comments(code))) if x not in own_text}
    g.check(worst < 1, "src/scenes 不是模板或案例的近似复制" + (f"：{worst_name}" if worst >= 1 else ""), "按这条台词重写镜头，不要改几个字照搬")
    g.check(not reused, "src/scenes 没有沿用案例文案" + (f"（{sorted(reused)[:3]}）" if reused else ""), "屏幕文字要来自这条内容")


def check_pip_storyboard(g, subs, track, dur):
    fix = "写 _gate/storyboard.md：## 分镜 下放表格（时间 | 口播 | 形态 | 画面 | 母题 | 画面比耳朵多给了什么），形态写 FULL、PIP 或 BACK"
    p = g.need("_gate/storyboard.md", fix)
    if not p:
        return
    text = p.read_text(encoding="utf-8")
    g.check(not PLACEHOLDER.search(text), "分镜没有占位内容", fix)
    head, rows = table_rows(sections(text).get("分镜", ""))
    cols = [column(head, x) for x in ("时间", "口播", "形态", "画面", "母题", "多给")]
    if not g.check(None not in cols, "分镜表头完整", fix):
        return
    t, say, mode, vis, motif, gain = cols
    need = max(BEAT_MIN, math.ceil(dur / BEAT_SECONDS))
    g.check(len(rows) >= need, f"分镜 ≥{need} 拍（现在 {len(rows)}）", "按台词补全分镜")
    sub_rows = [[s["start"], s["end"], s["zh"]] for s in subs]
    spans = pip_spans(track, dur)
    answers, motifs, bad_time, offbeat, repeat, empty, wrong_mode = [], [], [], [], [], [], []
    for row in rows:
        span = beat_time(row[t])
        if not span or span[0] >= span[1] or span[1] > dur + 0.5:
            bad_time.append(row[t])
            continue
        spoken, visual, answer = norm(row[say]), norm(row[vis]), norm(row[gain])
        if not beat_matches(row[say], sub_rows, span):
            offbeat.append(row[t])
        if not visual or visual == spoken:
            repeat.append(row[t])
        if not answer or answer in {spoken, visual}:
            empty.append(row[t])
        mid = (span[0] + span[1]) / 2
        actual = next((m for a, b, m in spans if a <= mid < b), None)
        if row[mode].strip().upper() != actual:
            wrong_mode.append(f"{row[t]} 写 {row[mode]}，实际 {actual}")
        answers.append(answer)
        motifs.append(norm(row[motif]))
    g.check(not bad_time, "分镜时间有效" + (f"（{bad_time[:3]}）" if bad_time else ""), "时间写成 12.0-15.5，且不超过片长")
    g.check(not offbeat, "每拍口播对得上该时段字幕" + (f"（{offbeat[:3]}）" if offbeat else ""), "从该时段字幕逐字引用")
    g.check(not repeat, "画面不是字幕复述" + (f"（{repeat[:3]}）" if repeat else ""), "写观众看到的东西，不要把台词再打一遍")
    g.check(not empty, "每拍回答了画面多给什么" + (f"（{empty[:3]}）" if empty else ""), "写清耳朵听不到、画面补上的信息")
    g.check(len(set(answers)) == len(answers), "各拍回答不重复", "按每拍实际内容分别写")
    g.check(not wrong_mode, "分镜形态和 AROLL_TRACK 一致" + (f"（{wrong_mode[:2]}）" if wrong_mode else ""), "分镜和 ARoll.tsx 要写同一套形态")
    used = Counter(x for x in motifs if x and x not in ("无", "none"))
    if not any(v >= 2 for v in used.values()):
        g.warn("没有重复的画面线索。连播检查前后镜头是否自然衔接，适合留白时不用强行重复。")


def check_pip_qa(g, dur, sources):
    fix = f"在工程里运行 node qa.mjs range 0 {max(0, math.floor(dur))} {PIP_QA_STEP:g}，看 _work/qa/sheet_*.jpg"
    project_qa, pack_qa = g.path("qa.mjs"), PIP_TEMPLATE / "qa.mjs"
    g.check(project_qa.is_file() and pack_qa.is_file() and sha256(project_qa) == sha256(pack_qa), "qa.mjs 与风格包一致", f"恢复：cp {pack_qa} {project_qa}")
    manifest = g.load_json("_work/qa/manifest.json", fix)
    sheets = current_sheets(g.project)
    if not manifest:
        return sheets
    frames = sorted(manifest.get("frames", [])) if isinstance(manifest.get("frames"), list) else []
    step = PIP_QA_STEP * FPS
    total = math.floor(dur * FPS)
    covered = bool(frames) and frames[0] <= step and total - 1 - frames[-1] <= step and all(b - a <= step for a, b in zip(frames, frames[1:]))
    g.check(covered, f"QA 帧覆盖全片、间隔 ≤{PIP_QA_STEP:g}s（{len(frames)} 帧）", fix)
    missing = [f for f in frames if not g.path(f"_work/qa/{f:05d}.jpg").is_file()]
    g.check(not missing, "manifest 列的 QA 帧都在" + (f"（缺 {missing[:3]}）" if missing else ""), fix)
    want = math.ceil(len(frames) / PIP_SHEET_CELLS)
    g.check(want > 0 and len(sheets) == want, f"QA 联系表数量正确（{len(sheets)}/{want}）", fix)
    newest_src = max((mtime(g.path(s)) for s in sources if g.path(s).exists()), default=0)
    for s in sheets:
        g.files.add(str(s.relative_to(g.project)))
        g.check(mtime(s) > newest_src, f"{s.name} 比 src 和包装数据新", "代码改过，重跑 qa.mjs 并重新看图")
        size, contrast = image_info(s)
        g.check(size == (PIP_SHEET_W, PIP_SHEET_H) and contrast >= SHEET_MIN_CONTRAST, f"{s.name} 是真实联系表（尺寸 {size}，亮度范围 {contrast}）", "只能用 qa.mjs 生成，不能放假图")
    return sheets


def pip_rhythm_metrics(folder, intro=TITLE_SECONDS, upper=()):
    names = sorted(Path(folder).glob("*.jpeg"))
    if not names:
        return None
    raw = subprocess.run(["ffmpeg", "-v", "error", "-framerate", str(RHYTHM_FPS), "-pattern_type", "glob", "-i", "*.jpeg", "-vf",
                          f"crop=iw:ih*740/1920:0:ih*660/1920,scale={RHYTHM_W}:{RHYTHM_H},format=gray", "-f", "rawvideo", "-"],
                         cwd=folder, capture_output=True).stdout
    size = RHYTHM_W * RHYTHM_H
    # 解码失败或短于开头时不再直接给满分。
    if len(raw) < size or len(raw) % size:
        return None
    skip = max(0, min(math.ceil(intro * RHYTHM_FPS), len(raw) // size - 2))
    frames = [raw[i:i + size] for i in range(skip * size, len(raw), size)]
    if len(frames) < 2:
        return None
    ink = [sum(x > PIP_INK_LEVEL for x in f) / size for f in frames]
    if upper:
        if len(upper) != len(frames) + skip:
            return None
        upper = upper[skip:]
        ink = [max(a, sum(x > PIP_INK_LEVEL for x in b) / len(b)) if b else a for a,b in zip(ink, upper)]
    runs = static_runs(frames, size, PIP_RHYTHM_DIFF, skip / RHYTHM_FPS, upper)
    return {"visible": [i >= PRESENT_INK for i in ink], "skip": skip,
            "present": round(sum(i >= PRESENT_INK for i in ink) / len(ink), 3), "crowded": round(sum(i >= CROWD_INK for i in ink) / len(ink), 3),
            "static": max((b - a for a, b in runs), default=0.0), "runs": runs, "samples": len(frames)}


def check_pip_presence(g, m, track, reviewed):
    # 只给全程真人演讲留出已逐段核实的静止段。圆窗仍按原口径，不能靠说明跳过。
    ratio = m["present"]
    if ratio < PIP_PRESENT_MIN and reviewed and track and all(mode == "FULL" for _,mode in track):
        rest = [v for i,v in enumerate(m["visible"], m["skip"])
                if not any(a <= i / RHYTHM_FPS < b for a,b in reviewed)]
        if rest and sum(rest) / len(rest) >= PIP_PRESENT_MIN:
            g.warn(f"全屏演讲包装占比 {ratio:.1%}，扣除有具体复查理由的长停顿后为 {sum(rest)/len(rest):.1%}。连播确认真人表演撑得住。")
            return
    g.check(ratio >= PIP_PRESENT_MIN, f"包装出现占比 ≥{PIP_PRESENT_MIN}（现在 {ratio}）", "核对包装是否漏接，优先补有信息的画面")


# 额外检查只在临时预览中隐藏字形，保留 SVG 的 currentColor 和原排版。
# 真实大小、配色、字形与叙事是否贴切仍看原始 QA 帧，正式工程不注入样式。
PIP_PROBE = """
import { registerRoot } from "remotion";
import { RemotionRoot } from "../../src/Root";
const mask = document.createElement("style");
mask.textContent = [
  '*{-webkit-text-fill-color:transparent!important;-webkit-text-stroke-width:0!important;text-shadow:none!important}',
  'svg text,svg tspan{visibility:hidden!important}',
  '[data-qa-label]{background-color:transparent!important;border-color:transparent!important;outline-color:transparent!important;box-shadow:none!important}',
  '[style*="background-clip: text"]{background-image:none!important}'
].join('');
document.head.appendChild(mask);
// 只抹掉纯文字容器的托底和描边，不动图像、路径、空的几何图层和尺寸。
const label = (el: Element): boolean => {
  if (!(el instanceof HTMLElement)) return false;
  const children = Array.from(el.children, label);
  const textOnly = children.every(Boolean) && Boolean(el.textContent?.trim());
  el.toggleAttribute("data-qa-label", textOnly);
  return textOnly;
};
new MutationObserver(() => label(document.body)).observe(document.body, {
  childList: true, subtree: true, characterData: true
});
registerRoot(RemotionRoot);
"""


def pip_picture_windows(track, dur, samples, warn=None):
    """逐段查真实可见的非文字画面。跳过变形中的圆窗和上下黑透，允许安静的画面。"""
    windows = pip_windows(track, dur) or [(0, dur)]
    absent = []
    for a, b in windows:
        # 模板在切换点前 0.35 秒开始变形，切换后 0.5 秒到位。
        stable = [v for i, v in enumerate(samples) if a + .5 <= i / RHYTHM_FPS < b - .35]
        if not stable:
            stable = [v for i, v in enumerate(samples) if a <= i / RHYTHM_FPS < b]
        if not any(stable):
            absent.append(f"{a:g}-{b:g}s")
        elif warn and len(stable) > 2 and sum(stable) == 1:
            warn(f"{a:g}-{b:g}s 只有一个抽样时刻看见图形。请连播确认是有意短暂出现，还是画面漏掉了。")
    return absent


def pip_missing_art(track, dur, samples, with_text, warn):
    """原作也会在有图的段落之间穿插数字递进、文字对照。整片全是字或圆窗空场仍拦截。"""
    missing = pip_picture_windows(track, dur, samples, warn)
    if not missing or len(missing) == len(pip_windows(track, dur) or [(0, dur)]):
        return missing
    normal = with_text()
    if not normal:
        return missing
    empty = set(pip_picture_windows(track, dur, normal))
    for window in missing:
        if window not in empty:
            warn(f"{window} 只有带字画面可辨。连播确认数字、对照或动作有信息增量，避免复述字幕。")
    return [window for window in missing if window in empty]


def pip_exclusion(code):
    """模板允许标题仍在时下移圆窗。按实际位置连同金边一起避开。"""
    m = re.search(r"""\bPIP["']?\s*:\s*\{\s*rect\s*:\s*\[([0-9.,\s]+)\]""", strip_comments(code))
    if m:
        try:
            x, y, w, h = [float(v) for v in m[1].strip().rstrip(",").split(",")]
            if 0 <= x < x+w <= 1080 and 0 <= y < y+h <= 1920:
                return x, y, w, h
        except ValueError:
            pass
    return 700, 280, 320, 540


def pip_picture_samples(folder, frames, layout="board", rect=None, upper=None, below_title=False):
    """检查画面边缘，避开圆窗、字幕。演讲画面也可以把图放在上方。"""
    size = 108 * 192
    r = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-pattern_type", "glob", "-i", "*.jpeg", "-vf",
                        "scale=108:192,format=gray", "-f", "rawvideo", "-"],
                       cwd=folder, capture_output=True)
    raw = r.stdout
    if r.returncode or len(raw) != math.ceil(frames / (FPS // RHYTHM_FPS)) * size:
        return None
    x, y, w, h = rect or pip_exclusion("")
    rows = []
    for row in range(66 if below_title else 14, 138):
        # 全屏原作保留细微手持运镜。排除左右片边，防止占位底片移动时露出的暗线算作图形。
        left, right = row*108 + 3, row*108 + 104
        if layout == "board" and y-32 <= row*10 <= y+h+32:
            rows.append((left, row*108 + int(x/10)-4))
            rows.append((row*108 + math.ceil((x+w)/10)+4, right))
        else:
            rows.append((left, right))

    def visible(f, region):
        edges = 0
        for start, end in region:
            for i in range(start, end):
                if abs(f[i]-f[i+108]) > 18 or abs(f[i]-f[i+1]) > 18:
                    edges += 1
                    if edges >= 12:
                        return True
        return False
    top_rows = [(a,b) for a,b in rows if 15*108 <= a < 65*108]
    samples = []
    for i in range(0, len(raw), size):
        frame = raw[i:i + size]
        samples.append(visible(frame, rows))
        if upper is not None and layout == "speech":
            # 人在下半屏时可用头顶空间。只统计去字后实有画面的同一帧。
            region = frame[108*15:108*66]
            upper.append(region if samples[-1] and visible(frame, top_rows) else b"")
    return samples


def pip_plate_name(config):
    name = re.search(r"""\bAROLL_FILE\s*=\s*["']([^'"]+)["']""", strip_comments(config))
    return name[1] if name and re.fullmatch(r"[^/\\]+\.mp4", name[1], re.I) else None


def check_pip_rhythm(g, layout, subs):
    remotion = g.path("node_modules/.bin/remotion")
    if not g.check(pnpm_project(g.project) and remotion.exists(), "能渲染包装层", pnpm_hint(g.project)):
        return
    tmp = g.path("_gate/rhythm_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        public = tmp / "public"
        frames = pip_config_frames(g.project)
        plate = pip_plate_name(g.path("src/config.ts").read_text(encoding="utf-8"))
        if not g.check(bool(plate), "能定位口播底片", "在 src/config.ts 的 AROLL_FILE 写明口播文件名"):
            return
        skipped = {f.name for f in g.path("public").iterdir()
                   if f.name.casefold() == plate.casefold() or f.name.startswith("cut_")}
        link_tree(g.path("public"), public, skip=skipped)
        public.mkdir(exist_ok=True)
        if not g.check(not os.path.lexists(public / plate), "占位底片与原素材分离", "检查底片文件名是否重名"):
            return
        made = placeholder_aroll(public / plate, frames)
        if not g.check(made.returncode == 0, "生成节奏测量用的占位口播", made.stderr.strip()[:160]):
            return
        def render(entry, dest, scale):
            return run([remotion, "render", entry, "Main", f"_gate/rhythm_tmp/{dest}", "--sequence",
                        f"--every-nth-frame={FPS // RHYTHM_FPS}", "--image-format=jpeg", f"--scale={scale}", "--muted",
                        "--concurrency=4", "--public-dir=_gate/rhythm_tmp/public", "--log=error"], 3600, cwd=g.project)
        r = render("src/index.ts", "main", .25)
        title = json.loads(g.path("src/title.json").read_text(encoding="utf-8"))
        intro = min(float(title.get("end", TITLE_SECONDS)), TITLE_SECONDS) if any(title.get(k) for k in ("l1", "l2", "en")) else 0
        if not g.check(r.returncode == 0, "包装层渲染成功", "修掉渲染错误：" + (r.stderr or r.stdout).strip()[:200]):
            return
        (tmp / "probe.ts").write_text(PIP_PROBE, encoding="utf-8")
        probe = render("_gate/rhythm_tmp/probe.ts", "art", .15)
        ar = g.path("src/ARoll.tsx").read_text(encoding="utf-8")
        track = pip_track(ar)
        upper = []
        samples = pip_picture_samples(tmp / "art", frames, layout, pip_exclusion(ar), upper) if probe.returncode == 0 else None
        if g.check(bool(samples), "图形区去字抽查完成", "复核预览输出：" + (probe.stderr or probe.stdout).strip()[:200]):
            absent = pip_missing_art(track, frames / FPS, samples,
                                     lambda: pip_picture_samples(tmp / "main", frames, layout, pip_exclusion(ar), below_title=True),
                                     g.warn)
            g.check(not absent, "图形区有实际画面" + ("，未检出 " + "、".join(absent) if absent else ""),
                    "对照当前版原始 QA 帧核对时点、可见图层与构图，检查是否只剩文字或真人。不要为过检查塞图标。")
        m = pip_rhythm_metrics(tmp / "main", intro, upper)
        if not g.check(m is not None, "节奏采样帧可读", "核对包装时长和抽样输出"):
            return
        soft = PIP_STATIC_SOFT_BOARD if layout == "board" else PIP_STATIC_SOFT_SPEECH
        reviewed = check_static(g, "main", m["runs"], soft, [[s["start"], s["end"], s["zh"]] for s in subs or []], f"，{layout}")
        check_pip_presence(g, m, track, reviewed)
        g.check(m["crowded"] <= PIP_CROWD_MAX, f"过满帧占比 ≤{PIP_CROWD_MAX}（现在 {m['crowded']}）", "减少同屏元素")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stage_package_pip(g):
    check_receipt(g)
    edl = json.loads(g.path("_cut/edl.json").read_text(encoding="utf-8"))
    cut_subs = json.loads(g.path("_cut/subs.json").read_text(encoding="utf-8"))
    subs = check_pip_input(g, cut_subs, edl)
    frames = pip_config_frames(g.project)
    if not g.check(bool(frames), "config.ts 有 DURATION_FRAMES", "用 new_project.sh 建工程"):
        return
    dur = frames / FPS
    root_path = g.need("src/Root.tsx", "工程缺 Root.tsx")
    if root_path:
        g.check('id="Main"' in root_path.read_text(encoding="utf-8"), "Root 有 Main", "保留模板的 Main Composition")
    title = g.load_json("src/title.json", "new_project.sh --title 或手写 src/title.json") or {}
    try:
        opening = pip_title(title)
    except ValueError as exc:
        g.check(False, "src/title.json 片头题字不完整", str(exc))
        return
    main = g.need("src/Main.tsx", "工程缺 Main.tsx")
    main_code = strip_comments(main.read_text(encoding="utf-8")) if main else ""
    scenes = [f for f in pip_scene_files(g.project) if f.name != "Example.tsx"]
    g.check(bool(scenes), "src/scenes 有本片镜头", "按分镜写 src/scenes/ChN.tsx，删掉 Example.tsx")
    g.check("Example" not in main_code and not g.path("src/scenes/Example.tsx").exists(), "模板示例已删除", "删掉 Example.tsx 和 Main.tsx 里的引用")
    unmounted = [f.stem for f in scenes if not re.search(rf"\./scenes/{re.escape(f.stem)}\b", main_code)]
    g.check(not unmounted, "全部镜头都挂到 Main.tsx" + (f"（没挂：{unmounted}）" if unmounted else ""), "在 Main.tsx import 并渲染这些场景")
    scene_code = "\n".join(f.read_text(encoding="utf-8") for f in scenes)
    aroll_path = g.need("src/ARoll.tsx", "工程缺 ARoll.tsx")
    track = pip_track(aroll_path.read_text(encoding="utf-8")) if aroll_path else []
    template_track = pip_track((PIP_TEMPLATE / "src/ARoll.tsx").read_text(encoding="utf-8")) if (PIP_TEMPLATE / "src/ARoll.tsx").is_file() else None
    g.check(bool(track) and track != template_track, "AROLL_TRACK 已按本片重写", "按分镜重写 src/ARoll.tsx 的 AROLL_TRACK 和 ZOOM")
    layout, problems = pip_layout_problems(track, dur, scene_code)
    g.check(not problems, f"圆窗/关系图结构有效（{layout}）" + (f"：{'；'.join(problems)}" if problems else ""), "按 SKILL.md 的版式规则修改")
    if subs:
        check_pip_originality(g, scene_code, subs)
        check_pip_storyboard(g, subs, track, dur)
    for f in sorted(p for p in g.path("src").rglob("*") if p.is_file() and p.suffix in (".ts", ".tsx", ".json", ".css")):
        g.files.add(str(f.relative_to(g.project)))
    tsc = g.path("node_modules/.bin/tsc")
    if g.check(pnpm_project(g.project) and tsc.exists(), "工程已安装 TypeScript", pnpm_hint(g.project)):
        r = run([tsc, "--noEmit", "-p", g.project], 300, cwd=g.project)
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[:8])
        g.check(r.returncode == 0, "tsc 通过", f"修掉这些类型错误：\n{tail}")
    r = run([sys.executable, PIP_FONT_CHECK, g.project, "--check"], 180, cwd=ROOT)
    said = (r.stdout + r.stderr).strip().splitlines()
    g.check(r.returncode == 0, "font_check.py 字体子集齐全" + (f"（{said[-1]}）" if said and r.returncode else ""), f"在工程里运行 ./scripts_subset.sh；字体本身没有的字要换词")
    if g.failed:
        return
    rows = [(s["start"], s["end"], s["zh"], subtitle_english(s["en"])) for s in subs]
    check_opening_render(g, "Main", opening, title.get("end", TITLE_SECONDS), frames, rows)
    for name in ("houzun.woff2", "sub_cn.woff2", "Cherolina.otf"):
        if g.path(f"public/fonts/{name}").is_file():
            g.files.add(f"public/fonts/{name}")
    sources = sorted(s for s in g.files if s.startswith("src/") or s.startswith("_work/subtitles") or s.startswith("public/fonts/"))
    sheets = check_pip_qa(g, dur, sources)
    check_review_notes(g, sheets, "用能看图的工具逐张看 _work/qa/sheet_*.jpg，再写 _gate/review.md（每张：### sheet_00.jpg / 检查：… / 修复：…）。看不了图就停下告诉使用者")
    check_pip_rhythm(g, layout, subs)
    check_rounds(g)


# ---------- 汇报 ----------

UNVERIFIED = [
    "内容判断：选题好不好、开头抓不抓人、判断词准不准，闸门只核对写了依据，不能代替人看",
    "审美：版式、动效、节奏好不好看，闸门只量包装占比和过满程度；静止段超过软阈值只核对写了针对该时间段的理由，停得对不对要人判断",
    "刀口听感：rc_qa 只查文字和波峰，要有人戴耳机听",
    "同音字、人名、数字是否正确：闸门只核对术语表错词和 proofread.md 的登记，没登记的错字查不出来",
    "英文字幕译得对不对：闸门只核对逐行对应当前中文和术语表译法",
    "确认文件里的原话是否真由使用者说出，脚本无法核实来源",
    "看图：视觉码只证明图被读取过，不证明认真审过",
]


def cmd_report(project):
    lines = [f"# 剪辑验收记录　{project.name}", "", "| 阶段 | 结果 | 说明 |", "|---|---|---|"]
    prev, all_ok = None, True
    for stage in STAGES:
        if stage == "export" and not (project / "_gate/export.json").exists():
            all_ok = False
            lines.append("| export | 待交付 | 尚未导出或验收高清成片 |")
            break
        problem, stamp = stamp_problem(project, stage, prev)
        if not all_ok:
            problem = "前一阶段需重新检查"
        all_ok = all_ok and problem is None
        lines.append(f"| {stage} | {'✅ 通过' if problem is None else '❌ 未通过'} | {stamp.get('passed_at', '') if stamp else problem} |")
        prev = stamp["seal"] if stamp else None
    failures, warnings = [], []
    for stage in STAGES:
        log = project / f"_gate/log/{stage}.json"
        if log.is_file():
            try:
                record = json.loads(log.read_text(encoding="utf-8"))
                failures += [f"{stage}：{x}" for x in record.get("failed", [])]
                warnings += [f"{stage}：{x}" for x in record.get("warnings", [])]
            except ValueError:
                failures.append(f"{stage}：失败记录损坏")
    lines += ["", "## 最近一次失败项", ""] + ([f"- {x}" for x in failures] or ["- 无"])
    lines += ["", "## 警告（通过但要人看一眼）", ""] + ([f"- {x}" for x in warnings] or ["- 无"])
    rounds = committed_rounds(project) if (project / "_gate/rounds").is_dir() else []
    lines += ["", "## 审片轮次", ""] + ([f"- 第 {r['n']} 轮：{r['defects']} 个缺陷，工具 {r['tool']}" + ("，含案例对比 " + str(r["case"]) if r["final"] else "") for r in rounds] or ["- 无"])
    export = project / "_gate/export.json"
    outputs = {}
    if all_ok and export.is_file():
        try:
            outputs = json.loads(export.read_text(encoding="utf-8")).get("outputs", {})
        except ValueError:
            outputs = {}
    lines += ["", "## 成片", ""] + ([f"- {k}: {v['path']}" for k, v in outputs.items()] or ["- 无"])
    lines += ["", "## 没有验证的部分", ""] + [f"- {x}" for x in UNVERIFIED]
    lines += ["", f"**{'精剪已验收' if all_ok else '有阶段尚未通过，请核对上表'}**"]
    text = "\n".join(lines) + "\n"
    (project / "_gate").mkdir(exist_ok=True)
    (project / "_gate/report.md").write_text(text, encoding="utf-8")
    print(text)
    return 0 if all_ok else 1


# ---------- main ----------

def write_stamp(g, prev_seal, external):
    files = {rel: sha256(g.path(rel)) for rel in sorted(g.files)}
    stamp = {"stage": g.stage, "gate_sha256": sha256(GATE_FILE), "prev": prev_seal, "files": files, "style": g.style}
    if g.opening_boxes:
        stamp["opening_boxes"] = g.opening_boxes
    if external:
        stamp["outputs"] = {n: {"path": str(p), "sha256": sha256(p)} for n, p in external.items()}
    stamp["seal"] = seal_of(stamp)
    stamp["passed_at"] = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    g.dir.mkdir(exist_ok=True)
    tmp = g.dir / f".{g.stage}.tmp"
    tmp.write_text(json.dumps(stamp, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(g.dir / f"{g.stage}.json")


def main():
    argv = sys.argv[1:]
    if argv and argv[0] in ("receipt", "round", "report", "style", "ready"):
        ap = argparse.ArgumentParser(description="视频剪辑阶段闸门")
        ap.add_argument("command")
        ap.add_argument("project", type=Path)
        if argv[0] == "receipt":
            ap.add_argument("stage", choices=sorted(RECEIPT_DOCS))
            ap.add_argument("--case")
        elif argv[0] in ("style", "ready"):
            ap.add_argument("style", choices=STYLES)
        elif argv[0] == "round":
            ap.add_argument("action", choices=["begin", "commit"])
            ap.add_argument("--final", action="store_true")
        a = ap.parse_args(argv)
        project = a.project.resolve()
        if not project.is_dir():
            print(f"❌ 工程不存在：{project}")
            return 2
        if a.command == "ready":
            g = Gate(project, "export")
            _, stamps = check_chain(g)
            if stamps is None:
                return 1
            g.check(stamps["package"]["style"] == a.style, "按已确认的风格导出")
            check_delivery(g, stamps)
            return 1 if g.failed else 0
        if a.command == "style":
            return cmd_style(project, a.style)
        if a.command == "receipt":
            return cmd_receipt(project, a.stage, a.case)
        if a.command == "report":
            return cmd_report(project)
        return round_begin(project, a.final) if a.action == "begin" else round_commit(project)
    ap = argparse.ArgumentParser(description="视频剪辑阶段闸门")
    ap.add_argument("project", type=Path)
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--mp4", action="append", help="export 阶段的成片路径")
    a = ap.parse_args(argv)
    project = a.project.resolve()
    if not project.is_dir():
        print(f"❌ 工程不存在：{project}")
        return 2
    if a.mp4 and a.stage != "export":
        print("❌ --mp4 只用于 export 阶段")
        return 2
    g = Gate(project, a.stage)
    print(f"== gate {a.stage}: {project.name} ==")
    (g.dir / f"{a.stage}.json").unlink(missing_ok=True)
    check_tool_integrity(g)
    prev_seal, stamps = check_chain(g)
    external = {}
    if stamps is not None:
        if a.stage in ("cut", "preview"):
            g.style = stamps["plan"]["style"]
        elif a.stage in ("accept", "export"):
            g.style = stamps["package"]["style"]
        if a.stage == "plan":
            stage_plan(g)
        elif a.stage == "cut":
            stage_cut(g)
        elif a.stage == "preview":
            stage_preview(g, stamps)
        elif a.stage == "package":
            if check_packaging(g) and check_finalized(g):
                (stage_package_pip if g.style == PIP_STYLE else stage_package)(g)
                g.files.update(package_assets(project))
        elif a.stage == "accept":
            check_confirmation(g, "_gate/user_confirmed_package.txt", stamps["package"])
        else:
            external = stage_export(g, stamps, a.mp4)
    (g.dir / "log").mkdir(parents=True, exist_ok=True)
    (g.dir / "log" / f"{a.stage}.json").write_text(json.dumps({"failed": g.failures, "warnings": g.warnings}, ensure_ascii=False) + "\n", encoding="utf-8")
    if g.failed:
        print(f"❌ {a.stage} 未通过：{g.failed} 项失败。修好真实问题后重跑，不要改闸门或证据。")
        return 1
    write_stamp(g, prev_seal, external)
    print(f"✅ {a.stage} 通过，已写 _gate/{a.stage}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
