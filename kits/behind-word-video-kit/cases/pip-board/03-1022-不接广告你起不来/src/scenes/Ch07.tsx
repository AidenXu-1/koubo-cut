import React from "react";
import { AbsoluteFill } from "remotion";
import { Chip, Strike, useT } from "../kit";
import { E, lerp, ramp } from "../lib/anim";
import { C, F } from "../lib/theme";
import { At, Card, KeyLine } from "../pipkit";
import { Chain, Chips, FullImage, LowShade, Seg } from "../speechkit";

/**
 * 1022切7 不接广告你起不来（56.7s，1.18 倍速后）。分镜见 storyboard.md。
 * 直播近景：脸占画面中间（下巴 y≈1370，字幕 y≈1460–1540，标题常驻 y≈170–480），
 * 全屏段的字只压在下巴和字幕之间；要放图的段落人缩进右上圆窗，图放中间。
 */

/** 网状世界：一张节点网，单点变大被拦住 → 线向四周分力 → 整张网一起变亮变大 */
const NODES: [number, number][] = [
  [540, 1010], [330, 860], [750, 860], [250, 1100], [830, 1100], [380, 1290], [700, 1290], [540, 760], [150, 920], [930, 920], [180, 1300], [900, 1300],
];
const LINKS: [number, number][] = [
  [0, 1], [0, 2], [0, 3], [0, 4], [0, 5], [0, 6], [0, 7], [1, 7], [2, 7], [1, 3], [2, 4], [3, 5], [4, 6], [5, 6], [1, 8], [8, 3], [2, 9], [9, 4], [3, 10], [10, 5], [4, 11], [11, 6],
];
const Net: React.FC<{ at: number; solo: number; block: number; share: number; grow: number; out: number }> = ({ at, solo, block, share, grow, out }) => {
  const T = useT();
  if (T < at - 0.2 || T > out + 0.5) return null;
  const op = ramp(T, at - 0.1, at + 0.5) * (1 - ramp(T, out - 0.2, out + 0.3));
  const s0 = ramp(T, solo, solo + 0.6, E.back) * (1 - ramp(T, block, block + 0.35, E.inOut)); // 单点鼓起来，被拦回去
  const shake = T > block && T < block + 0.4 ? Math.sin((T - block) * 60) * 10 * (1 - (T - block) / 0.4) : 0;
  const lit = ramp(T, share, share + 1.2, E.inOut);
  const g = ramp(T, grow, grow + 0.8, E.back);
  return (
    <AbsoluteFill style={{ opacity: op }}>
      <svg width={1080} height={1920} style={{ position: "absolute", inset: 0 }}>
        {LINKS.map(([a, b], i) => {
          const p = ramp(T, at + 0.04 * i, at + 0.04 * i + 0.5, E.inOut);
          const l = clamp(lit * LINKS.length - i);
          const [x1, y1] = NODES[a];
          const [x2, y2] = NODES[b];
          return (
            <line key={i} x1={x1} y1={y1} x2={lerp(x1, x2, p)} y2={lerp(y1, y2, p)} strokeLinecap="round"
              stroke={l > 0 ? `rgba(255,236,138,${0.35 + 0.55 * l})` : "rgba(255,255,255,0.28)"} strokeWidth={lerp(3, 5, l)} />
          );
        })}
      </svg>
      {NODES.map(([x, y], i) => {
        const p = ramp(T, at + 0.05 * i, at + 0.05 * i + 0.5, E.back);
        const center = i === 0;
        const r = (center ? 34 : 22) * p * (1 + (center ? 1.6 * s0 : 0)) * (1 + 0.35 * g);
        const red = center ? s0 : 0;
        return (
          <div key={i} style={{ position: "absolute", left: x - r + (center ? shake : 0), top: y - r, width: 2 * r, height: 2 * r, borderRadius: "50%",
            background: red > 0.01 ? `rgb(${lerp(255, 255, red)},${lerp(236, 107, red)},${lerp(138, 91, red)})` : i === 0 || g > 0 ? C.accent : "#EDEDED",
            boxShadow: `0 0 ${18 + 30 * g}px rgba(255,236,138,${0.25 + 0.4 * g})` }} />
        );
      })}
    </AbsoluteFill>
  );
};
const clamp = (x: number) => Math.max(0, Math.min(1, x));

export const Ch07: React.FC = () => (
  <>
    {/* 开头：如果一个细胞逐渐地变强，那是癌症 —— 全屏显微镜下的癌细胞（NIH HeLa，公有领域） */}
    <FullImage img="img/hela.jpg" w={1600} h={1205} from={0.9} to={2.6} />
    <Seg from={2.15} to={2.6}>
      <At cx={540} cy={1330}><Chip text="癌症" at={2.15} size={52} accent /></At>
    </Seg>

    <KeyLine text="一定接" at={2.7} out={4.3} en="yes" size={140} top={1250} />

    <LowShade at={6.1} to={10.9} />
    <Seg from={6.1} to={10.9}>
      <Chain cy={1395} size={42} items={[{ text: "广告", at: 6.2, accent: true }, { text: "做成的关键", at: 7.6 }]} />
    </Seg>

    {/* 王者荣耀：我只想补兵，但这个阶段该参团了 */}
    <Seg from={11.3} to={16.1}>
      <Card img="img/wzry.png" kind="icon" cx={540} cy={860} w={440} at={11.6} name="王者荣耀" />
      <Chips cy={1290} size={44} items={[{ text: "踏踏实实补兵", at: 13.3, strike: 14.3 }, { text: "该参团了", at: 15.5, accent: true }]} />
    </Seg>

    <KeyLine text="那叫轴" at={18.45} out={20.1} en="stubborn" size={140} top={1250} />

    {/* 网状世界：不允许单点突破 → 分力给很多人 → 才能变强 */}
    <Net at={23.7} solo={26.4} block={27.4} share={28.4} grow={30.6} out={33.3} />
    <Seg from={23.7} to={33.3}>
      <At cx={540} cy={1440}>
        <Pop2 at={26.6} out={28.3} text="单点突破" strikeAt={27.4} />
      </At>
      <At cx={540} cy={1440}>
        <Pop2 at={28.6} text="分力给很多人" accent />
      </At>
    </Seg>

    <LowShade at={34.2} to={41.3} />
    <Seg from={34.2} to={41.3}>
      <Chain cy={1395} size={40} items={[{ text: "不接广告", at: 34.4 }, { text: "只拿流量", at: 38.0 }, { text: "纯赚", at: 39.4, accent: true, strike: 40.9 }]} />
    </Seg>

    {/* 被抬起来，就不会被当成癌症：开头那张癌细胞图回来，灰掉 */}
    <Seg from={41.4} to={46.9}>
      <Card img="img/hela.jpg" kind="photo" cx={540} cy={960} w={720} ratio={0.75} at={41.6} gray />
      <At cx={540} cy={1330}><Chip text="被一直抬起来" at={44.4} size={44} accent /></At>
    </Seg>
    <Seg from={46.0} to={46.9}>
      <At cx={540} cy={960}><Cross at={46.2} /></At>
    </Seg>

    <KeyLine text="分出去" at={47.3} out={49.6} en="share" size={150} top={1240} />

    <LowShade at={50.5} to={54.2} />
    <Seg from={50.5} to={54.2}>
      <Chips cy={1395} size={42} items={[{ text: "所有人比你还重视你的成功", at: 51.9, accent: true }]} />
    </Seg>

    <KeyLine text="你都懒不了" at={55.75} out={56.6} en="locked in" size={140} top={1250} />
  </>
);

/** 单个胶囊：可在某刻划掉 */
const Pop2: React.FC<{ at: number; out?: number; text: string; accent?: boolean; strikeAt?: number }> = ({ at, out, text, accent, strikeAt }) => {
  const chip = <Chip text={text} at={at} out={out} size={46} accent={accent} />;
  return strikeAt !== undefined ? <Strike at={strikeAt}>{chip}</Strike> : chip;
};

/** 在照片上打一个大叉 */
const Cross: React.FC<{ at: number }> = ({ at }) => {
  const T = useT();
  const a = ramp(T, at, at + 0.25, E.inOut);
  const b = ramp(T, at + 0.15, at + 0.4, E.inOut);
  const bar = (p: number, rot: number) => (
    <div style={{ position: "absolute", left: -260, top: -9, width: 520, height: 18, borderRadius: 9, background: "#FF6B5B", rotate: `${rot}deg`, transformOrigin: "50% 50%", scale: `${p} 1`, boxShadow: "0 0 24px rgba(255,107,91,0.6)" }} />
  );
  return (
    <div style={{ position: "relative", width: 0, height: 0, fontFamily: F.sans }}>
      {bar(a, 35)}
      {bar(b, -35)}
    </div>
  );
};
