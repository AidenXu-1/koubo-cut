# 双路线口播剪辑工具包

把一条口播、直播或访谈视频交给 AI，按需优化内容，处理开头、粗剪、精剪和字幕，以及简单口播包装或高级口播包装。

本工具和十个教学案例都在这个 Skill 的 `kits/behind-word-video-kit/` 里。首次使用，从此目录运行 `../../scripts/prepare.sh common`。准备好后，打开 `prompts/codex-start.md`，提供一个或多个视频路径。

先选规划口播或现场记录。可以交多段素材，规划口播可以附稿或直接按实拍剪。AI 先列选题和开头原话，你选全部或部分。然后选剪映草稿仿写或 Remotion 包装。先看有字幕的粗剪，通过后再选简单口播包装或高级口播包装。两路精剪都提供中英双语字幕，剪映的英文可单独调整。逐条验收，满意后导出高清成片，剪映另交手动可调的独立草稿。

## 内容

| 位置 | 内容 |
|---|---|
| `AGENTS.md` | AI 执行手册，从这里开始 |
| `skills/live-clip` | 选题、按需重构、粗剪试听、剪映分层包装 |
| `skills/hook-opening` | 开头方法和钩子库 |
| `skills/jianying-draft` | 剪映方式的草稿读写、多原片剪辑及高清导出 |
| `skills/remotion-cut` | Remotion 方式的转写、粗剪气口与基本字幕、Studio 试听 |
| `skills/behind-word-viz` | 简单口播包装、模板、中文字体和音效 |
| `skills/pip-board-viz` | 高级口播包装、模板、中文字体和音效 |
| `tools/gate.py` | Codex 分阶段过关检查 |
| `tools/render_helper.py` | 渲染助手：在沙箱外替 Codex 跑渲染、预览、抠像、导出 |
| `tools/render_request.py` | Codex 在沙箱里给渲染助手提交请求 |
| `prompts/codex-start.md` | Codex 读源码启动提示词 |
| `cases` | 简单口播包装 5 个案例的源码 |
| `cases/pip-board` | 高级口播包装 5 个案例的源码 |

## 环境

本工具包运行环境包括 macOS、Python 3.10 以上、FFmpeg 和 Apple 命令行工具。Remotion 另需 Node.js 和 pnpm 10。首次运行前请把 Cherolina.otf 安装到「字体册」的个人字体库。准备时会从本机读取这款手写字体，并用包内文件建立一份本机版本记录，渲染助手依此核对工具。还会准备 Python 环境、两套字体和语音转写模型。在工具包目录运行 `../../scripts/prepare.sh common`，选好方式后只准备对应的一路，参数改为 `jianying` 或 `remotion`。

## 用 Codex 默认沙箱时：开两个终端

Codex 的默认沙箱（`workspace-write`）里 Chromium 和 Vision 起不来，Remotion 的预览、渲染、抠像都会失败。不用关沙箱，另开一个普通终端跑渲染助手：

```bash
# 在这份 Skill 的 kits/behind-word-video-kit 目录中，普通终端一直开着
source .venv/bin/activate
python3 tools/render_helper.py
```

- 由 pnpm 按 `tools/pnpm-lock.yaml` 准备依赖。先复用本机共享仓，同版本的两个包装共用 `~/.render-helper/` 下的依赖副本及渲染浏览器。首次安装、缓存缺失或升级时才需要下载，工程文件、渲染缓存和成片仍会占空间。APFS 支持时克隆共享文件。普通终端可直接用 `python3 tools/render_helper.py --install-project "$P"`，沙箱按执行手册使用助手。请勿单独装依赖或清理全局共享仓。
- 成片默认只能导到工程目录里。要直接导到别处：`python3 tools/render_helper.py --allow-output ~/Movies/成片`。
- 助手启动时会按本机版本记录核对工具。如果这一份发行文件损坏，可从留存的同版 Skill 压缩包恢复。
- `~/.render-helper/` 必须在沙箱写不到的地方（默认就是）。如果你给 Codex 额外开了主目录的写权限，用 `--state <目录>` 换一个它写不到的位置。

助手只做固定的几件事（预览、单帧、联系表、抠像、人脸跟踪、封面抠像、HDR 转 SDR、闸门里的渲染、导出），命令由它自己拼，不接受任意命令；导出前仍要过精剪验收并有本版满意并导出的确认。子进程不带你终端里的环境变量（令牌、代理、SSH 都不带），不运行工程自定义的安装脚本。

渲染助手会在沙箱外运行工程代码，Studio 端口在本机可访问。只对信任的工程启动助手，用完后在该终端按 Control + C 关闭。

## 预览案例

以下命令在工具包的临时副本中演示。不要在原始案例中生成工程、素材或安装文件。

```bash
python3 cases/prepare_case.py 01-1104-创业是事找人
python3 tools/render_helper.py --install-project "cases/01-1104-创业是事找人"
pnpm --dir "cases/01-1104-创业是事找人" exec remotion studio src/index.ts
```

高级口播包装案例：

```bash
python3 cases/pip-board/prepare_case.py 01-1022-只打顺风局上不了分
python3 tools/render_helper.py --install-project "cases/pip-board/01-1022-只打顺风局上不了分"
pnpm --dir "cases/pip-board/01-1022-只打顺风局上不了分" exec remotion studio src/index.ts
```

案例不含原片，预览时人物位置是灰色占位，包装、字幕、标题和动效都是真实的。
