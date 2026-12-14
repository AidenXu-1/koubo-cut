# 组件用法（`src/kit.tsx` 基础层 + `src/kit2.tsx` 母题动效）

坐标：1080×1920，`x/y` 是元素中心。前景放 y≈110–740。时间单位秒，用 `T("字幕开头")` / `T("字幕开头+0.5")` 取。

## 外壳

| 组件 | 说明 |
|---|---|
| `Clip n subs behind title wins titleTop overlayOnly` | 每条切片的外壳，图层顺序已排好（见 SKILL 图层表）。`title={[第一行, 第二行或空串, 手写英文]}`，自定义标题可在同文件用 `const OPENING_TITLE` 声明三项、`const OPENING_END` 声明退场秒数，仍检查实际画面；`wins` = 有前景时顶部压暗的时段（关键词时段自动加入）；`overlayOnly` 只出叠加层（透明底，给剪映用） |
| `Appear from to x y enter rot exitTo move sfx float z` | 所有前景元素的进出场容器。`enter`: pop / up / left / right / drop / fade；出场默认淡出+模糊；`exitTo={{x,y,rot}}` 甩出画面；`move={{at,x,y,scale,rot}}` 中途挪位（唐僧缩到路口） ；`float` 默认轻浮动，图表类关掉 |
| `Sfx at name lead` | 音效：pop click pos1-3 whoosh hu blow shutter stamp boom rise cash page type slide chalk beep gear |

## 字

| 组件 | 说明 |
|---|---|
| `Behind` | 关键词，**别手写**：写 `_work/behind_spec.json` 跑 `behind_place.py`，Clip 自动渲染。`dimAt` 到点变灰下沉（价值掉没了） |
| `Pill text size kind prefix` | 标签。猴尊宋体无底框；`prefix="①"` 出上方小号黄色「01」；kind: key/dark 白、dim 灰、red 红 |
| `Tag text size` | 纯猴尊宋体字（「许家印」「MBTI」这种单个名词） |
| `Stamp text at size rot color` | 印章（落下有回弹），否定/结论用；红色给「错的」「BAD END」，白色给中性 |
| `Count at from to prefix suffix` | 数字滚动（「-500→-600」用红） |
| `Ticker words title size` | 逐词卡：同一时间只显示一个词，上一个往上退。列举（「助力/加杠杆/提效」「漫剧/数字人/文案」）一律用它，**不要一屏排一堆胶囊** |
| `Subtitles` / `Title` | 外壳已带，不用手写 |

## 图

| 组件 | 说明 |
|---|---|
| `Card src w caption dimmed` | 真图卡：直角白边 + 投影；`caption` 卡底小字（「唐僧」「这有个猴」）。图放 `public/img/`，≤1400px |
| `FallAway at delay dir` | 包住任何元素：到点褪色 → 歪着掉出画面（「这不是什么资源」金币、「不用」塔罗牌） |
| `Knock at=[..]` | 包住元素：到点震一下（「敲敲门」「当当当」） |

## 母题动效

| 组件 | 用在什么话上 |
|---|---|
| `People n at leaveAt bubbleAt` / `Person` | 一排小人：「这群人有了」；`bubbleAt` 头顶冒「巴拉巴拉」=一群嘴；`leaveAt` 依次往右走掉=放他们走 |
| `Crowd n at you fadeFrom fadeDur perRow size allBright` | 一群人 + 白色「你」；`fadeFrom` 别人依次变暗（都死光了 / 被你赢掉） |
| `Bars rows at` | 横条对比：同事 vs 你（倒数第一）、他三年 vs 你一年 |
| `LifeLine points` | 人生曲线 `[标签, 高度0–1, 顺不顺, 出现秒]`，顺白、不顺红，到点画出下一段 |
| `Fork3 from labels stem` | 从一点分出 2–3 条路，`[文字, 出现秒, 颜色]` |
| `Loop` | 一直转的双箭头（内耗） |
| `Calendar at mark` | 月历一天天点过去只亮一天（月更） |
| `Bubble text side` / `Typing` | 聊天气泡（右=自己白底，左=AI 深灰）/ AI「输入中」三点一直跳 |
| `InputBox words prefix placeholder` | 输入框打字，到点换词（「我想提效→总结→替代」）；空的就是「你不问它就一直等」 |
| `People2` | 两排小人（组织结构） |

更多一次性的（swap 两个词绕着换位、取经路画线、×100 + 一叠仕女图扇开、galgame 选项和光标、文件名一行行打出来 + 未提交印章、分叉路高亮一条光点跑过去）见 `cases/01-1104-创业是事找人/src/C1.tsx`、`cases/02-1104-不选也是一种选择/src/C4.tsx`，照抄改词即可。
