---
name: remotion-cut
description: Remotion 口播粗剪与试听。按使用者确认的方案批量粗剪多条，每条独立工程，处理气口、口误、重复和基本字幕，逐条交付 A-气口预览。当前版粗剪经确认后，由用户选择简单口播包装或高级口播包装。
---

工程只使用 [执行手册](../../AGENTS.md) 的 pnpm 共享依赖和锁定版本。不要在工程或案例目录单独安装，预览、检查、返修沿用同一份。

# Remotion 粗剪和气口试听

先读 [执行手册](../../AGENTS.md) 和 [启动提示](../../prompts/codex-start.md)。从规划口播或现场内容的同一套流程进入，按使用者确认的方案逐条建工程。

## 流程

### 核对素材并提剪辑方案

优先复用各原片带时间码的逐字稿。规划口播可用提供的原稿和分集资料辅助对照，未提供时先主动索稿，用户表示无稿或让你继续就按实拍核对重拍和分集。现场内容按实际话题和录制衔接整理。需要新转写时，先为各原片提取对齐到画面起点的临时音轨，转写后核对候选边界和原片时间。逐字稿已有同名文件时复用可核实的旧稿，或换新路径：

```bash
PYTHONPATH=skills/remotion-cut/scripts .venv/bin/python - "<原片>" "work/<片名>/lines.tsv" <<'PY'
import subprocess
import sys
import tempfile
from pathlib import Path

from rc_common import line_text, split_lines, to_tokens, transcribe

source, output = map(Path, sys.argv[1:])
if output.exists():
    raise SystemExit(f"已有逐字稿，请核实后复用或换一个输出路径：{output}")
with tempfile.TemporaryDirectory() as directory:
    audio = Path(directory) / "source.wav"
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(source),
        "-map", "0:a:0", "-ac", "1", "-af", "aresample=16000:async=1:first_pts=0",
        "-c:a", "pcm_s16le", str(audio),
    ], check=True)
    lines = split_lines(to_tokens(transcribe(audio, "small", "zh", 4)))
output.parent.mkdir(parents=True, exist_ok=True)
with output.open("x", encoding="utf-8") as transcript:
    for line in lines:
        transcript.write(f"{line[0]['s']:.3f}\t{line[-1]['e']:.3f}\t{line_text(line)}\n")
PY
```

按 [候选和开头方法](../live-clip/references/selection.md) 一次列齐方案。每条写编号、选题、采用的开头原话和源时间、正文各段的源文件和起止、顺序及理由、预计时长。使用者可全选、选部分、改方案，或要求补漏和重梳理。遇到补漏先问有无线索，再依手册核查。已经明确通过本版剪辑计划的条目直接记录。仅给了原片范围也要先列计划。

### 批量粗剪，每条给一个可播放预览

`$P` 是一个已选条目的 Remotion 工程，确认内容后单独选择 Remotion 方式。先按手册 `batch.py bind` 创建中性粗剪工程并绑定本条，再接入已确认的原片范围。`$RC` = `skills/remotion-cut/scripts`。多条可一起做，每条独立工程、计划和试听版。只有一个连续范围时，直接接入该范围：

```bash
RC=skills/remotion-cut/scripts
python3 $RC/rc_ingest.py <原片> $P --start <原片起秒> --end <原片止秒>
```

一条片用多个区间、多个文件或需要重排时，按执行手册把采用的区间依成片顺序填进拼接计划 JSON。`segments` 中每段写 `source`、`start`、`end`，秒数用各原片时间。生成拼接母版和来源映射，再接入母版：

```bash
python3 $RC/rc_sources.py <选中段拼接计划.json> <新的输出目录>
python3 $RC/rc_ingest.py <输出目录>/source.mp4 $P --assembled
```

`--assembled` 会直接接入拼好的母版，避免再次转码，并把来源表带进 `_cut/source-map.json`。用它把母版时间对回各原片。接入后的 `_cut/lines.tsv` 以母版从零计时，给使用者的剪辑方案和选片记录沿用原片时间。每个 `$P` 的 `_gate/plan.md` 只记录自身成片，按手册登记对应的确认原话，通过 `plan`。已有全片接入的工程只保留计划采用的范围，其余内容在断句稿标为删除。

剪掉多余停顿、气口和明显口误，写基本中文字幕。先通过 `plan`，再运行 `rc_cut.py`。

```bash
# 改 $P/_cut/script.txt
python3 $RC/rc_cut.py $P
# 通读 $P/_cut/subs.json 全文，写 $P/_gate/proofread.md（见「同音字校对」）
python3 $RC/rc_qa.py $P
python3 tools/gate.py $P cut
(cd $P && pnpm exec remotion studio src/index.ts --port <该工程的空闲端口>)
```

通过 `cut` 后逐条打开 `A-气口预览`，核对画面、声音、字幕都能播放。为同时打开的各工程使用不同的空闲端口。沙箱里按执行手册用渲染助手启动 Studio。汇总每条的编号、标题、试听版本、可播地址和回听点，**停下等使用者明确指出哪些条目的当前版可以继续**。同一句回复可以确认多条，各自记录对应版本。要改的条目以最新保存版为准，重跑 `rc_cut.py`、字幕校对、自查与 `cut`，重新交付该条粗剪预览并等新的确认。Props 里的 `showMarkers` 可以关掉源时间和刀口标记。

### 试听确认后开始精剪包装

把使用者试听后同意继续的原话写入各条工程的 `_gate/user_confirmed_cut.txt`，通过 `preview` 之后再询问并用 `batch.py style` 登记本条包装选择。选片确认、选定风格与粗剪试听按阶段分别记录。试听后更换风格时，先收存旧包装，再用 style 在同工程切换，沿用已确认的时间轴和字幕；内容、顺序、刀口或基础字幕改动时，先交付新版粗剪重新确认。

```bash
python3 tools/gate.py $P preview
python3 tools/batch.py style "$B" <编号> <behind-word或pip-board> --reply '<用户本题原话>'
python3 $RC/rc_finalize.py $P c1  # 已选高级包装时写 src/title.json 再运行 skills/pip-board-viz/scripts/new_project.sh $P --adopt
```

按 [简单口播包装](../behind-word-viz/SKILL.md) 或 [高级口播包装](../pip-board-viz/SKILL.md) 完成包装、自查和预览。逐条主动请使用者验收精剪版。收到当前版明确同意后，把原话记入对应工程的 `_gate/user_confirmed_package.txt`，按手册运行 `python3 tools/gate.py $P accept`。用户选择满意并导出后，执行本条原生导出及验片。

## 断句稿

一行一条字幕，分词用 `|` 隔开，词序不能变。

| 写法 | 作用 |
|---|---|
| `[字]` | 删音频和字幕 |
| `字{改字}` | 音频不变，只改字幕 |
| `字{}` | 音频不变，藏字幕 |
| 行首 `~` | 整行删除 |
| `，、` | 半句停顿 |
| `。？！` | 整句停顿 |

默认气口：句号 0.6 秒，逗号 0.35 秒，句内 0.2 秒，超过 0.45 秒的句内空隙才压。成片前 5 秒用 0.4、0.25、0.15，稍紧但不删字。句首连接词默认保留，小结巴优先用 `字{}` 藏字幕。

字幕每行不超过 11 个字宽，不拆词，行首不放「的了着地得」。`rc_cut.py` 会提示超长行和行首虚词。

## 术语表

`skills/remotion-cut/glossary.tsv` 记转写常听错的词，使用者可以直接加行、删行。每行用 Tab 分三列：错词、正词、英文字幕里必须出现的译法（可不写）。自带一条：`作品级 → 作品集 → portfolio`。

- `rc_ingest.py` 生成断句稿时把错词写成 `字{改字}`（`作|品|级{集}`），`lines.tsv` 也显示正词。**只改字幕显示，分词、音频和时间都不动。**
- `rc_qa.py` 复听时按同一张表比对。
- 字幕里还留着错词，或英文没用指定译法，闸门不放行。确认这条素材里说的就是左边那个词时，请使用者从表里删掉这一行。
- 使用者指出新的听错词时，先用 `字{改字}` 改这条片，再把它加进术语表。

## 同音字校对

`rc_cut.py` 之后、`rc_qa.py` 之前做，闸门 cut 阶段检查 `_gate/proofread.md`：

1. 把 `_cut/subs.json` 的字幕从头到尾读一遍，对着上下文找同音字、近音词、人名、数字（例：求职语境里的「作品级」应是「作品集」）。
2. 可疑的词回到 `_cut/lines.tsv` 看时间，用 `字{改字}` 改，重跑 `rc_cut.py`。
3. 写 `_gate/proofread.md`：

```markdown
通读：共 38 条字幕，首行「所以这就是为什么」，末行「我就不留了」

## 疑点
| 时间 | 听到 | 定稿 | 理由 |
|---|---|---|---|
| 12.34 | 作品级 | 作品集 | 上下文在讲求职要带的材料，术语表也有这条 |
```

- 时间是逐字稿（母版）秒数，「听到」要能在逐字稿这个时间前后 2 秒找到，「定稿」要在当前字幕里（删掉的写 `删除`，藏掉的写 `藏字幕`）。怀疑过但回听确认没错的词也可以登记，定稿和听到写一样。
- 每个 `字{改字}` 都要有一行，术语表自动改的也算。
- 一个疑点都没有时不放表格，写 `无疑点：<怎么查的>`。
- 字幕每次重新生成（重跑 `rc_cut.py`）这份记录就过期，要重读重写。
- 中文改过，英文必须对着新中文重翻：简单口播包装的 `_work/en/<id>.txt` 每行写 `中文字幕 | English`，圆窗写在 `_work/subtitles.json` 的 `en`。

## 产物

| 文件 | 内容 |
|---|---|
| `_cut/edl.json` | `segs[]`：`at` 成片起始帧，`from`、`to` 母版帧区间（to 不含） |
| `_cut/subs.json` | `[[起秒, 止秒, "中文"], ...]`，成片时间 |
| `_cut/words_out.json` | `[["词", 成片秒], ...]` |
| `public/cut_audio.wav` | 预览和成片共用的音频，已做 1 帧淡入淡出、声道填充、-13 LUFS，WAV 和 AAC 解码后的真峰值都 ≤ -1 dBTP |

## 精剪包装输入

**简单口播包装：** `public/aroll_<id>.mp4`、`_work/<id>_subs.json`、`_work/<id>_segs.json`。

**高级口播包装：**

- `public/aroll.mp4`：1080×1920，30fps，人声已定响度
- `_work/tokens.txt`：UTF-8，每行 `词|成片秒`
- `_work/subtitles.json`：`[{"start": 0.0, "end": 0.81, "zh": "中文", "en": ""}]`，时间为成片秒，按时间排序，互不重叠
- `config.ts` 的 `DURATION_FRAMES` 由 `new_project.sh $P --adopt` 同步

不走剪映时，高级口播包装的字幕、黑透和开头标题都要在它自己的 Remotion 模板里实现。

## 注意

- 文字复查只能发现明显漏字和多字，刀口要有人戴耳机听一遍。
- 同音字、人名、数字按上面「同音字校对」处理；闸门只能核对登记，查不出没登记的错字。
- HDR 素材在 `rc_ingest` 里转成 BT.709 SDR，之后都用这份母版。
