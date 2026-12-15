# Koubo Cut

把口播、直播回放或访谈发给你平时用的 AI 助手。Koubo Cut 会列出能剪的短片和每条的开头。你挑好内容，再选剪法。

**macOS** · 默认竖屏 9∶16 · 成片带中英双语字幕

[**下载安装包**](https://github.com/AidenXu-1/koubo-cut/releases/latest/download/koubo-cut.zip) · [快速开始](#快速开始) · [剪辑流程](#剪辑流程) · [示例工程](kits/behind-word-video-kit/cases/README.md)

## 快速开始

在 Mac 上用支持 Agent Skills 的助手。助手需要能读本机素材、运行剪辑命令和看预览。

1. 解压 `koubo-cut.zip`，把整个 `koubo-cut` 文件夹放到助手的 Skills 目录。
2. 新开对话，附上视频或告诉助手视频放在哪。可以直接这样说。

```text
用 koubo-cut 看这场直播。把能单独剪成短片的几段列出来，
写上每条的开头原话和时间点。等我选好再剪。
```

<details>
<summary>安装目录和首次准备</summary>

| 助手 | 把 koubo-cut 放到这里 |
| --- | --- |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `~/.agents/skills/` |

其他助手按自己的 Skills 安装说明放置。

- 两条路线都需要 Python 3.10 或更新版、FFmpeg、Git 和 Apple 命令行工具。第一次用要联网下载转写模型。
- 用 Mac 的「字体册」安装片头用的 `Cherolina.otf`，确认文件在 `~/Library/Fonts/Cherolina.otf`。
- 选剪映需要 Mac 版剪映专业版。选 Remotion 需要 Node.js 18 或更新版和 pnpm 10。

[环境准备和排查方法](kits/behind-word-video-kit/README.md)

</details>

## 剪辑流程

<a href="docs/workflow.png">
  <picture>
    <source media="(max-width: 640px)" srcset="docs/workflow-mobile.png">
    <img src="docs/workflow.png" width="1060" alt="三步剪辑流程。先选素材类型。规划好的口播视频尽量附文案、脚本或框架，没稿也能剪。未规划好的口播视频包括直播聊天、线下演讲。再选剪哪些、用剪映还是 Remotion，粗剪通过才选简单或高级包装，精剪确认后导出 MP4。">
  </picture>
</a>

[查看文字版剪辑流程](SKILL.md)

## 两种剪法，两种包装

两种剪法都出高清 MP4。用剪映还会拿到草稿，可以打开接着改。

| 剪法 | 怎么改 |
| --- | --- |
| **剪映草稿仿写** | 在剪映里自己挪片段、改字幕 |
| **Remotion 包装** | 看预览，告诉助手哪段动画或画面要改 |

粗剪满意了，再选包装。剪映和 Remotion 都能做下面两种。

| 包装 | 画面长什么样 |
| --- | --- |
| **简单口播包装** | 说到重点时，几个字会从人物身后露出来 |
| **高级口播包装** | 人物留在小圆窗里，旁边的图跟着讲解一步步展开 |

[使用手册](kits/behind-word-video-kit/README.md) · [版本记录](https://github.com/AidenXu-1/koubo-cut/releases) · [报告问题](https://github.com/AidenXu-1/koubo-cut/issues)
