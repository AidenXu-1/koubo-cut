import React from "react";
import { AbsoluteFill } from "remotion";
import { Chip, useT } from "../kit";
import { E, lerp, ramp } from "../lib/anim";
import { C, F } from "../lib/theme";
import { At, Card, KeyLine } from "../pipkit";
import { Big, Chain, Checklist, Chips, FullImage, Icons, LowShade, Seg } from "../speechkit";

/**
 * 1022切6 挣钱是一种状态（89.7s，1.18 倍速后）。分镜见 storyboard.md。
 * 直播近景：下巴 y≈1330，字幕 y≈1460–1540，标题常驻 y≈170–480。
 * 「先无债一身轻」「挣钱是一种状态」就是开头标题，画面里不再重复做重点字，只推镜。
 */

/** 点 → 线 → 层：挣钱不是某一个点，是一条线、一个层 */
const PointLineLayer: React.FC<{ dot: number; dotOff: number; line: number; layer: number; here: number; out: number }> = ({ dot, dotOff, line, layer, here, out }) => {
  const T = useT();
  if (T < dot - 0.3 || T > out + 0.5) return null;
  const op = 1 - ramp(T, out - 0.2, out + 0.3);
  const d = ramp(T, dot, dot + 0.4, E.back);
  const dOff = ramp(T, dotOff, dotOff + 0.4);
  const l = ramp(T, line, line + 0.7, E.inOut);
  const y = ramp(T, layer, layer + 0.8, E.inOut);
  const h = ramp(T, here, here + 0.5, E.back);
  const x0 = 170, x1 = 910, cy = 1030;
  const label = (text: string, at: number, x: number, yy: number, accent?: boolean) => (
    <At cx={x} cy={yy}><Chip text={text} at={at} size={40} accent={accent} /></At>
  );
  return (
    <AbsoluteFill style={{ opacity: op }}>
      {/* 层：一整片向下铺开的面 */}
      <div style={{ position: "absolute", left: x0, top: cy, width: x1 - x0, height: 300 * y, background: "linear-gradient(180deg, rgba(255,236,138,0.32), rgba(255,236,138,0.06))", borderTop: y > 0 ? `3px solid ${C.accent}` : undefined, borderRadius: "0 0 18px 18px" }} />
      {/* 线 */}
      <div style={{ position: "absolute", left: x0, top: cy - 4, width: (x1 - x0) * l, height: 8, borderRadius: 4, background: C.accent, boxShadow: "0 0 18px rgba(255,236,138,0.6)" }} />
      {/* 点：先出现，再变灰 */}
      <div style={{ position: "absolute", left: 540 - 26 * d, top: cy - 26 * d, width: 52 * d, height: 52 * d, borderRadius: "50%", background: dOff > 0 ? `rgba(237,237,237,${1 - 0.6 * dOff})` : "#EDEDED", boxShadow: "0 0 24px rgba(255,255,255,0.4)" }} />
      {T < dotOff + 0.6 && <div style={{ opacity: 1 - dOff }}>{label("某一个点", dot, 540, cy - 110)}</div>}
      {T >= line && label("一条线", line + 0.2, 540, cy - 110)}
      {T >= layer && label("一个层", layer + 0.2, 540, cy + 160, true)}
      {/* 你现在的位置：层上插一面小旗 */}
      {h > 0 && (
        <div style={{ position: "absolute", left: 700, top: cy - 120 * h, width: 6, height: 120 * h, background: "#fff" }}>
          <div style={{ position: "absolute", left: 6, top: 0, padding: "8px 18px", background: "#fff", color: "#141414", fontFamily: F.sans, fontWeight: 700, fontSize: 34, whiteSpace: "nowrap", opacity: h, borderRadius: "0 10px 10px 0" }}>你现在的位置</div>
        </div>
      )}
    </AbsoluteFill>
  );
};

export const Ch06: React.FC = () => (
  <>
    {/* 开头：暴发户家里写个「拆」字，他还在穷人阶层（Codex 生成的城中村拆字墙） */}
    <FullImage img="img/chai.jpg" w={1086} h={1448} from={1.4} to={3.75} />
    <Seg from={2.85} to={3.75}>
      <At cx={540} cy={1330}><Chip text="还在穷人阶层" at={2.9} size={48} accent /></At>
    </Seg>

    <LowShade at={5.2} to={7.7} />
    <Seg from={5.2} to={7.7}>
      <Chips cy={1395} size={44} items={[{ text: "先把钱还上", at: 5.4, accent: true }]} />
    </Seg>

    {/* 少充会员：Grok bot 就够了，Codex 别充了 */}
    <Seg from={7.7} to={12.5}>
      <Icons cy={1010} size={280} gap={90} items={[{ img: "img/grokbot.png", name: "Grok bot", at: 9.35, tag: "足够了" }, { img: "img/codex.png", name: "Codex", at: 10.85, strike: 11.6 }]} />
      <At cx={540} cy={1380}><Chip text="少充点会员" at={7.9} size={44} /></At>
    </Seg>
    {/* 接私活、小红书卖小东西，先赚点钱 */}
    <Seg from={12.6} to={16.6}>
      <Card img="img/xhs.png" kind="icon" cx={540} cy={990} w={380} at={13.9} name="小红书" />
      <Chips cy={1380} size={42} items={[{ text: "接私活", at: 13.15 }, { text: "卖简单的小东西", at: 15.3 }, { text: "先赚点钱", at: 16.1, accent: true }]} />
    </Seg>

    <KeyLine text="苍蝇也是肉" at={17.1} out={18.4} en="every penny" size={130} top={1260} />

    <LowShade at={18.8} to={22.0} />
    <Seg from={18.8} to={20.7}>
      <Chain cy={1395} size={40} items={[{ text: "打几份工", at: 18.9 }, { text: "把钱顶上去", at: 19.85, accent: true }]} />
    </Seg>
    <Seg from={20.9} to={22.0}>
      <At cx={540} cy={1395}><StrikeChip text="创业" at={21.0} strikeAt={21.4} /></At>
    </Seg>

    <KeyLine text="愿赌服输" at={24.6} out={25.6} en="own it" size={140} top={1250} />

    <LowShade at={26.2} to={28.9} />
    <Seg from={26.2} to={28.9}>
      <Chain cy={1395} size={38} items={[{ text: "还清上次的债", at: 26.5 }, { text: "轻身上阵", at: 27.45 }, { text: "下次再来", at: 28.05, accent: true }]} />
    </Seg>

    <KeyLine text="动作会变形" at={29.55} out={31.0} en="out of shape" size={130} top={1260} />

    <LowShade at={34.6} to={39.4} />
    <Seg from={34.6} to={39.4}>
      <Chips cy={1395} size={40} items={[{ text: "让自己忙起来", at: 34.9, dim: 36.0 }, { text: "问题一直都在", at: 36.0, accent: true }, { text: "睡不着觉", at: 38.0 }]} />
    </Seg>

    {/* 不是一个点，是一条线、一个层 → 你现在的位置 */}
    <PointLineLayer dot={47.0} dotOff={49.45} line={50.3} layer={51.8} here={56.8} out={57.4} />
    <Seg from={45.3} to={57.4}>
      <At cx={540} cy={1440}><Chip text="收入大概是多少" at={55.5} size={38} /></At>
    </Seg>

    <LowShade at={58.3} to={64.6} />
    <Seg from={58.3} to={60.4}>
      <Chips cy={1395} size={42} items={[{ text: "以前做生意挣到过", at: 58.6, strike: 59.6 }]} />
    </Seg>
    <Seg from={61.9} to={64.6}>
      <Big cy={1300} text="捡了 100 多块" at={62.0} size={84} />
      <Chips cy={1405} size={38} items={[{ text: "捡到过钱", at: 63.0, strike: 64.1 }, { text: "挣到过钱", at: 63.6, strike: 64.2 }]} />
    </Seg>

    <LowShade at={68.5} to={69.5} />

    {/* 能挣钱的状态 */}
    <Seg from={69.5} to={79.9}>
      <Checklist cy={1030} w={720} title="能挣钱的状态" at={69.7} size={44} items={[
        { text: "自己的生意", at: 70.45 }, { text: "持续收入的方式", at: 71.6 }, { text: "脱颖而出的技能", at: 73.6 }, { text: "跟别人不一样的点", at: 75.0 },
      ]} />
      <Big cy={1370} text="随时想挣就能挣" at={77.5} size={86} />
    </Seg>

    <LowShade at={85.4} to={89.7} />
    <Seg from={85.4} to={89.7}>
      <Chain cy={1395} size={38} items={[{ text: "挣到钱了", at: 85.6 }, { text: "又花了", at: 87.2 }, { text: "相当于没存在过", at: 88.2, accent: true }]} />
    </Seg>
  </>
);

/** 单个胶囊被划掉（红线） */
const StrikeChip: React.FC<{ text: string; at: number; strikeAt: number }> = ({ text, at, strikeAt }) => {
  const T = useT();
  const s = ramp(T, strikeAt, strikeAt + 0.3, E.inOut);
  return (
    <div style={{ position: "relative" }}>
      <div style={{ opacity: lerp(1, 0.55, s) }}><Chip text={text} at={at} size={52} /></div>
      <div style={{ position: "absolute", left: -16, right: -16, top: "50%", height: 9, borderRadius: 5, background: "#FF6B5B", transformOrigin: "0 50%", scale: `${s} 1`, rotate: "-8deg" }} />
    </div>
  );
};
