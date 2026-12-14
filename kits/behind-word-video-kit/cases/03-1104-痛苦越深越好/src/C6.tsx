import React from "react";
import { Audio, Sequence, interpolate, staticFile } from "remotion";
import { C6_DUR, C6_SUBS } from "./data";
import { BEHIND_C6 } from "./behind";
import { Appear, Card, mkT } from "./kit";
import { Bubble, Clip, FallAway, Fork3, Loop, Tag } from "./kit2";

/* BGM：Cornfield Chase。曲子 42.45s 管风琴进来对到「另一方面」(43.4s)，所以从片子 0.95s 开始放；
 * 高潮 110–118s 落在结尾 MBTI…100%。音量按曲子段落压：前奏钢琴保持原样，管风琴后压到约 -14～-17 dB，结尾 1.2s 淡出。 */
const BGM_AT = 0.95;
const bgmVol = (songT: number) =>
  interpolate(songT, [0, 32, 41, 43, 82, 86, 108, 112], [0.9, 0.9, 0.5, 0.2, 0.2, 0.17, 0.17, 0.15], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
const Bgm: React.FC = () => (
  <Sequence from={Math.round(BGM_AT * 30)} layout="none">
    <Audio src={staticFile("bgm/cornfield.mp3")} volume={(f) => bgmVol(f / 30) * interpolate(f / 30 + BGM_AT, [C6_DUR - 1.2, C6_DUR], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })} />
  </Sequence>
);

/* 切6 痛苦越深越好：情感危机（照片+一句气泡）→ 蝴蝶破蛹 = 蜕变 → 内耗循环 → 三岔路（执行力 / 不敢面对 / 心生恨）→ MBTI、星座、塔罗都掉出去 */
const T = mkT(C6_SUBS, C6_DUR);
export const C6: React.FC<{ overlayOnly?: boolean }> = ({ overlayOnly }) => {
  const t = {
    crisis: T("特别大的情感危机"), leave: T("你能不能不要离开我"), change: T("然后一边在不断地蜕变"), skill: T("然后就练出了本事"), next: T("下一个这样的灾难了"),
    neihao: T("你每天都在内耗之中"), only: T("只有你的现在的"),
    two: T("你的人生会有两个经历"), exe: T("学会了执行力"), afraid: T("都不敢去面对"), hate: T("他心生了恨"), but: T("但是你现在正好卡"),
    psy: T("它不需要什么心理咨询"), mbti: T("看你的MBTI"), star: T("测你的星座血型"), tarot: T("什么塔罗牌"), no: T("不用"), world: T("这个世界里边执行力低"),
  };
  const wins: [number, number][] = [[t.crisis, t.change], [t.change, t.next], [t.neihao, t.only], [t.two, t.but], [t.mbti, t.world]];
  return (
    <Clip n="c6" subs={C6_SUBS} behind={BEHIND_C6} title={["痛苦", "越深越好", "scar"]} wins={wins} overlayOnly={overlayOnly}>
      <Bgm />
      <Appear from={t.crisis} to={t.change} x={540} y={330} rot={-2} enter="up" sfx="shutter"><Card src="img/butterfly.jpg" w={600} /></Appear>
      <Appear from={t.leave} to={t.change} x={600} y={600} enter="up" sfx="pop"><Bubble text="你能不能不要离开我" side="right" size={50} /></Appear>

      <Appear from={t.change} to={t.next} x={540} y={330} rot={2} enter="up" sfx="shutter"><Card src="img/butterfly.jpg" w={380} /></Appear>

      <Appear from={t.neihao} to={t.only} x={540} y={330} enter="pop" sfx="gear" float={false}><Loop size={340} /></Appear>

      <Appear from={t.two} to={t.but} x={540} y={450} enter="fade" float={false}>
        <Fork3 from={t.two} stem="饿到一定时间" labels={[["执行力", t.exe, "#FFFFFF"], ["不敢面对", t.afraid, "#A6A6AE"], ["心生恨", t.hate, "#FF6A6A"]]} />
      </Appear>

      <Appear from={t.mbti} to={t.world} x={540} y={290} enter="pop" sfx="pop"><FallAway at={t.no} delay={0.25}><Tag text="MBTI" size={110} /></FallAway></Appear>
      <Appear from={t.star} to={t.world} x={270} y={470} rot={-6} enter="left" sfx="shutter"><FallAway at={t.no} delay={0.3} dir={-1}><Card src="img/zodiac.jpg" w={320} /></FallAway></Appear>
      <Appear from={t.tarot} to={t.world} x={810} y={470} rot={6} enter="right" sfx="shutter"><FallAway at={t.no} delay={0.35}><Card src="img/tarot.jpg" w={290} /></FallAway></Appear>
    </Clip>
  );
};
