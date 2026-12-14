# Codex 启动提示词

## 0. 先问素材情况

按 [主入口](../../../SKILL.md) 确认素材。用户已经说明类型就沿用。规划口播缺稿先问一次，允许无稿继续。现场记录按素材本身分析。续剪时先读 [手册](../AGENTS.md)「返修与接回」与批次记录。已答过的问题不重复。

## 1. 确认计划，批量粗剪

- 单文件与多文件均可。核对每个文件声音、画面和时间，按 [粗剪流程](../skills/remotion-cut/SKILL.md) 复用或生成带时间的逐字稿。规划口播用每份稿、大纲或实际话题对照实拍，合并多机位、重拍和补录，优先选择表达自然、口型清楚、声音完整的一次。同稿多集或多稿同集都按内容归组；实拍缺句不编造。现场记录通读全部，按能独立成立的主题、完整故事或问答归类，需要时再调整顺序。连麦按实际换人计通数，一个人可以有多个独立选题。证据不足就报缺口，允许只有一条或零条。
- 把选题、第一句原话、内容编排、来源时间和时长一起给用户。参照主入口的选项与手册「批次记录」。重梳理先问有无线索，提示为空也继续核对。计划确认后分别询问 A 剪映草稿仿写、B Remotion 包装。允许整批同选或分条选，不推荐、不默认、不代选；收到明确选择再绑定独立工程。
- 完成整批可播放粗剪后请用户检查。收到每条清晰的当前版确认后再包装。后续返修、精剪验收和导出按手册。

## 2. 选风格和案例

只在对应条目粗剪确认后，由用户选 A 简单口播包装或 B 高级口播包装。两种路线独立，剪映对照同风格案例和规则，在剪映草稿里分层制作，按 `skills/live-clip/references/pack-spec.md` 处理可编辑范围；Remotion 用所选原版模板。按实际能力展示，不能自动改选或用不同效果顶替。

按 [逐镜审片](../skills/live-clip/references/visual-review.md) 先听当前剪辑，找出最值得观众看见的变化。带着这个问题再看 `cases/README.md`，选 **2 个**最接近当前视频的案例：一个内容接近，一个节奏或时长接近。简单口播包装的案例在 `cases/0*`，高级口播包装的案例在 `cases/pip-board/0*`，只选所选风格的。

## 3. 必须完整读的文件

用能输出全文的方式分段读到文件末尾。**不许只用 `grep`、`head`、`tail`、摘要或文件名来判断内容。** 文件太长就按行分段继续读。

通用规则：

- `skills/live-clip/references/selection.md`
- `skills/live-clip/references/editing-rules.md`
- `skills/live-clip/references/publish-pack.md`（需要发布文案时）
- `skills/live-clip/references/risk-check.md`
- `skills/hook-opening/SKILL.md`
- `skills/hook-opening/references/hook-patterns.md`
- `skills/hook-opening/references/opening-package.md`
- `skills/remotion-cut/SKILL.md`

精剪包装前读所选风格包：

- `SKILL.md`
- `references/` 下的全部 `.md`
- 模板（`assets/template/`）里的 `src/Root.tsx`、`src/kit*.tsx`，以及高级口播包装的 `src/pipkit.tsx`、`src/speechkit.tsx`、`src/ARoll.tsx`、`src/Sfx.tsx`、`qa.mjs`

两个案例：

- 分镜源码：`src/C*.tsx` 或 `src/scenes/*.tsx`
- 组件：`src/kit*.tsx`、`src/pipkit.tsx`、`src/speechkit.tsx`（存在时）
- 时间数据：`src/behind.ts`（存在时）
- 字幕（简单口播包装 `src/data.ts`，高级口播包装 `_work/subtitles.json`）至少读开头 30 条、中段 30 条、结尾 30 条，并和分镜时间对照

## 4. 把原作经验用到本片

在现有分镜或制作笔记里标出两处参考的文件和行号，写清原话、构图、视线如何转移、动作和声音落在哪个字上，以及本片如何取舍。剪映用包装方案的 `references` 和 `beats`，Remotion 沿用阅读回执和分镜表。按需回看原作的字体、时长、密度、留白、组件参数和禁忌。只记录能核实的出处，案例缺原声时按源码核对。

## 5. 开工规则

- 按 `AGENTS.md` 的批次记录、两种风格制作步骤和检查顺序推进。用户侧给真实可用的预览和简短状态，检查明细保存在工程。

- 不许复制案例文案，不许用模板示例充数，不许用占位内容冒充完成。
- 气口剪完把字幕从头到尾读一遍查同音字，写 `_gate/proofread.md`；中文改过，英文必须重翻。
- 按 [逐镜审片](../skills/live-clip/references/visual-review.md) 至少看两轮。记下时间、帧和实际所见。有问题就修好再复查，最后并排对照案例，关键镜头有更贴切的演法就调整后复看。
- 看不了图片时要明确告诉使用者，不能声称已经看过画面。
- 遇到报错先查原因，不许绕过检查、降低标准或修改验收阈值。
- Python 用 `../../scripts/prepare.sh common` 建的 `.venv`：命令照常写 `python3 <脚本>`，脚本会自动转过去；报「要 Python 3.10 以上」或缺依赖时重新运行 `../../scripts/prepare.sh common`，不要自己 `pip install`，不要改用别的解释器。
- 选择计划、试听粗剪和验收精剪，分别等当次明确回复。
- 当前版精剪满意并导出一次确认。尚未确认只给可播放预览，导出失败或未验片不能报完成。
- 两种精剪均用中英双语字幕。剪映用 `jy-lines` 读取核准版中文，AI 逐句配英文，保留手调并核对实际双语画面。
- 换人时检查实际画面和两行字幕，确认没有额外的说话人姓名、角色标签、空底板或发言前缀。沿用旧工程时在副本中移除这些图层，保留原话和关系图的必要信息。
- Remotion 工程只走执行手册里的 pnpm 共享依赖和浏览器复用流程。禁止退回 npm、npx 或临时安装。剪映无需 Node.js。
- 在 Remotion 路线的沙箱里（`echo $CODEX_SANDBOX` 有值）需要开 Studio、转 HDR、渲染、查看联系表、抠像、导出或运行 `package`、`round begin` 时，按 `AGENTS.md`「沙箱里渲染」使用 `python3 tools/render_request.py`，这时才检查助手状态。助手没在运行时，把它打印的启动命令发给使用者，等助手就绪后再做依赖它的步骤。候选分析和不依赖助手的准备工作照常进行。
