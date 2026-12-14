# 基础组件

所有时间参数都是**口播的绝对秒数**（`useT()` 返回全局秒），坐标是竖屏 1080×1920。可运行的写法见 `cases/pip-board/*/src/scenes/`。

## 时间工具 `lib/anim.ts`

- `ramp(T, a, b, ease=E.out)`：0→1，最常用。
- `kf(T, [[t,v],...], ease)` / `kfv(T, [[t,[x,y,z]],...])`：分段关键帧（标量 / 多维）。
- `env(T, a, b)`：入场 1、出场 0 的包络。
- `hash(n)` / `noise`：确定性随机。禁止 `Math.random()`，多 worker 渲染时每帧不一致会闪。
- `E.out / E.inOut / E.brake / E.back / E.in / E.linear`：缓动白名单。

## A-roll 轨道 `ARoll.tsx`

口播全程是**一条**轨道，只在形态之间连续补间。

- `FULL` 全屏，`PIP` 右上圆窗，`BACK` 放大 + 虚化 + 压暗。
- `AROLL_TRACK: [秒, 形态][]`：该秒前 0.35s 开始变形，0.85s 完成。每个 B-roll 镜头起点 = 一次形态切换。
- 人脸取景由 `config.ts` 的 `FACE_X/FACE_Y` 和 `src/faceTrack.json` 决定。窗口里人偏了就改这些值，不要改 MODES。

## 镜头容器

- `<Beat from={63.45} to={78.7}>`：一个镜头段。入场从景深外对焦进来，出场虚焦退走。前后 Beat 交叠 0.3s，就是对焦从 A 移到 B。
- `<Cam keys={[[t,[x,y,scale,rot]],…]}>`：摄像机，x/y 是画面中心偏移（px）。慢推用 `ease={E.linear}`。
- `<Depth d={i} focus={f}>`：景深，`focus` 用 `kf` 随口播切换。
- `<SideShade side="right" at to>`：压暗文字一侧，放在 Beat 外面。

## 文字

- `Key text at size`：猴尊宋体重点字，竖向渐变 #FFFFFF→#FFF3B7 + 淡黄辉光。`glow` 0.35–1；`stagger` 字间隔。
- `Label text at size color`：普通说明文字，逐字快速显现。
- `Reveal`：以上两者的底层。
- `Strike at`：包住元素，按实际宽度划删除线。
- `Counter from to at fmt style`：数字滚动，要渐变就把 `keyGradient` 展开进 style。

## 元素

- `Pop at out rise scaleFrom ease`：通用入场容器，`out` 给了就在那一刻退场。
- `Chip text at accent size icon`：胶囊；`accent` 为黄底黑字。
- `DrawLine d at dur w h`：SVG 线条按进度画出。
- 图标：`GitHubMark`、`StarIcon`、`Sparkle`。

## 截图取景器 `Shot`

```tsx
<Shot src="shots/page.jpg" pw={1600} ph={2200} frame={[90, 400, 900, 900]}
  cam={[[149.0,[1000,300,1400]], [150.6,[1220,230,900]]]}
  spots={[{ t: 150.4, rect: [1444,88,124,28], label: "重点" }]} tilt={4} />
```

- `pw/ph`：页面 CSS 尺寸 = 截图像素 ÷ 2。
- `frame`：取景器位置 [x,y,w,h]。
- `cam [t,[cx,cy,viewW]]`：看向页面 (cx,cy)，视宽越小越近。
- `spots`：聚焦区；`pins`：编号标记；`tilt`：Y 轴轻微透视（±4–7°）。

## AI 对话窗 `Chat`

```tsx
<Chat frame={[80,500,920,720]} size={36} msgs={[
  { role: "user", text: "我的目标是 [[____]]。", at: 40.9, type: 2.9 },
  { role: "ai", text: "好的……", at: 43.5 },
]} />
```

`[[…]]` 标黄；user 消息逐字打出；ai 消息先「思考」0.7s 再出字；`\n` 换行。

## 音效 `Sfx.tsx`

- 音效表 `S`：每个音效有 `from/to`、`lead`（提前量）和 `gain`。文件由 `prep_sfx.sh` 从本包 `assets/sfx` 复制。
- 卡点表 `CUES`：`[秒, 名字, {gain?, dur?}]`，`typing(t, dur)` 生成打字声。
- A-roll 形态切换的气流声自动生成。
- 常用映射：聚焦 → `shutter`；胶囊 → `pop`；打勾 → `click`；章节大字 → `boom`；数字滚动 → `rise`；删除线 → `chalk`；翻卡片 → `page`/`pages`；成功 → `pos1/2/3`；钱 → `cash`；机械 → `gear`/`gearlock`。
- 电平：人声峰值约 -3dB，音效峰值 -10 到 -16dB。

## 视觉 token `lib/theme.ts`

`C`（颜色）、`F`（字体）、`keyGradient`。`C.accent` = #FFEC8A。不要在 scenes 里写死色值。
