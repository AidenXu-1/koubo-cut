---
name: behind-word-viz
description: Remotion 简单口播包装。竖屏全屏真人、置于人物身后的关键词、上方真图与动效、黑色渐变、开头标题和中英双语字幕。按遮罩定位，检查完整动效和高清导出。
---

工程只使用 [执行手册](../../AGENTS.md) 的 pnpm 共享依赖和锁定版本。不要在工程或案例目录单独安装，预览、检查、返修沿用同一份。

先读 [镜头规范](references/user-prefs.md)，已选简单口播包装的条目才用本模板。

# 简单口播包装

原型：一场连麦直播的 9 条切片。可运行的案例源码见仓库 `cases/`。

## 风格一屏看懂

| 元素 | 规矩 |
|---|---|
| 画布 | 1080×1920 30fps。人全程全屏，不缩圆窗；人在画面下半（头顶约 y≥560），包装只放 **y≈110–740** 的头顶区 |
| 图层（下→上） | 口播 → 顶部黑透 → 顶部压暗（有前景时淡入） → **关键词** → **抠像人物层（只在大字时段 ±0.2s）** → **底部黑透**（必须压在人物层之上，否则一闪一闪） → 前景图卡/动效 → 字幕 → 开头标题 |
| 关键词 | 猴尊宋体 230px（字多自动缩、上限 960 宽），白；英文 Cherolina 小写黄色压右上。常规长片 3–7 个，短于一分钟按每 20 秒约一个的上限取整，短片可只放一个，只给判断词/金句。位置由 `behind_place.py` 按遮罩实测头顶算（头最多挡 18%），**不早于开头标题收起** |
| 前景 | **真图优先**：直角白边 12px + 投影，落下/侧入后轻浮；优先让同一线索贯穿，连续动作不必拆开重复。上方**少字**：只有序号标签和极少词，判断句中的关键词放在人物身后 |
| 字体 | 中文全部猴尊宋体（标签、标题、大字、图表字）；序号小号黄字放词上方居中（`Pill prefix="①"` → 「01」）；UI 模拟（气泡、输入框、选项、文件名）用系统黑体 |
| 颜色 | 黑白灰；黄 FFEC8A 给序号、片头与重点词的手写英文；红只给「错/危险」的线和印章；照片截图保留原色 |
| 否定 | **不用划线**：`FallAway`（褪色→歪着掉出画面）、关键词 `dimAt`（变灰下沉）、`Stamp` 印章 |
| 开头标题 | 猴尊宋体 150px，可单行，双行时第二行白→淡黄渐变，必配浅金色 Cherolina 小写手写英文；top 250（人站得高时 `titleTop` 往上调，别挨头），默认 7.5s，按片长和口播取舍。**标题在的时候上方不放任何前景和关键词**（behind_place.py 会自动推迟，前景自己注意） |
| 字幕 | 思源黑体常规 ~60px 白字 + 右下黑阴影 + 30% 黑直角底框，上沿 y=1445。英文 32px 在中文下，单行（放不下自动缩）。中文每行 ≤11 字（在断句稿里断好） |
| 黑透 | 顶部 300px 0.75→0、底部 560px 0.8→0 黑渐变，全程 |
| 声音 | 人声 -13 LUFS（粗剪时定好）；音效 0.2–0.4（pop/click 给标签、shutter 给图卡、boom 给关键词、stamp 给印章、whoosh 给大位移）；BGM 按段落对齐情绪转折，人声高 10–16 dB |

每条规矩的来由（用户原话）见 `references/style-rules.md`；组件用法见 `references/components.md`；可运行的分镜和素材见仓库 `cases/` 的 5 个案例。

## 流程

先读 [执行手册](../../AGENTS.md) 和 [启动提示](../../prompts/codex-start.md)。`$SK` = 本 skill 目录，`$P` = 一条成片的独立工程（建议 `./projects/<片名>-behind`）。同批多条按各自的计划、粗剪版本和确认记录推进。

在整套口播工作流中，请先确认计划并由用户选择剪辑方式。下列制作命令仅用于选择了 Remotion 的条目。剪映参考视觉规范并按[独立草稿包装](../live-clip/references/pack-spec.md)操作。

1. 按 [Remotion 粗剪流程](../remotion-cut/SKILL.md) 绑定中性工程，交付基本字幕和气口预览，等用户看完确认。
2. 通过 preview 后再由用户选择包装，按手册用 `batch.py style` 登记 `behind-word`。同一已审工程运行 `python3 skills/remotion-cut/scripts/rc_finalize.py "$P" c1`。仅换风格保留粗剪，改变内容则重新校对、试听和确认。
3. **抠像**：`$SK/scripts/person.sh $P c1`（Vision 人像分割，约每秒 7 帧，可多条并行 3 个）。
4. **双语字幕**。按核准版逐句翻译，在 `_work/en/c1.txt` 每行写 `中文字幕 | 英文译文`。中文改过就重翻，人名用拼音，术语按 `skills/remotion-cut/glossary.tsv` 第三列。运行 `python3 $SK/scripts/make_data.py $P` 生成 `src/data.ts`。英文去掉句读，保留 3.5、3:20、1,000、GitHub.com、Node.js 等内部符号。按手册审片两轮，核对上下两行与原意。
5. **分镜**：在 `_gate/storyboard.md` 的 `## c1` 下列出时间、口播、画面、画面比耳朵多给了什么。在 `## c1 关键词` 下列出词、时间、原话、判断理由。抽一帧量头顶高度，人站得高就调 `titleTop`。
   - 关键词写 `_work/behind_spec.json`，跑 `python3 $SK/scripts/behind_place.py $P`。
   - 前景写 `src/C1.tsx`（照仓库 `cases/` 的写法，`T("字幕开头")` 卡台词，说到才出现）；新条目在 `Root.tsx` 加 Composition。
   - 素材：`python3 $SK/scripts/find_images.py <目录> "名=英文关键词" …` 找 CC0/公版图，看联系表挑，出处记 `_work/credits.txt`；提到的人/账号截主页（抖音截不了就 B 站）。
6. **字体**：`$SK/scripts/subset_font.sh $P`（每次改字后都要跑，否则新字静默回退黑体）；`pnpm --dir "$P" exec tsc --noEmit -p .`。
7. **自查（必做，交付前自己看完）**：口播已是原生分辨率，最终审片前运行 `python3 $SK/scripts/person_windows.py $P <id>` 并给 Clip 加 `matte="windows"`。`$SK/scripts/review.sh $P "C1-片名:c1"` 出每秒一帧联系表，逐张看：字大小、碰撞、黑透压字、出画、关键词被挡/停留太短、上方字太多、有没有混进黄色/划线；`python3 $SK/scripts/matte_qa.py $P c1` 查抠像对齐。再在 Studio 连续播一遍。
8. **交付精剪预览并等待验收**：通过 `package` 后打开 Studio（`pnpm exec remotion studio src/index.ts --port <该工程的空闲端口>`），给出当前包装版的可播地址、版本和该条的验收项，主动请使用者确认。AI 按意见调整。每次继续前先读最新版，包装变化后重新自查、发新预览并等验收。改了已确认的内容、顺序、刀口或基础字幕时，返回粗剪重新听审。使用者批准当前包装版后，把原话记入 `_gate/user_confirmed_package.txt`，按执行手册运行 `python3 tools/gate.py $P accept`。
9. **导出**：当前版通过 `accept` 且用户确认满意并导出后，按执行手册做导出前复查。包装有改动时按手册重新确认当前版。用 `$SK/scripts/export.sh $P <输出目录> "C1-片名:文件名"` 导出，用 `ffmpeg -v error -i <mp4> -f null -` 整条解码复核并抽查音画。
10. **封面**（用户要时）：先出底图亲眼看过再定稿，封面字 ≤4 个、猴尊宋体。
    - **分层封面样式（前中后景，只出 3:4 + 4:3）**：`scripts/cover/layered.py`（背景 → 白→浅灰巨字 → Vision 抠像人物压字 → 红色手写英文），抠像 `swift scripts/cover/seg_still.swift 帧.png 遮罩.png`；帧从原片按原分辨率取（用 `_work/cN_segs.json` 把成片秒换成原片秒），挑有手势的帧。**竖拍原片的 4:3**：不能直接裁，用右边 3:4 人物 + 背后同帧放大虚化压暗 + 左边两行字，样例 `scripts/cover/layered_make_1108.py`（拷进工程 `_work/cover/` 改 SPEC 用）。

## 坑

- **抠像人物层整帧不透明、盖住黑透和关键词**（2026-11-20 1119 面试篇：联系表里大字全没了、大字时段画面变亮）：`OffthreadVideo transparent` 渲染时把 VP9 alpha 丢了（文件本身 alpha 正常，`ffmpeg -c:v libvpx-vp9` 解出 RGBA）。模板 PersonFront 已改用 `@remotion/media` 的 `<Video trimBefore>`。旧工程重开先查这一处。
- **抠像时段人物发灰褪色**（2026-11-20 1119 面试篇）：原片是 iPhone HLG HDR（`color_transfer=arib-std-b67`、bt2020、10bit）。底层 mp4 浏览器会做色调映射，VP9 alpha 抠像层不会，HLG 当 SDR 显示就发灰。**口播进工程前先 ffprobe 查 color_transfer**，是 arib-std-b67 / smpte2084 就先 `scripts/to_sdr.sh 原.mp4 sdr.mp4`（AVFoundation 色调映射到 BT.709，和相册观感一致），再抠像、再导出；高清导出那版同样先转。整条原片转：`swift scripts/to_sdr.swift 原.MOV sdr.mov hevc`（35 分钟 1080p 约 5 分钟），再从 sdr.mov 按片段表重切。
- **片段增益大时口播被削波**。导出前量 `ebur128=peak=true`；超了就按片段表用浮点（`aformat=flt` + `pcm_f32le`）重抽人声，整体降到 -13 LUFS，`alimiter=limit=0.891` 限峰，再哔音、再封装。Remotion 叠音效后峰值会回到 0 dB，成片再过一次同样的 limiter。

- 实物道具（扑克牌、票根、证件、日历）别纯代码画色块（1108 手牌被嫌「不好看」）：生图做**空白**牌面/牌背纹理（用你自己的生图接口），抠灰底加圆角 alpha 放 public/img，**字用代码叠**（猴尊宋体，竖排更像牌），翻面用 rotateY。
- 直播录像 `ffmpeg -ss` 跳到任意位置会落错 0.5–3 秒（1104 的 68 段里错了 45 段），音画对不上；`rc_ingest` 取片段后统一 30fps；拼接时视频按帧号、音频按样本数切，否则每段多出不到一帧、累积偏移。
- 跳读 VP9 透明 webm 头几帧没有 alpha（整帧全白）：量遮罩往前多读 2 秒再丢；头顶要「连续 10 行够宽」才算，防零星噪点。
- 抠像人物层要逐帧对上口播：口播必须 30fps（rc_finalize 已统一）。
- 字体 URL 别加 `?v=` 查询串；`subset_font.sh` 写带哈希的文件名 + `fontVersion.ts`。
- 渲染 TMPDIR 别放 exFAT 外置盘；偶发 `Target closed` 渲完整条解码复核。
- 剔除 git 历史里的大文件前先把文件拷出去（`filter-branch` 会删工作区同名文件）；`.gitignore` 已排除 aroll/person/bgm/代理。
- 系统盘 <2GB 时代理视频和渲染会失败，代理用完即删（脚本已删）。
- **导出后音频晚约 43ms**（2026-11-16 某次线下活动：成片和 aroll 互相关三处都是 +0.0427s，Remotion 渲染引入）。导出后用 aroll 做互相关复核，有偏移就 `-c:v copy -af "atrim=start=<偏移>,asetpts=PTS-STARTPTS,apad" -t <时长>` 修正后再交付。
