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
    rankSpacing: 14
    padding: 6
---
flowchart TD
    A["发视频，选片段和开头"] --> B["选剪法"]
    B --> C["看粗剪，检查内容和字幕"]
    C --> D["选包装风格"]
    D --> E["看精剪，满意再导出"]
    classDef choice stroke:#3185de,stroke-width:2px
    class B,D choice
```

粗剪里有想留的话被剪掉了，或者字幕打错了，直接告诉 Codex。你在剪映里改完，保存好，再让 Codex 接着剪。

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
