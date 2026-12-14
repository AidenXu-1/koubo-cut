import React from "react";
import { interpolate, spring, useCurrentFrame, Easing } from "remotion";
import { F, FPS, Person, Sfx, bez } from "./kit";

/* 第二批组件（切2/3/5/6/7/8/9）。统一：黑白、黄色只给序号、不用划线；否定 = 褪色 / 掉落 / 印章。 */

const clamp = { extrapolateLeft: "clamp" as const, extrapolateRight: "clamp" as const };
const SH = "0 2px 14px rgba(0,0,0,0.9), 0 0 3px rgba(0,0,0,0.5)";

/* 聊天气泡：right=自己（白底黑字），left=对方/AI（深灰底白字） */
export const Bubble: React.FC<{ text: string; side?: "left" | "right"; size?: number }> = ({ text, side = "right", size = 46 }) => (
  <div style={{
    maxWidth: 820, padding: `${size * 0.42}px ${size * 0.7}px`, borderRadius: size * 0.7, fontFamily: F.sans, fontWeight: 600, fontSize: size, lineHeight: 1.35,
    background: side === "right" ? "rgba(250,250,250,0.97)" : "rgba(46,46,52,0.94)", color: side === "right" ? "#141414" : "#fff",
    whiteSpace: "nowrap", boxShadow: "0 12px 30px rgba(0,0,0,0.45)", borderBottomRightRadius: side === "right" ? 8 : undefined, borderBottomLeftRadius: side === "left" ? 8 : undefined,
  }}>{text}</div>
);

/* AI 在「输入中」的三个点，一直跳 */
export const Typing: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <div style={{ display: "flex", gap: 14, padding: "26px 34px", borderRadius: 40, borderBottomLeftRadius: 8, background: "rgba(46,46,52,0.94)", boxShadow: "0 12px 30px rgba(0,0,0,0.45)" }}>
      {[0, 1, 2].map((i) => (
        <div key={i} style={{ width: 22, height: 22, borderRadius: 11, background: "#ddd", transform: `translateY(${Math.sin((f - i * 5) / 4) * 6}px)`, opacity: 0.5 + 0.5 * Math.sin((f - i * 5) / 4) ** 2 }} />
      ))}
    </div>
  );
};

/* 输入框：words=[[秒, 文字]]，到点把框里的字换成新的，带打字效果和闪烁光标 */
export const InputBox: React.FC<{ words: [number, string][]; prefix?: string; placeholder?: string; w?: number }> = ({ words, prefix = "", placeholder = "", w = 900 }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const cur = [...words].reverse().find(([a]) => t >= a);
  let shown = "";
  if (cur) {
    const n = Math.floor(interpolate(t, [cur[0], cur[0] + 0.3], [0, cur[1].length], clamp));
    shown = prefix + cur[1].slice(0, n);
  }
  return (
    <div style={{ width: w, display: "flex", alignItems: "center", padding: "30px 36px", borderRadius: 40, background: "rgba(36,36,42,0.94)", border: "2px solid rgba(255,255,255,0.25)", boxShadow: "0 14px 34px rgba(0,0,0,0.5)" }}>
      {words.map(([a]) => <Sfx key={a} at={a} name="click" />)}
      <div style={{ flex: 1, fontFamily: F.sans, fontWeight: 600, fontSize: 48, color: shown ? "#fff" : "#8a8a92", whiteSpace: "nowrap" }}>
        {shown || placeholder}
        <span style={{ display: "inline-block", width: 5, height: 52, marginLeft: 6, verticalAlign: "middle", background: "#fff", opacity: Math.floor(f / 15) % 2 ? 1 : 0 }} />
      </div>
      <div style={{ width: 76, height: 76, borderRadius: 38, background: "#fff", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div style={{ width: 0, height: 0, borderLeft: "24px solid #111", borderTop: "15px solid transparent", borderBottom: "15px solid transparent", marginLeft: 6 }} />
      </div>
    </div>
  );
};

/* 逐词卡：同一时间只显示一个词，到点上一个往上退、下一个从下面进 */
export const Ticker: React.FC<{ words: [number, string][]; size?: number; title?: string }> = ({ words, size = 130, title }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  return (
    <div style={{ position: "relative", width: 900, height: size * 1.6 + (title ? 86 : 0), textAlign: "center" }}>
      {title ? <div style={{ fontFamily: F.key, fontSize: 60, color: "#C8C8CE", letterSpacing: "0.2em", paddingLeft: "0.2em", textShadow: SH }}>{title}</div> : null}
      {words.map(([a, w], i) => {
        const b = i + 1 < words.length ? words[i + 1][0] : 1e9;
        if (t < a - 0.05 || t > b + 0.3) return null;
        const kin = spring({ frame: f - a * FPS, fps: FPS, config: { damping: 16, stiffness: 180 } });
        const kout = interpolate(t, [b, b + 0.25], [0, 1], clamp);
        return (
          <div key={a} style={{ position: "absolute", left: 0, right: 0, top: (title ? 86 : 0) + size * 0.2, fontFamily: F.key, fontSize: size, color: "#fff", textShadow: SH,
            transform: `translateY(${(1 - kin) * 60 - kout * 60}px)`, opacity: Math.min(1, kin * 2) * (1 - kout), filter: `blur(${(1 - Math.min(1, kin * 1.4)) * 10 + kout * 8}px)` }}>
            <Sfx at={a} name="pop" />{w}
          </div>
        );
      })}
    </div>
  );
};

/* 月历：一天天点过去，只有最后那天亮（「一个月才能更一条」） */
export const Calendar: React.FC<{ at: number; mark?: number }> = ({ at, mark = 30 }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const run = interpolate(t, [at + 0.3, at + 2.3], [0, 31], clamp);
  const cell = 112, gap = 14;
  return (
    <div style={{ padding: 36, borderRadius: 30, background: "rgba(16,16,20,0.86)", border: "2px solid rgba(255,255,255,0.18)", boxShadow: "0 18px 40px rgba(0,0,0,0.5)" }}>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(7, ${cell}px)`, gap }}>
        {Array.from({ length: 31 }).map((_, i) => {
          const day = i + 1;
          const lit = day === mark && run >= mark;
          const passed = run >= day;
          return (
            <div key={i} style={{ height: cell, borderRadius: 14, background: lit ? "#fff" : passed ? "rgba(255,255,255,0.14)" : "rgba(255,255,255,0.06)",
              color: lit ? "#111" : "#8a8a92", fontFamily: F.sans, fontWeight: 700, fontSize: 34, padding: "8px 12px", boxShadow: lit ? "0 0 30px rgba(255,255,255,0.6)" : undefined,
              transform: lit ? `scale(${1 + 0.15 * Math.max(0, 1 - (t - (at + 2.2)) * 3)})` : undefined }}>
              {day}
              {lit ? <div style={{ fontSize: 26, marginTop: 6 }}>更新</div> : null}
            </div>
          );
        })}
      </div>
      <Sfx at={at + 2.2} name="pos3" />
    </div>
  );
};

/* 一群小人：n 个别人 + 黄色以外的白色「你」。fadeAt=[秒,...] 每个别人到点变暗（被淘汰/被超过） */
export const Crowd: React.FC<{ n: number; at: number; you?: boolean; perRow?: number; size?: number; fadeFrom?: number; fadeDur?: number; allBright?: boolean }> = ({
  n, at, you = true, perRow = 11, size = 72, fadeFrom, fadeDur = 2.5, allBright,
}) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const order = Array.from({ length: n }, (_, i) => (i * 7) % n);  // 打乱一下变暗的顺序
  const items = Array.from({ length: n + (you ? 1 : 0) });
  return (
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${perRow}, ${size * 0.9}px)`, gap: 12, justifyContent: "center" }}>
      {items.map((_, i) => {
        const me = you && i === n;
        const k = spring({ frame: f - (at + i * 0.03) * FPS, fps: FPS, config: { damping: 12, stiffness: 200 } });
        const fd = fadeFrom !== undefined && !me ? interpolate(t, [fadeFrom + (order[i] / n) * fadeDur, fadeFrom + (order[i] / n) * fadeDur + 0.3], [0, 1], clamp) : 0;
        const col = me ? "#FFFFFF" : allBright ? "#ECECF0" : "#9C9CA4";
        return (
          <div key={i} style={{ position: "relative", transform: `translateY(${(1 - k) * 40}px) scale(${0.6 + 0.4 * k})`, opacity: Math.min(1, k * 2) * (1 - fd * 0.8) }}>
            <Person size={size} color={col} />
            {me ? <div style={{ position: "absolute", left: "50%", top: size + 4, transform: "translateX(-50%)", fontFamily: F.key, fontSize: 36, color: "#fff", textShadow: SH }}>你</div> : null}
          </div>
        );
      })}
    </div>
  );
};

/* 进度条对比：rows=[名字, 目标值0–1, 高亮] 从 at 起长出来 */
export const Bars: React.FC<{ rows: [string, number, boolean][]; at: number; w?: number }> = ({ rows, at, w = 820 }) => {
  const f = useCurrentFrame();
  return (
    <div style={{ width: w, display: "flex", flexDirection: "column", gap: 26 }}>
      {rows.map(([name, v, hi], i) => {
        const p = interpolate(f, [(at + i * 0.25) * FPS, (at + i * 0.25 + 0.8) * FPS], [0, v], { ...clamp, easing: Easing.out(Easing.cubic) });
        return (
          <div key={name} style={{ display: "flex", alignItems: "center", gap: 24 }}>
            <div style={{ width: 90, fontFamily: F.key, fontSize: 56, color: hi ? "#fff" : "#A6A6AE", textShadow: SH, textAlign: "right" }}>{name}</div>
            <div style={{ flex: 1, height: 40, borderRadius: 20, background: "rgba(255,255,255,0.12)" }}>
              <div style={{ width: `${p * 100}%`, height: "100%", borderRadius: 20, background: hi ? "#fff" : "rgba(255,255,255,0.45)", boxShadow: "0 4px 14px rgba(0,0,0,0.5)" }} />
            </div>
          </div>
        );
      })}
    </div>
  );
};

/* 人生曲线：points=[标签, 高度0–1, 顺不顺, 出现秒]，线段到点画出来 */
export const LifeLine: React.FC<{ points: [string, number, boolean, number][]; w?: number; h?: number }> = ({ points, w = 1000, h = 520 }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const n = points.length;
  const xs = points.map((_, i) => 70 + (i * (w - 140)) / (n - 1));
  const ys = points.map(([, v]) => h - 90 - v * (h - 200));
  return (
    <svg width={w} height={h} style={{ overflow: "visible", filter: "drop-shadow(0 4px 10px rgba(0,0,0,0.75))" }}>
      {points.map(([lab, , good, at], i) => {
        const p = interpolate(t, [at, at + 0.5], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
        if (p <= 0) return null;
        const col = good ? "#fff" : "#FF6A6A";
        return (
          <g key={i}>
            {i > 0 ? <line x1={xs[i - 1]} y1={ys[i - 1]} x2={xs[i - 1] + (xs[i] - xs[i - 1]) * p} y2={ys[i - 1] + (ys[i] - ys[i - 1]) * p} stroke={col} strokeWidth={11} strokeLinecap="round" /> : null}
            <circle cx={xs[i]} cy={ys[i]} r={22 * p} fill={col} />
            <text x={xs[i]} y={good ? ys[i] - 44 : ys[i] + 84} textAnchor="middle" fontFamily={F.key} fontSize={60} fill={col} opacity={p}>{lab}</text>
          </g>
        );
      })}
      {points.map(([, , good, at], i) => <Sfx key={"s" + i} at={at} name={good ? "pos1" : "slide"} />)}
    </svg>
  );
};

/* 三岔路：labels=[文字, 出现秒, 颜色]，从左边一个点分出去 */
export const Fork3: React.FC<{ from: number; labels: [string, number, string][]; stem?: string }> = ({ from, labels, stem }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const x0 = 170, y0 = 300, x1 = 600;
  const ends = labels.length === 2 ? [150, 450] : [110, 300, 490];
  return (
    <svg width={1080} height={620} style={{ overflow: "visible", filter: "drop-shadow(0 4px 10px rgba(0,0,0,0.75))" }}>
      {labels.map(([lab, at, col], i) => {
        const pl = interpolate(t, [from + i * 0.15, from + 0.6 + i * 0.15], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
        const on = interpolate(t, [at, at + 0.4], [0, 1], clamp);
        const stroke = on > 0 ? col : "rgba(255,255,255,0.55)";
        return (
          <g key={i}>
            <path d={bez(x0, y0, x1, ends[i])} stroke={stroke} strokeWidth={on > 0 ? 12 : 7} fill="none" pathLength={1} style={{ strokeDasharray: 1, strokeDashoffset: 1 - pl }} />
            <circle cx={x1} cy={ends[i]} r={14 * pl} fill={stroke} />
            <text x={x1 + 40} y={ends[i] + 26} fontFamily={F.key} fontSize={78} fill={col} opacity={on}>{lab}</text>
            <Sfx at={at} name="pos2" />
          </g>
        );
      })}
      <circle cx={x0} cy={y0} r={24} fill="#fff" />
      {stem ? <text x={x0} y={y0 + 84} textAnchor="middle" fontFamily={F.key} fontSize={52} fill="#ddd">{stem}</text> : null}
    </svg>
  );
};

/* 内耗：两段箭头一直转 */
export const Loop: React.FC<{ size?: number }> = ({ size = 360 }) => {
  const f = useCurrentFrame();
  const r = size / 2 - 30;
  const arc = (a0: number) => {
    const a1 = a0 + 140;
    const p = (a: number) => [size / 2 + r * Math.cos((a * Math.PI) / 180), size / 2 + r * Math.sin((a * Math.PI) / 180)];
    const [sx, sy] = p(a0), [ex, ey] = p(a1);
    const tang = ((a1 + 90) * Math.PI) / 180;
    const hx = ex + Math.cos(tang) * 34, hy = ey + Math.sin(tang) * 34;
    const nx = Math.cos((a1 * Math.PI) / 180) * 22, ny = Math.sin((a1 * Math.PI) / 180) * 22;
    return (
      <g key={a0}>
        <path d={`M ${sx} ${sy} A ${r} ${r} 0 0 1 ${ex} ${ey}`} stroke="#fff" strokeWidth={14} fill="none" strokeLinecap="round" />
        <polygon points={`${hx},${hy} ${ex + nx},${ey + ny} ${ex - nx},${ey - ny}`} fill="#fff" />
      </g>
    );
  };
  return (
    <svg width={size} height={size} style={{ transform: `rotate(${f * 4}deg)`, filter: "drop-shadow(0 4px 10px rgba(0,0,0,0.75))" }}>
      {arc(20)}{arc(200)}
    </svg>
  );
};

/* 敲门：到点整张卡震一下 */
export const Knock: React.FC<{ at: number[]; children: React.ReactNode }> = ({ at, children }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const sh = at.reduce((m, a) => (t >= a && t < a + 0.18 ? Math.sin((t - a) * 90) * 10 * (1 - (t - a) / 0.18) : m), 0);
  return <div style={{ transform: `translateX(${sh}px) rotate(${sh * 0.2}deg)` }}>{at.map((a) => <Sfx key={a} at={a} name="click" />)}{children}</div>;
};

/* 褪色 + 掉出画面（代替划线表示「不对 / 不用」） */
export const FallAway: React.FC<{ at: number; delay?: number; children: React.ReactNode; dir?: number }> = ({ at, delay = 0.5, children, dir = 1 }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const g = interpolate(t, [at, at + 0.35], [0, 1], clamp);
  const fall = interpolate(t, [at + delay, at + delay + 0.6], [0, 1], { ...clamp, easing: Easing.in(Easing.quad) });
  return (
    <div style={{ transform: `translateY(${fall * 460}px) rotate(${fall * 16 * dir}deg)`, opacity: 1 - fall, filter: g ? `grayscale(${g}) brightness(${1 - g * 0.35})` : undefined }}>
      {children}
    </div>
  );
};

/* 数字从 a 滚到 b */
export const Count: React.FC<{ at: number; from: number; to: number; prefix?: string; suffix?: string; size?: number; color?: string }> = ({ at, from, to, prefix = "", suffix = "", size = 150, color = "#fff" }) => {
  const f = useCurrentFrame();
  const v = Math.round(interpolate(f, [at * FPS, (at + 1.0) * FPS], [from, to], { ...clamp, easing: Easing.out(Easing.cubic) }));
  return <div style={{ fontFamily: F.key, fontSize: size, color, textShadow: SH, whiteSpace: "nowrap" }}>{prefix}{v}{suffix}</div>;
};

/* 小标签（少量用）：猴尊宋体白字 */
export const Tag: React.FC<{ text: string; size?: number; color?: string }> = ({ text, size = 56, color = "#fff" }) => (
  <div style={{ fontFamily: F.key, fontSize: size, color, textShadow: SH, whiteSpace: "nowrap", letterSpacing: "0.04em" }}>{text}</div>
);


/* 每条切片的外壳：A-roll → 黑透 → 顶部压暗 → 关键词 → 抠像人物（只在大字段）→ 前景 → 预览字幕/标题 */
import { AbsoluteFill } from "remotion";
import { ARoll, Behind, PersonFront, Scrim, Shade, Subtitles, Title, Subs } from "./kit";
import type { BehindSpec } from "./behind";
export const Clip: React.FC<{ n: string; subs: Subs; behind: BehindSpec[]; title: [string, string, string]; wins: [number, number][]; overlayOnly?: boolean; titleTop?: number; titleEnd?: number; matte?: "full" | "windows"; children: React.ReactNode }> = ({
  n, subs, behind, title, wins, overlayOnly, titleTop, titleEnd, matte, children,
}) => (
  <AbsoluteFill style={{ background: overlayOnly ? "transparent" : "#000" }}>
    {overlayOnly ? null : <ARoll src={`aroll_${n}.mp4`} />}
    {overlayOnly ? null : <Scrim part="top" />}
    <Shade wins={[...wins, ...behind.map((b) => [b.from_, b.to] as [number, number])]} />
    {behind.map((b) => <Behind key={b.id} from={b.from_} to={b.to} zh={b.zh} en={b.en} size={b.size} y={b.y} dimAt={b.dimAt} />)}
    {overlayOnly ? null : <PersonFront src={`person_${n}.webm`} perWin={matte === "windows"} wins={behind.map((b) => [b.from_, b.to] as [number, number])} />}
    {overlayOnly ? null : <Scrim part="bottom" />}
    {children}
    {overlayOnly ? null : <Subtitles subs={subs} />}
    {overlayOnly ? null : <Title l1={title[0]} l2={title[1]} en={title[2]} top={titleTop} end={titleEnd} />}
  </AbsoluteFill>
);

/* 一小撮人（组织结构）：竖着两排的小人 */
export const People2: React.FC<{ n: number; at: number; size?: number }> = ({ n, at, size = 64 }) => {
  const f = useCurrentFrame();
  return (
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.ceil(n / 2)}, ${size * 0.9}px)`, gap: 10, padding: 22, borderRadius: 24, background: "rgba(16,16,20,0.75)" }}>
      {Array.from({ length: n }).map((_, i) => {
        const k = spring({ frame: f - (at + i * 0.08) * FPS, fps: FPS, config: { damping: 12, stiffness: 200 } });
        return <div key={i} style={{ transform: `scale(${0.5 + 0.5 * k})`, opacity: Math.min(1, k * 2) }}><Person size={size} color={i === 0 ? "#fff" : "#A6A6AE"} /></div>;
      })}
    </div>
  );
};
