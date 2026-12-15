# Koubo Cut

把口播、直播回放或访谈发给 Codex。Koubo Cut 会把能剪的片段列出来，告诉你每条从哪句话开头。你挑完，再选剪法。

**macOS + Codex** · 默认竖屏 9∶16 · 成片带中英双语字幕

[**下载安装包**](https://github.com/AidenXu-1/koubo-cut/releases/latest/download/koubo-cut.zip) · [快速开始](#快速开始) · [看示例工程](kits/behind-word-video-kit/cases/README.md)

## 快速开始

1. 解压 `koubo-cut.zip`。在访达按 `⌘⇧G`，输入 `~/.codex/skills/`，把整个 `koubo-cut` 文件夹放进去。
2. 重启 Codex，新开一个对话，附上视频。说一下是专门录的口播，还是直播、访谈一类的素材。有稿子可以一起发。

```text
用 $koubo-cut 看一遍这场直播。帮我找出能单独剪成短片的几段，
把每条的开头原话和时间点写出来。等我选好再剪。
```

<details>
<summary>第一次用要装什么</summary>

- 通用工具是 Python 3.10 或更新版、FFmpeg、Git 和 Apple 命令行工具。第一次用要联网下载语音转写模型。
- 片头手写字用 `Cherolina.otf`。用 Mac 的「字体册」安装后，确认文件在 `~/Library/Fonts/Cherolina.otf`。
- 剪映用 Mac 版剪映专业版。选 Remotion 要装 Node.js 18 或更新版和 pnpm 10。

[环境准备和排查方法](kits/behind-word-video-kit/README.md)

</details>

## 剪辑流程

```mermaid
---
config:
  flowchart:
    rankSpacing: 24
    padding: 11
    wrappingWidth: 300
---
flowchart TD
    A("<b>挑要剪的内容</b><br/>你发视频，Codex 列选题和开头<br/>你挑想剪的几条")
    B("<b>看粗剪</b><br/>Codex 剪出初版给你看<br/>你检查内容、节奏和字幕")
    C("<b>看精剪</b><br/>Codex 按你选的风格做包装<br/>你满意了，再让它导出 MP4")
    A -->|内容定了，选剪法| B
    B -->|粗剪满意了，选包装| C
    classDef phase fill:#3b82f61a,stroke:#4c81ab,stroke-width:1px
    class A,B,C phase
```

哪段要改，直接告诉 Codex。自己改了剪映草稿，保存后再让它接着剪。

## 两种剪法，两种包装

两种剪法都出高清 MP4。用剪映还会拿到草稿，可以打开接着改。

| 剪法 | 怎么改 |
| --- | --- |
| **剪映草稿仿写** | 在剪映里自己挪片段、改字幕 |
| **Remotion 包装** | 看预览，告诉 Codex 哪段动画或画面要改 |

粗剪满意了，再选包装。剪映和 Remotion 都能做下面两种。

| 包装 | 画面长什么样 |
| --- | --- |
| **简单口播包装** | 说到重点时，几个字会从人物身后露出来 |
| **高级口播包装** | 人物留在小圆窗里，旁边的图跟着讲解一步步展开 |

[使用手册](kits/behind-word-video-kit/README.md) · [版本记录](https://github.com/AidenXu-1/koubo-cut/releases) · [报告问题](https://github.com/AidenXu-1/koubo-cut/issues)
