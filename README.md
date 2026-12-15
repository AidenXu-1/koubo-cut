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

```mermaid
---
config:
  flowchart:
    diagramPadding: 4
    rankSpacing: 20
    padding: 8
---
flowchart LR
    A("<b>挑内容</b><br/><b>是什么素材？</b><br/>录好的口播／现场<br/><b>剪哪几条？</b><br/>全选／选几条<br/>重找／补漏")
    B("<b>看粗剪</b><br/><b>用什么剪？</b><br/>剪映／Remotion<br/><b>粗剪可以过吗？</b><br/>看内容和字幕<br/>通过／再改")
    C("<b>看精剪</b><br/><b>用哪种包装？</b><br/>简单／高级<br/><b>这版能导出吗？</b><br/>看画面和声音<br/>导出／再改")
    A --> B --> C
    classDef phase fill:#3b82f61a,stroke:#4c81ab,stroke-width:1px
    class A,B,C phase
```

- 现场素材包括直播、访谈和线下记录。提前录好的口播有稿就一起发。
- 粗剪通过才选包装。要重找片段，可以给个关键词或时间点。自己改了剪映草稿，保存后再接着剪。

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
