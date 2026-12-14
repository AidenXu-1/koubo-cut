# 口播剪辑执行手册

交互按 [主入口](../../SKILL.md) 和 [启动流程](prompts/codex-start.md)。本目录为命令的工作目录。每次从 `python3 tools/batch.py status "$B"` 和实际文件核对进度。只推进确认过的编号，用户未答的选择不推断。不以自动执行、历史确认或 AI 自查替代当前意见。

## 1. 核对整批素材

素材类型与文稿按主入口询问。`../../scripts/prepare.sh common` 准备共享转写环境和两套字体。用 `ffprobe -v error -show_streams -show_format -of json <原片>` 看每个文件的长度、起始时间、录制顺序、画幅、颜色和全部音轨。抽查开头、中段和结尾、转场与不同人物发言。分声道记录两个人时，分别确认两路发言，不可只留较响一路。HDR、旋转、不同画幅、声音延迟先逐项核实，确认脸和手势没有被错误裁掉。需要规范化的副本保留原件和对应表。HDR 在登记计划范围前按完整原片预先转 SDR，核对时间、色彩和声音后，以该副本的绝对路径和对应区间贯穿计划和接入，不能绑定后换源。

转写见 [核对素材](skills/remotion-cut/SKILL.md)，只使用共享的语音工具。规划稿用于对照实拍、归并重拍、缺句和分集，现场按完整问题、人物、故事或观点找独立条目。逐文件完整分析后才汇总。记录未覆盖或听不清的位置。按 [选题和编排](skills/live-clip/references/selection.md) 与 [开头方法](skills/hook-opening/SKILL.md) 比较原序和必要改法。保留实拍原话、语义、情绪和事实条件。不强制倒序、不强求多个开头。查人物、数字和风险，不能拿稿件中没录过的话当开头。

## 2. 批次记录

先给用户看选题、第一句原话、内容逻辑和调整依据。工作区 `work/<批次>/plan.json` 示意如下。批次名使用文字、数字、下划线和短横线。现场记录用 `现场记录` 并可省略 script。规划口播写明稿件或无稿继续的原话。每条 edit_mode 选 keep、local 或 rebuild，按成片顺序列实拍起止秒，保留必要声画余量。计划不填技术路线或风格。

```json
{
  "type":"规划口播",
  "script":"本批稿件和实拍的对应关系",
  "episodes":[{
    "id":"01", "topic":"本条话题", "opening":"实际开头第一句",
    "structure":"开头、证据、结论", "edit_mode":"keep", "reason":"原本的叙述已完整回答开头的问题",
    "seconds":45, "segments":[{"source":"/原片绝对路径.mp4","start":10.5,"end":61.2}]
  }]
}
```

```bash
B=work/<批次>
python3 tools/batch.py show "$B"
# 用户确认内容后择一，零条时停在分析并说明缺口
python3 tools/batch.py select "$B" --all --reply '<选片原话>'
python3 tools/batch.py select "$B" --ids 01 03 --reply '<选片原话>'
```

全选、部分、重梳理、补漏四项按主入口。重梳理和补漏先问提示。内容变化需重新确认。已开工的旧批次保留，只为受影响的编号建新版本并标明替代关系。用户确认后保存的计划、来源和选择不可事后改写。

## 3. 先选方式，再开始粗剪

计划确认后只给 A 剪映草稿仿写、B Remotion 包装，不默认、不推荐、不替选。可统一选或逐条选，指出两路都能交付高清 MP4，剪映多交可编辑草稿。需要哪些本机能力、复杂图层能改到什么程度，先如实说明。记录对应回答的原文。各步骤的字母只对当前问题有效。用户明确要同段多个版本时，共用选定的素材和内容分析，按版本分编号、分工程，分别审片和交付。不能把一个版本的通过记录套给其他版本。多条选片或选路线要核对数量，逐条验收须能确定编号。“两条都满意”不能当作“第 2 条满意”。有混合意见时分组记录原话，指向不清就请用户勾选编号。以下按实际选择执行，不能照抄例子当作用户确认。

```bash
python3 tools/batch.py route "$B" jianying --ids 01 --reply '<01 的方式原话>'
python3 tools/batch.py route "$B" remotion --ids 03 --reply '<03 的方式原话>'
# 统一选择可将 --ids 及编号换成 --all
python3 tools/batch.py bind "$B" 01
python3 tools/batch.py status "$B"
P=projects/<批次>-01
```

每个选中条目 bind 一次。编号沿用前导零。剪映生成工作记录目录，Remotion 建未选风格的粗剪工程。两路都用 `$P/_gate/episode.json` 记录已选原片、顺序和原话。按 [断句规则](skills/live-clip/references/editing-rules.md) 处理删留、节奏和校对。句末、逗号、句内停顿按各自工具的默认值起剪，剪映为 0.32、0.18、0.12 秒，Remotion 为 0.6、0.35、0.2 秒。按原声复听，保留情绪呼吸和有意义的提问。逐字复核姓名、数字、专有名词和断句。字幕一行一个意群，目标 ≤11 字宽，保留必要连词。目标约 −13 LUFS，不按固定倍数加速、增益或套用他人美颜。

## 4. 返修与接回

- 粗剪只交有声音、画面、基础字幕的可播放版本。提供编号、版本、时长和待复听点，停下等用户检查。精剪预览同样停下，选项按主入口。只给明确通过粗剪的条目询问包装风格。简单口播包装对应 `behind-word`，高级口播包装对应 `pip-board`。先按 [逐镜审片](skills/live-clip/references/visual-review.md) 想清画面要表现什么，再按启动提示对照两个[原作案例](cases/README.md)，卡实际口播时间。剪映独立制作，无需建立 Remotion 工程。
- 返修先运行 `python3 tools/batch.py revise "$B" 01 --stage cut --reply '<修改意见>'`。按情况使用 plan、cut 或 package。保留旧草稿、工程、检查记录和导出文件。改计划后该条旧工程只读，另开新批次重新确认，其他条目照常继续。改内容/顺序/刀口/基础字幕重新交粗剪；仅改包装重新审片验收。试听后换风格在同一个工程按新选择登记，不能假造新回复。用户明确自行调整时，剪映暂停该条，等用户保存并核实具体时间线。多个相似版本先让用户选，不能仅凭修改时间猜。
- Remotion 只接受 AI 协助修改，不强制回填剪映。用户主动另给已剪好的整条干净视频并要求保留节奏时，在新批次按整条范围接入，先记录 `_gate/manual-edit.txt`，用 `rc_cut.py "$P" --keep-timing` 保留停顿和刀口，按实际改字对齐，重交试听。
- 只剩已经合成的视频不能还原每层编辑能力。遇到缺少权限、资源、抠像或导出功能，定位问题并修复，无法验证就明确记录具体缺项。禁止冒充已交付。

## 5A. 剪映草稿仿写

读 [剪映工具](skills/jianying-draft/SKILL.md) 与 [剪映剪辑要点](skills/live-clip/SKILL.md)。准备 `../../scripts/prepare.sh jianying`。仅访问这次指定的原片与草稿。先确认剪映已保存并退出，再向草稿目录新增，不关掉用户正在编辑的窗口。每条一份独立草稿，合集先在剪映中另存本条。没有权限时明确哪条路径不可访问，先检查授权副本和文件完整性。包内原版读写工具不能授予系统权限。

```bash
JY=skills/jianying-draft/scripts
python3 "$JY/jy_ingest.py" --plan "$P/_gate/episode.json" --name "<批次>-01-源" --work "$P/ingest"
```

一个或多个原片均用上述命令。音频按计划拼接供识别，草稿保留各原片引用。以接入后的时间轴从零计时，在 `$P/cut.json` 写如下一条，ranges 改为本次实际范围。已经重排的不要再次重排。

```json
{"source":"/剪映草稿目录/批次-01-源","edge_pre":0.25,"edge_post":0.3,
 "clips":[{"name":"批次-01-粗剪-v1","ranges":[[0,50.7]],"script":"批次-01-粗剪-v1.txt"}]}
```

```bash
python3 "$JY/jy_tighten.py" "$P/cut.json" --dump 粗剪
# 根据原声编辑骨架
python3 "$JY/jy_tighten.py" "$P/cut.json" --dry-run
python3 "$JY/jy_tighten.py" "$P/cut.json"
python3 "$JY/jy_check.py" "$ROUGH" -o "$P/listen"
python3 "$JY/jy_peaks.py" "$ROUGH" --thresh 8
# ROUGH 是独立粗剪草稿的绝对目录。实际打开检查，保存后再登记
python3 tools/batch.py jy-review "$B" 01 cut --draft "$ROUGH" --notes "$P/cut-review.md"
# 明确通过当前版后
python3 tools/batch.py jy-approve "$B" 01 cut --reply '<粗剪确认原话>'
# 单独询问包装后，按回答选 behind-word 或 pip-board
python3 tools/batch.py style "$B" 01 <风格> --reply '<包装选择原话>'
```

粗剪检查记录写实际开头、字幕全文校对情况、切口复听、声音、播放结果。剪映保存后可能省略零起点或移除一帧的淡入淡出，保存后复听每个切口、核对音量和有声轨。爆音、吞字、音乐盖人声都要修完再看。手动改过就重读显示字、顺序、机位、音量、关键帧和叠加层，使用保存后的实际草稿重新登记；不要重新套断句稿、旧逐字记录、`--force` 或旧收尾预设。修改了原片范围、换开头等先更新对应计划。批次检查会拒绝未确认版本及不同步的子时间线。

精剪手调过基础字幕或口播时，登记 `revise --stage cut`，直接用含手调的当前精剪稿做 `jy-review … cut`，只审内容。用户确认内容后重登本条原有包装选择，复查相应镜头，直接 `jy-review … package`，不要再叠一次包装。仅包装手调，登记 `revise --stage package` 后用最新稿复审。AI 改图或图中文字先读分层包装规范中的 `jy_patch.py`，另存新稿再复审。不能确认来源、用户更换了主轨、另存丢失来源记录或换风格涉及手改层时，保留各版，先核对差异及应保留的改动，不从旧工程覆盖。

两路必读 [逐镜审片](skills/live-clip/references/visual-review.md)。拍子来自这一条的声音。先看本片的开场、变化、回收三幅，再全片。剪映的批次方案还需 references 与 beats，审片记录附真实预览画面和当前版本。审批以用户实际看到的版本为准。

两档精剪的 `title.en` 都要填写，另加可编辑的英文字幕。运行 `python3 tools/batch.py jy-lines "$B" 01` 只读获取已确认的字幕，AI 在上下文中补全英文，逐条放入 `visual.json` 的 `bilingual`。无需用户另交译稿。开头、图中文字或装饰性手写英文不算口播翻译。精剪审片记录写清中英对应、同步、字号和安全区。旧版单语记录不能当作双语验收。中文改过要重读并复核英文，修改步骤见分层包装规范。

按 [分层包装规范](skills/live-clip/references/pack-spec.md) 设计 `$P/visual.json`，source 指向刚确认的同版独立草稿，指定全新 output。人物遮挡、跟脸或圆窗不能识别时结合原片调整或用同版干净参考画面，不能静默跳过。复杂遮挡文字、圆窗和线条可作为独立素材层，换内容需重新生成相应素材。保留原字幕、音频和手改图层。检查原稿未变，在剪映中打开新草稿，至少两轮看首中尾和所有重点时段，修完重新播放。精剪检查记录写明首轮、复查、画面、字幕、声音、播放及版本。

```bash
python3 tools/batch.py jy-pack "$B" 01 "$P/visual.json" --register
# FINE 指实际打开、保存并复核的精剪草稿绝对目录
python3 tools/batch.py jy-review "$B" 01 package --draft "$FINE" --notes "$P/package-review.md"
# 给用户看后等明确认可
python3 tools/batch.py jy-approve "$B" 01 package --reply '<满意并导出的真实回复>'
python3 tools/batch.py jy-export "$B" 01 --output "$P/out/成片.mp4"
# 报字幕可疑时先按逐镜审片文档逐点核实，勿重复导出或直接交片。
python3 tools/batch.py status "$B"
```

本人手改精剪时，先登记 revise package，直接对保存后的精剪稿重新 jy-review 和验收。AI 修改时先核对精剪中有无用户手调，保留并优先沿用这些修改；无法确保保留时不可擅自从旧粗剪重做。详见 [原生导出与验片](skills/jianying-draft/references/export.md)。独立项目优先从剪映实际导出，当前两套包装以 9∶16 竖屏、1080×1920、30 帧为基准。其他画幅先核对裁切、留白和人像位置，无法安全适配要说明限制并让用户决定，不能直接拉伸。按竖屏原构图和用户目标可显式指定 `--width --height --fps`。Studio 已授权时传 `--catalog-revision` 和 `--studio-workspace`。如桌面自动化无法定位控件，若有已获授权的桌面工具，先从剪映首页按确切草稿名打开，检查时间线和媒体，再由 AI 操作剪映导出面板。没有控制权限时可以由使用者手动导出。两者都要核对本地输出路径、画幅和帧率，关闭云备份及分享，不同名覆盖。再用 `jy-export "$B" 01 --verify <本地成片> --manual-confirmation '<对应草稿和来源说明>'` 验片。核验外部导出只验证可测规格和已记录的来源，必须另对照片头、字幕、镜头和结尾。禁止把回听 WAV、预览、临时合成视频或分享链接当交付。

## 5B. Remotion 包装

工程、案例、Studio、审片与导出统一使用 pnpm 10，锁定 `tools/pnpm-lock.yaml`。优先用本机共享仓和同版浏览器，首次缺少的版本才下载。每个工程只准备一次，粗剪换包装、修改文案、复查和重导不重装。给项目调用本地命令用 `pnpm exec`，助手可直接调用已核验的本地程序。禁止 npm、npx、pnpm dlx、临时装最新版和从其他项目随便复制依赖。缺 pnpm、版本冲突、旧工程有不同锁文件时明确提示原因，只修复当前依赖问题，不清全局缓存、不删用户旧工程、不自动改路线。

先运行 `../../scripts/prepare.sh remotion`。按 [粗剪与试听](skills/remotion-cut/SKILL.md) 进行。bind 已建中性工程，不要提前运行任一风格的建工程脚本。在工具包目录准备 pnpm 依赖。普通终端执行 `python3 tools/render_helper.py --install-project "$P"`，沙箱执行 `python3 tools/render_request.py install "$P"`。单区间用 `rc_ingest.py` 直接接入，多段用 `rc_sources.py "$P/_gate/episode.json" "$P/sources"` 后 `rc_ingest.py "$P/sources/source.mp4" "$P" --assembled`。核对全部原片衔接。按地图检查剪辑，`_gate/plan.md` 含内容地图、切片表（时间段、时长、核心观点，仅本条一行）、开头（第一句：「实拍原话」，如有承诺写兑现句）、风险表。原稿完整可不改，备选和发布字段按实际需要。只按用户当前确认的内容和开头剪。

切完复听并通过 cut，先给用户打开 A-气口预览。用户通过后写 `_gate/user_confirmed_cut.txt` 再过 preview。单独询问风格，停掉本工程 Studio 后执行 `python3 tools/batch.py style "$B" 01 <风格> --reply '<风格原话>'`。模板就绪后才做第 6A 或 6B 节。当前版精剪预览给用户看，满意并导出时写 `_gate/user_confirmed_package.txt`，通过 accept 后执行导出与验片。不要机械复制其他步骤的回复。

### 制作检查

按 `plan → cut → preview → package → accept` 顺序执行，最后执行 `export`。每阶段运行 `python3 tools/gate.py "$P" <阶段>`。检查记录在工程的 `_gate/` 中。前面版本变化，相关后续记录失效；风格在 preview 通过后选择。

1. 不跳阶段。每个工程分别保留真实检查记录。没通过不准说完成。
2. 不准改 `gate.py`、`_gate/*.json`、阈值，不准伪造证据（`qa.json`、联系表、回执、视觉码、确认文件）。
3. 不准用占位、示例数据或模板内容代替真实工作。
4. 失败就修到真实原因再重跑；卡住就停下告诉使用者。
5. 开工前读文档并交回执：`gate.py receipt <工程> plan|cut|package`（package 加 `--case <案例目录名>`，圆窗用 `cases/pip-board/` 下的目录名），把抽到的行写进 `_gate/receipts/<阶段>.md`。
6. 根据本片判断是否比较多个角度、开头及观众行为。保留原话和兑现证据。故事、访谈和情绪片不设固定揭底秒数。
7. 包装前写 `_gate/storyboard.md`：每拍写时间、口播、画面、画面比耳朵多给了什么（圆窗放在 `## 分镜` 下，再加形态、母题两列）。用本片的证据或动作串起镜头，不照搬案例或凑重复次数。
8. 同音字校对：`rc_cut.py` 之后通读 `_cut/subs.json` 全文，对着上下文查同音字、人名、数字（转写把「作品集」听成过「作品级」），写 `_gate/proofread.md`：一行 `通读：共 N 条字幕，首行「…」，末行「…」`，再放 `## 疑点` 表（时间 | 听到 | 定稿 | 理由，时间写逐字稿秒数）；没有疑点写 `无疑点：理由`。改过的字（`字{改字}`）必须逐个登记，字幕每次重新生成都要重读重写。中文一变，英文必须对着新中文重翻。
9. 至少审两轮：`gate.py round <工程> begin [--final]`，打开 `look/` 每张图读视觉码，写 `round.md` 后 `round <工程> commit`。发现问题在 `## 缺陷` 记录时间、帧、问题和修复，真改后重新出图。没发现问题就在 `## 复查` 写“时间 | 帧 | 检查结果”，每条影片都要有题字清楚的实帧，写手写英文原词及所见。最后一轮加 `--final` 并完成 `## 对比` 九项。仍有问题就继续修和复查。
10. 没有能看图的工具就停下告诉使用者，不准声称已审片。
11. 静止时长不是硬门槛。包装连续静止超过软阈值（简单口播包装 8 秒，高级口播包装 7 秒，演讲版 12 秒）时，闸门会报出准确时间段：先判断该不该动，该动就改；该停住就在 `_gate/review.md` 加 `## 静止段` 表（切片 | 时间段 | 理由），理由要引这段字幕原话并说清为什么停住是对的。有具体理由仍会提示复看。高级包装保留 30% 的出现占比检查。只有全程真人演讲，才可扣除已逐段核实的长停顿再核对 30%，原始占比一并报告。
12. 选片、粗剪和精剪用各步骤的真实用户回复。当前版的“满意并导出”一次确认即可。修改后原确认失效。用户明确暂缓时不导出。
13. 验收后运行 `python3 tools/gate.py report "$P"`，给出简明状态和可查记录。

14. 沙箱里（环境变量 `CODEX_SANDBOX` 有值，或直接渲染报 `bootstrap_check_in … Permission denied`、`EMFILE`、`No available ports`）起不了 Chromium 和 Vision，抠像还会不报错地出全白遮罩，HDR 转 SDR 会崩。这时渲染、预览、联系表、抠像、人脸跟踪、封面抠像、HDR 转 SDR、导出，以及闸门的 `package` 和 `round begin`，一律按下面「沙箱里渲染」改用 `python3 tools/render_request.py`。它说助手没在运行，就停下把它打印的启动命令原样告诉使用者；不准换办法绕过，不准把没跑成的步骤记成通过。

## 沙箱里渲染

使用者在另一个普通终端里开着 `python3 tools/render_helper.py`（沙箱外），你用 `tools/render_request.py` 提交请求。它会等任务结束、打印真实日志、用任务的真实退出码退出（3 助手没开，64 被拒绝，124 超时）。工程一律写成 `projects/<工程名>`。先 `python3 tools/render_request.py status` 看助手在不在。

| 手册里的命令 | 沙箱里改用 `python3 tools/render_request.py …` |
|---|---|
| 建好工程后做一次 | `install $P`（复用助手的 pnpm 依赖） |
| `pnpm exec remotion studio …` | `studio-start $P`，把回显的 `http://localhost:<端口>` 给使用者；用完 `studio-stop $P` |
| 看某一帧 | `still $P --comp <id> --frame <帧>`，图在 `$P/out/stills/` |
| `review.sh $P "C1-片名:c1"` | `review $P "C1-片名:c1"` |
| `node qa.mjs range 0 <秒> 2` | `qa $P range 0 <秒> 2` |
| `person.sh $P c1`、`person_windows.py $P c1` | `matte $P c1`、`matte $P c1 --windows` |
| `new_project.sh $P --adopt` | `pip-adopt $P`（先把标题写进 `src/title.json`） |
| `swift …/seg_still.swift 帧 遮罩` | `cover-seg $P _work/cover/帧.png _work/cover/遮罩.png` |
| `gate.py round $P begin [--final]` | `round-begin $P [--final]` |
| `gate.py $P package` | `gate-package $P` |
| `export.sh $P <目录> "C1-片名:文件名"` | `export $P $P/out/成片 "C1-片名:文件名"` |
| `(cd $P && ./render_chunks.sh)` | `render-chunks $P` |

- 其余命令照常在沙箱里跑：转写、`rc_*`、`make_data.py`、`behind_place.py`、字体子集、`tsc`，以及 `gate.py` 的 `plan`、`cut`、`preview`、`accept`、`export`、`receipt`、`round commit`、`report`。
- 导出要先过 `accept` 闸门并确认本版可导出，否则助手拒绝。成片只能导到工程里；使用者要导到别处，请他用 `--allow-output <目录>` 重启助手。
- 助手只执行已提交版本的工具，并要求工程的 `package.json`、`remotion.config.ts`、`qa.mjs`、`render_chunks.sh`、`scripts_subset.sh` 和模板一致、`node_modules` 是它装的且没被动过、工程里没有指向外面的符号链接。被拒绝时按它给的原因恢复文件，不要改这些文件来适应。
- 不在沙箱里、Chromium 能直接起时，照手册原命令跑。

### 6A. 简单口播包装

使用者试听确认后，先过 `preview`，再 `rc_finalize.py $P c1`，按 [简单口播包装](skills/behind-word-viz/SKILL.md) 和第 5B 节操作。以下命令在已通过粗剪试听确认的同一工程运行：

```bash
SK=skills/behind-word-viz
P=projects/<批次>-<编号>
python3 $SK/scripts/chk_aroll.py $P c1
$SK/scripts/person.sh $P c1
# 重写 $P/_work/en/c1.txt：每行「中文字幕 | English」，行数和中文都要与当前字幕一致；中文改过就重翻
python3 $SK/scripts/make_data.py $P
# 重写 $P/_work/behind_spec.json、$P/src/C1.tsx；在 $P/src/Root.tsx 把 C1-示例 改成 C1-片名
python3 $SK/scripts/behind_place.py $P
$SK/scripts/subset_font.sh $P
pnpm --dir "$P" exec tsc --noEmit -p .
```

简单口播包装按逐镜审片的片长规则选判断词和金句。上半区优先用贯穿的视觉线索，真图优先，少字。

### 6B. 高级口播包装

这条路线全程 Remotion，不写剪映草稿，字体和音效用 `skills/pip-board-viz/assets/`。先读 `skills/pip-board-viz/SKILL.md` 和 `references/user-prefs.md`，再看 `cases/pip-board/` 里接近的案例。

```bash
SK=skills/pip-board-viz; RC=skills/remotion-cut/scripts; P=projects/<批次>-<编号>
# 已完成 preview 并在中性工程上选择高级包装，先写 src/title.json
python3 tools/gate.py receipt $P package --case <cases/pip-board 下的目录名>   # 写回执
python3 $RC/rc_finalize.py $P c1 --target pip
$SK/scripts/new_project.sh $P --adopt                # 校验输入、同步片长、人脸跟踪、字体子集

# 写 $P/_gate/storyboard.md、$P/src/scenes/*.tsx、$P/src/ARoll.tsx、$P/src/Sfx.tsx，在 $P/src/Main.tsx 挂上场景并删掉 Example
(cd $P && ./scripts_subset.sh)
python3 $SK/scripts/font_check.py $P
pnpm --dir "$P" exec tsc --noEmit -p .
(cd $P && node qa.mjs range 0 <片长秒> 2)            # 看 $P/_work/qa/sheet_*.jpg
python3 tools/gate.py round $P begin                 # 至少两轮，最后一轮加 --final；改动后重跑 qa.mjs
# 写 $P/_gate/review.md（每张：### sheet_00.jpg / 检查：… / 修复：…）
python3 tools/gate.py $P package
```

已有成品口播也按同样顺序确认选段和粗剪。成品口播能作为本次粗剪的输入；粗剪试听通过后，再从当前确认版生成包装输入。

`package` 查：输入契约、口播响度和真峰值 ≤ -1 dBTP、分镜形态和 `AROLL_TRACK` 一致、圆窗段有实际可见的原创演绎、关系图或证据画面（演讲版可全程 FULL 叠加）、不抄模板和案例、字体、tsc、QA 全片覆盖、审片轮次和案例并排、按圆窗案例标定的节奏（包装占比、过满；静止段按规则 11 写理由）。英文字幕写在 `_work/subtitles.json` 的 `en`，精剪逐条填齐，重新生成字体子集并审片；重跑 `rc_finalize.py` 时中文变了的行英文会被清空，要重翻。

本版确认并通过 accept 后，`(cd $P && ./render_chunks.sh)`，按日志实际输出路径运行 `python3 tools/gate.py $P export --mp4 <实际新文件>`，最后核对 `gate.py report $P`。成片已含字幕、黑透、开头标题、人声和音效。

### 7. 简单包装自查

```bash
SK=skills/behind-word-viz; P=projects/<批次>-<编号>
$SK/scripts/review.sh $P "C1-片名:c1"   # 必须与 Root.tsx 的 id 一致；出现「0 帧」即失败
ls $P/out/seq/sheet_c1_*.jpg
python3 $SK/scripts/matte_qa.py $P c1
```

逐张看联系表：字是否截断、碰撞、被黑透压住、大字停留太短、上方太满；再把字幕从头到尾读一遍，中文有没有同音错字，英文是不是对着当前中文。修完再开 Studio 交付预览。

### 8. 简单包装导出和按需制作封面

简单口播包装的前两项在最终审片之前完成。两种风格都应在验收后按用户明确要求导出。

1. HDR 必须在第 6 步抠像前转：`$SK/scripts/to_sdr.sh 原.mp4 sdr.mp4`。仅当口播是代理画面且已有同一剪辑版的高清无字幕画面时，另存旧版，核实帧数和内容一致，再替换画面并保留已对齐的声音。默认 rc_finalize 已输出高清，跳过替换：
   ```bash
   ffmpeg -i <高清无字幕版> -i $P/public/aroll_c1.mp4 -map 0:v:0 -map 1:a:0 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30" -c:v libx264 -crf 14 -c:a copy -shortest $P/public/aroll_c1_hd.mp4
   mv $P/public/aroll_c1_hd.mp4 $P/public/aroll_c1.mp4
   ```
2. `python3 $SK/scripts/sync_duration.py $P c1`，再 `python3 $SK/scripts/person_windows.py $P c1`，并给 `src/C1.tsx` 的 `<Clip>` 加 `matte="windows"`。
3. 用户选择满意并导出后过 `accept`，按日志核对本次实际新路径。简单口播包装用 `$SK/scripts/export.sh $P <绝对输出目录> "C1-片名:文件名"`（导出 BT.709，并自动测量和修正音画偏移，报 FAIL 时不要交付）。
4. 整条解码复核，核对响度和音画同步。运行 `python3 tools/gate.py "$P" export --mp4 <成片>`，再核对 report。
5. 用户需要封面时：`mkdir -p $P/_work/cover && cp $SK/scripts/cover/layered.py $P/_work/cover/`；从原片按原分辨率取帧，用 `swift $SK/scripts/cover/seg_still.swift 帧.png 遮罩.png` 抠像；修改副本 `__main__` 里的文件名、封面字、英文、裁切框和坐标，只输出 3:4、4:3，并和成片放同一文件夹。
6. 列出原片、口播素材、成片的分辨率和码率。

## 交付清单

核对成片完整播放、帧数、清晰度、颜色、字幕安全区、口型、混音、响度和真实文件路径。告诉用户本次完成条数、编号、时长、版本、高清成片和剪映路线的可编辑草稿。保留工程和素材，列出尚未验证或缺失的条目。发布标题、封面、正文、标签、发布计划或外部协作只按需提供。未实际导出或未通过检查，仍为待交付。
