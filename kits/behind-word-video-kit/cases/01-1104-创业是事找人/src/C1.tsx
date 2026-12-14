import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, Easing } from "remotion";
import { C1_DUR, C1_SUBS } from "./data";
import { BEHIND_C1 } from "./behind";
import { Appear, ARoll, Behind, Card, F, FPS, mkT, People, PersonFront, Pill, Scrim, Shade, Stamp, Subtitles, Title, Sfx } from "./kit";

/* 11-06 改版：上方少放字；关键词做成人物背后的大字（Behind）；多用真图。
 * 图层：A-roll → 顶部压暗 → 关键词 → 抠出来的人 → 卡片/图 → 字幕、标题（预览用） */
const T = mkT(C1_SUBS, C1_DUR);

/* 「先找人 → 再想事」两个词绕着交换位置 */
const Swap: React.FC<{ from: number; swap: number; to: number }> = ({ from, swap, to }) => {
  const f = useCurrentFrame();
  if (f < from * FPS - 1 || f > to * FPS + 1) return null;
  const k = spring({ frame: f - swap * FPS, fps: FPS, config: { damping: 16, stiffness: 110 } });
  const enter = spring({ frame: f - from * FPS, fps: FPS, config: { damping: 15 } });
  const out = interpolate(f, [to * FPS - 9, to * FPS], [1, 0], { extrapolateLeft: "clamp" });
  const L = 290, R = 790, Y = 400;
  const flipped = k > 0.5;
  const ren = (x: number, y: number, label: string, kind: "dim" | "key", pre: string) => (
    <div style={{ position: "absolute", left: x, top: y, transform: "translate(-50%,-50%)" }}>
      <Pill text={label} size={72} kind={kind} prefix={pre} />
    </div>
  );
  const xr = L + (R - L) * k, yr = Y + Math.sin(k * Math.PI) * 130;
  const xs = R + (L - R) * k, ys = Y - Math.sin(k * Math.PI) * 130;
  return (
    <div style={{ position: "absolute", inset: 0, opacity: Math.min(1, enter * 1.5) * out }}>
      <Sfx at={swap} name="whoosh" lead={0.3} />
      <div style={{ position: "absolute", left: 540, top: Y + 20, transform: "translate(-50%,-50%)", fontSize: 64, color: "#fff", fontFamily: F.key, opacity: 1 - Math.sin(k * Math.PI), textShadow: "0 2px 12px rgba(0,0,0,0.8)" }}>→</div>
      {ren(xr, yr, flipped ? "再找人" : "先找人", flipped ? "key" : "dim", flipped ? "②" : "①")}
      {ren(xs, ys, flipped ? "先想事" : "再想事", flipped ? "key" : "dim", flipped ? "①" : "②")}
    </div>
  );
};

/* 取经路：一条路从左往右画出来 */
const Road: React.FC<{ from: number; to: number }> = ({ from, to }) => {
  const f = useCurrentFrame();
  const p = interpolate(f, [(from + 0.1) * FPS, (from + 0.9) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  if (f < from * FPS || f > to * FPS) return null;
  const out = interpolate(f, [to * FPS - 9, to * FPS], [1, 0], { extrapolateLeft: "clamp" });
  return (
    <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0, opacity: out }}>
      <path d="M 140 460 C 360 410, 560 510, 960 410" stroke="#fff" strokeWidth={8} fill="none" strokeLinecap="round" pathLength={1}
        style={{ strokeDasharray: 1, strokeDashoffset: 1 - p, filter: "drop-shadow(0 4px 8px rgba(0,0,0,0.7))" }} />
      <text x={960} y={380} textAnchor="end" fontFamily={F.key} fontSize={46} fill="#fff" opacity={p}>西天 →</text>
    </svg>
  );
};

/* ×100 计数 + 一叠仕女图扇开 */
const Hundred: React.FC<{ at: number; to: number }> = ({ at, to }) => {
  const f = useCurrentFrame();
  if (f < at * FPS || f > to * FPS) return null;
  const n = Math.round(interpolate(f, [at * FPS, (at + 1.3) * FPS], [1, 100], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) }));
  const k = spring({ frame: f - at * FPS, fps: FPS, config: { damping: 9, stiffness: 220 } });
  return (
    <div style={{ position: "absolute", left: 880, top: 140, transform: `translate(-50%,-50%) scale(${0.6 + 0.4 * k})`, fontFamily: F.key, fontSize: 140, color: "#fff", filter: "drop-shadow(0 6px 16px rgba(0,0,0,0.8))", zIndex: 5 }}>×{n}</div>
  );
};
const Fan: React.FC<{ at: number; to: number }> = ({ at, to }) => {
  const f = useCurrentFrame();
  if (f < at * FPS || f > to * FPS) return null;
  const out = interpolate(f, [to * FPS - 9, to * FPS], [1, 0], { extrapolateLeft: "clamp" });
  return (
    <>
      {Array.from({ length: 6 }).map((_, i) => {
        const k = spring({ frame: f - (at + i * 0.12) * FPS, fps: FPS, config: { damping: 13 } });
        return (
          <div key={i} style={{ position: "absolute", left: 690, top: 400, transform: `translate(-50%,-50%) rotate(${(i - 2.5) * 7 * k}deg) translate(${(i - 2.5) * 40 * k}px, ${-20 * k}px)`, opacity: out * Math.min(1, k * 2) * 0.9, zIndex: 1 }}>
            <Card src="img/ladies.jpg" w={520} />
          </div>
        );
      })}
    </>
  );
};

/* 金币图：说到「这不是什么资源」时褪成灰色，再歪着掉出画面（不用划线） */
const Coins: React.FC<{ at: number }> = ({ at }) => {
  const f = useCurrentFrame();
  const g = interpolate(f, [at * FPS, (at + 0.4) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const fall = interpolate(f, [(at + 0.7) * FPS, (at + 1.3) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.quad) });
  return (
    <div style={{ transform: `translateY(${fall * 420}px) rotate(${fall * 14}deg)`, opacity: 1 - fall }}>
      <Sfx at={at + 0.7} name="blow" />
      <Card src="img/coins.jpg" w={520} dimmed={g * 0.85} />
    </div>
  );
};

export const C1: React.FC<{ overlayOnly?: boolean }> = ({ overlayOnly }) => {
  const t = {
    people: T("说我这群人有了"), what: T("我现在应该干什么"), model: T("你没有生意模式"),
    wrong: T("你不得先有业"), right: T("先想事再想人"), tang: T("唐僧没有"), monkey: T("这有个猴"), pig: T("这有个猪"),
    notso: T("他不是这么着的"), first: T("先有取经"), road: T("路上有谁是谁"), group: T("那你要这群人"),
    market: T("然后就做一帮市场的人"), mouth: T("那不就是一群嘴吗"), want: T("你要想创业"),
    core: T("里边的核心人员"), res: T("这不是什么资源"), loyal: T("他们顶多是忠诚"), noval: T("忠诚其实没什么"),
    west: T("就唐僧想西天取经"), ladies: T("女儿国的公主"), hundred: T("我就想要这100多个"), giveup: T("那就别取经了"),
    simple: T("可是我就想"), nomanage: T("你现在没有本事管"), letgo: T("放他们走就好了"),
  };
  const wins: [number, number][] = [[t.people, t.model], [t.wrong, t.group], [t.market, t.want + 0.6], [t.core, t.simple + 0.3], [t.nomanage, C1_DUR]];
  return (
    <AbsoluteFill style={{ background: overlayOnly ? "transparent" : "#000" }}>
      {overlayOnly ? null : <ARoll src="aroll_c1.mp4" />}
      {overlayOnly ? null : <Scrim part="top" />}
      <Shade wins={wins} />

      {/* ===== 人物背后的大字 ===== */}
{BEHIND_C1.map((b) => (
        <Behind key={b.id} from={b.from_} to={b.to} zh={b.zh} en={b.en} size={b.size} y={b.y} dimAt={b.dimAt} strikeAt={b.strikeAt} />
      ))}
      {overlayOnly ? null : <PersonFront src="person_c1.webm" wins={BEHIND_C1.map((b) => [b.from_, b.to] as [number, number])} />}
      {overlayOnly ? null : <Scrim part="bottom" />}

      {/* ===== 人物前面：图和动效 ===== */}
      <Appear from={t.people} to={t.model} x={540} y={330} enter="fade" float={false}><People n={6} at={t.people} size={110} /></Appear>

      <Swap from={t.wrong} swap={t.right} to={t.tang} />
      <Sfx at={t.wrong} name="pos1" />

      <Appear from={t.tang} to={t.group} x={540} y={400} enter="drop" sfx="shutter" z={2} move={{ at: t.first, x: 190, y: 300, scale: 0.6, rot: -4 }}>
        <Card src="img/xyj_tang_seng.jpg" w={330} caption="唐僧" />
      </Appear>
      <Appear from={t.monkey} to={t.notso + 0.35} x={210} y={450} rot={-7} enter="left" sfx="whoosh" exitTo={{ x: -300, y: 300, rot: -40 }}>
        <Card src="img/xyj_sun_wukong.jpg" w={280} caption="这有个猴" />
      </Appear>
      <Appear from={t.pig} to={t.notso + 0.35} x={870} y={450} rot={7} enter="right" sfx="whoosh" exitTo={{ x: 1380, y: 300, rot: 40 }}>
        <Card src="img/zhu.jpg" w={280} caption="这有个猪" />
      </Appear>
      <Appear from={t.notso} to={t.first} x={540} y={680} enter="fade" float={false}><Stamp text="不是这么着" at={t.notso} size={60} /></Appear>
      <Sfx at={t.notso} name="stamp" />
      <Road from={t.first} to={t.group} />
      {[["img/xyj_sun_wukong.jpg", 430, 0], ["img/zhu.jpg", 640, 0.22], ["img/xyj_sha_seng.jpg", 850, 0.44]].map(([src, x, d]) => (
        <Appear key={src as string} from={t.road + (d as number)} to={t.group} x={x as number} y={280} rot={((x as number) % 3) - 1} enter="pop" sfx="pop">
          <Card src={src as string} w={150} />
        </Appear>
      ))}

      <Appear from={t.market} to={t.want + 0.6} x={540} y={300} rot={-2} enter="up" sfx="shutter"><People n={5} at={t.market} /></Appear>

      <Appear from={t.core} to={t.loyal} x={540} y={320} rot={2} enter="up" sfx="shutter"><Coins at={t.res + 0.3} /></Appear>

      <Appear from={t.west} to={t.giveup} x={220} y={380} rot={-4} enter="left" sfx="whoosh" z={3}><Card src="img/xyj_tang_seng.jpg" w={250} caption="西天取经" /></Appear>
      <Fan at={t.hundred} to={t.giveup} />
      <Appear from={t.ladies} to={t.giveup} x={690} y={400} rot={3} enter="right" sfx="shutter" z={2}><Card src="img/ladies.jpg" w={560} caption="女儿国的公主" /></Appear>
      <Hundred at={t.hundred} to={t.giveup} />
      <Sfx at={t.hundred} name="cash" />

      <Appear from={t.nomanage} to={C1_DUR} x={540} y={330} enter="fade" float={false}><People n={6} at={t.nomanage} size={100} leaveAt={t.letgo} /></Appear>

      {overlayOnly ? null : <Subtitles subs={C1_SUBS} />}
      {overlayOnly ? null : <Title l1="创业是事找人" l2="不是人找事" en="mission" />}
    </AbsoluteFill>
  );
};
