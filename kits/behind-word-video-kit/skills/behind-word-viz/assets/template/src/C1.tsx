import React from "react";
import { C1_DUR, C1_SUBS } from "./data";
import { BEHIND_C1 } from "./behind";
import { Appear, Card, mkT, People, Pill, Stamp, Sfx } from "./kit";
import { Clip, FallAway, Ticker } from "./kit2";

/* 示例分镜（按新稿整段重写）。
 * 时间一律用 T("字幕开头文字") / T("字幕开头+0.5") 卡台词，说到才出现。
 * 画面分三层：Clip 外壳（口播、黑透、顶部压暗、关键词、抠像人物、字幕、标题）→ 这里写的前景（真图卡、动效、少量标签）。
 * 前景只放人头顶以上 y≈110–740；关键词写在 _work/behind_spec.json，由 behind_place.py 算位置。 */
const T = mkT(C1_SUBS, C1_DUR);

export const C1: React.FC<{ overlayOnly?: boolean }> = ({ overlayOnly }) => {
  const dur = C1_DUR;
  // 示例时间点：换成 T("…") 卡你的台词
  // 前景和关键词都要等开头标题收起（7.5s）后再出
  const a = 7.8, b = Math.min(16, dur * 0.4), c = Math.min(24, dur * 0.6), d = Math.min(32, dur * 0.8);
  const wins: [number, number][] = dur >= 20 ? [[a, b], [b, c], [c, d]] : [];   // 顶部压暗托底的时间段（有前景元素时）
  void T;
  return (
    <Clip n="c1" subs={C1_SUBS} behind={BEHIND_C1} title={["第一行标题", "第二行标题?", "english"]} wins={wins} overlayOnly={overlayOnly}>
      {/* 示例时间点按 20 秒以上写；更短的片子先不出示例前景，免得时间倒序报错 */}
      {dur >= 20 ? <>
      {/* 序号标签：只有序号用黄色 */}
      <Appear from={a} to={b} x={300} y={330} enter="up" sfx="pop"><Pill text="先想事" size={88} kind="key" prefix="①" /></Appear>
      <Appear from={a + 1} to={b} x={780} y={330} enter="up" sfx="pop"><Pill text="再找人" size={88} kind="key" prefix="②" /></Appear>

      {/* 真图卡：直角白边 + 投影，落下后轻浮 */}
      <Appear from={b} to={c} x={540} y={400} enter="drop" sfx="shutter"><Card src="img/xyj_tang_seng.jpg" w={330} caption="唐僧" /></Appear>

      {/* 否定 = 褪色后掉出画面，不用划线 */}
      <Appear from={c} to={d} x={540} y={330} enter="up" sfx="shutter"><FallAway at={c + 1.5}><Card src="img/coins.jpg" w={520} /></FallAway></Appear>

      {/* 一组小人 / 逐词卡 / 盖章 都在 kit、kit2 里，用法看 references/components.md */}
      <Appear from={d} to={dur} x={540} y={330} enter="fade" float={false}><People n={6} at={d} size={100} leaveAt={d + 2} /></Appear>
      <Appear from={d + 3} to={dur} x={540} y={560} enter="fade" float={false}><Ticker words={[[d + 3, "一个词"], [d + 4.5, "一次只出一个"]]} /></Appear>
      <Appear from={dur - 2} to={dur} x={820} y={620} enter="fade" float={false}><Stamp text="印章" at={dur - 2} size={70} /></Appear>
      <Sfx at={dur - 2} name="stamp" />
      </> : null}
    </Clip>
  );
};
