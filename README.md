<h1 align="center">Koubo Cut</h1>

<p align="center">
  <strong>把口播、直播和访谈剪成中英双语短片</strong><br>
  AI 列选题和开头，你选要剪的内容。
</p>

<p align="center">
  <a href="https://github.com/AidenXu-1/koubo-cut/releases/latest/download/koubo-cut.zip"><strong>下载 Skill</strong></a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#剪辑流程">剪辑流程</a>
</p>

<p align="center"><sub>macOS · Codex Skill · 默认 9∶16 竖屏</sub></p>

## 剪法和包装怎么选

### 先选剪法

| 剪映草稿仿写 | Remotion 包装 |
| --- | --- |
| 在剪映里自己改片段和字幕 | 让 AI 调整画面和动效 |
| **可编辑草稿 + 高清 MP4** | **高清 MP4** |

### 粗剪确认后，再选包装

两种剪法都支持以下包装。

| 简单口播包装 | 高级口播包装 |
| --- | --- |
| 关键词随口播从人物身后露出 | 人物留在圆窗，图解随讲述展开 |

[查看两种包装的教学案例](kits/behind-word-video-kit/cases/README.md)

## 剪辑流程

```mermaid
---
config:
  flowchart:
    rankSpacing: 14
    padding: 6
---
flowchart TD
    A["发视频，挑选题和开头"] --> B["选剪辑方式"]
    B --> C["看粗剪，确认内容和字幕"]
    C --> D["选包装风格"]
    D --> E["看精剪，满意后导出"]
    classDef choice stroke:#3185de,stroke-width:2px
    class B,D choice
```

## 快速开始

1. 解压本页下载的 `koubo-cut.zip`，将整个 `koubo-cut` 文件夹放进 `~/.codex/skills/`。
2. 重启 Codex，发一条或多条视频，说明是规划口播还是现场记录。有文案或大纲可以一起发。

```text
用 $koubo-cut 看完这场直播，列出选题和开头原话，等我选好再剪。
```

<details>
<summary>首次运行要准备什么？</summary>

- 共用环境需要 Python 3.10 或更高版本、FFmpeg（含 ffprobe）、Git 和 Apple 命令行工具。首次准备需要联网下载转写模型。
- 用「字体册」安装片头用的手写字体，确认文件位于 `~/Library/Fonts/Cherolina.otf`。
- 剪映需要 Mac 版剪映专业版。Remotion 需要 Node.js 18 或更高版本和 pnpm 10。

</details>

[使用手册](kits/behind-word-video-kit/README.md) · [问题反馈](https://github.com/AidenXu-1/koubo-cut/issues)
