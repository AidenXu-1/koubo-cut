<h1 align="center">Koubo Cut</h1>

<p align="center"><strong>把口播、直播和访谈剪成带中英字幕的竖屏短片。</strong></p>
<p align="center">macOS · Codex Skill</p>
<p align="center">
  <a href="#开始使用"><strong>下载与安装</strong></a> ·
  <a href="#剪辑流程">剪辑流程</a> ·
  <a href="kits/behind-word-video-kit/README.md">使用手册</a>
</p>

## 两种包装风格

| 风格 | 画面效果 |
| --- | --- |
| **简单口播包装** | 关键词随口播出现，在人物身后露出。 |
| **高级口播包装** | 人物留在圆窗，图解跟着讲述展开。 |

## 剪辑流程

```mermaid
---
config:
  flowchart:
    rankSpacing: 20
    padding: 8
---
flowchart TD
    A["发视频，说明素材类型"] --> B["AI 列选题和开头，你选哪几条"]
    B --> C["选剪辑方式"]
    C --> D["看粗剪，确认内容和字幕"]
    D --> E["选包装风格"]
    E --> F["看精剪，满意后导出"]
```

| 剪辑方式 | 修改和交付 |
| --- | --- |
| **剪映草稿仿写** | 可以手动改草稿，交付可编辑草稿和高清 MP4。 |
| **Remotion 包装** | 由 AI 调整镜头和动效，交付高清 MP4。 |

每条可以单独选剪法，两种剪法都支持简单和高级包装。粗剪、精剪都可以改完再确认。

## 开始使用

1. 下载 [koubo-cut.zip](https://github.com/AidenXu-1/koubo-cut/releases/latest/download/koubo-cut.zip)。解压后，把包含 `SKILL.md` 的整个 `koubo-cut` 文件夹放到 `~/.codex/skills/`。
2. 重启 Codex，发一条或多条视频，说明是计划好的口播还是现场记录。有稿可以一起发。

```text
用 $koubo-cut 看完这场直播，列出选题和开头原话，等我选好再剪。
```

<details>
<summary>首次运行需要准备什么？</summary>

- 共用工具为 Python 3.10 或更高版本、FFmpeg、Git 和 Apple 命令行工具。首次准备需要联网下载转写模型。
- 在「字体册」安装片头用的手写字体，确认文件在 `~/Library/Fonts/Cherolina.otf`。
- 剪映方式需要 Mac 版剪映专业版。Remotion 方式需要 Node.js 18 或更高版本和 pnpm 10。

[查看环境准备和排查方法](kits/behind-word-video-kit/README.md)

</details>
