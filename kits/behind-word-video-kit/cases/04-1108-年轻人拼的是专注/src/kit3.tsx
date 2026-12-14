import React from "react";
import { Easing, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { F, FPS } from "./kit";

/* 1108 长切片 c2–c6 共用母题（黑白灰；黄色只给序号） */
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const SH = "0 4px 14px rgba(0,0,0,0.75)";
const useS = () => useCurrentFrame() / FPS;

/* 分数条：groups=[[名字, [[标签, 分值0–30, 出现秒]...]]]，每组一列竖条，顶上写分数 */
export const ScoreBars: React.FC<{ groups: [string, [string, number, number][]][]; h?: number }> = ({ groups, h = 400 }) => {
  const s = useS();
  return (
    <div style={{ display: "flex", gap: 90, alignItems: "flex-end" }}>
      {groups.map(([name, bars]) => (
        <div key={name} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 14 }}>
          <div style={{ display: "flex", gap: 22, alignItems: "flex-end", height: h }}>
            {bars.map(([lab, v, at], i) => {
              const p = interpolate(s, [at, at + 0.7], [0, v], { ...clamp, easing: Easing.out(Easing.cubic) });
              const on = s >= at;
              return (
                <div key={i} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 8, opacity: on ? 1 : 0 }}>
                  <div style={{ fontFamily: F.key, fontSize: 68, color: "#fff", textShadow: SH }}>{Math.round(p)}</div>
                  <div style={{ width: 110, height: Math.max(8, (p / 30) * (h - 170)), background: v >= 30 ? "#fff" : "rgba(255,255,255,0.55)", boxShadow: "0 6px 16px rgba(0,0,0,0.5)" }} />
                  <div style={{ fontFamily: F.key, fontSize: 46, color: "#d8d8dc", textShadow: SH }}>{lab}</div>
                </div>
              );
            })}
          </div>
          <div style={{ fontFamily: F.key, fontSize: 80, color: "#fff", textShadow: SH }}>{name}</div>
        </div>
      ))}
    </div>
  );
};

/* 卡住的进度条：到 stickAt 前涨到 v，然后原地抖（半死不活）；label 在上面 */
export const StuckBar: React.FC<{ at: number; v: number; label?: string; w?: number }> = ({ at, v, label, w = 820 }) => {
  const f = useCurrentFrame();
  const s = f / FPS;
  const p = interpolate(s, [at, at + 1.2], [0, v], { ...clamp, easing: Easing.out(Easing.cubic) });
  const jitter = s > at + 1.2 ? Math.sin(f * 0.9) * 0.008 : 0;
  return (
    <div style={{ width: w }}>
      {label ? <div style={{ fontFamily: F.key, fontSize: 56, color: "#fff", textShadow: SH, marginBottom: 14, textAlign: "center" }}>{label}</div> : null}
      <div style={{ height: 54, border: "4px solid #fff", padding: 6, boxShadow: "0 8px 20px rgba(0,0,0,0.55)" }}>
        <div style={{ width: `${(p + jitter) * 100}%`, height: "100%", background: "#fff" }} />
      </div>
    </div>
  );
};

/* 行业周期曲线：一条起伏的线画出来，小点（人）跟着起伏走 */
export const CycleLine: React.FC<{ at: number; dur?: number; w?: number; h?: number; label?: string }> = ({ at, dur = 3, w = 960, h = 340, label }) => {
  const s = useS();
  const pts = Array.from({ length: 121 }, (_, i) => {
    const x = (i / 120) * w;
    const y = h / 2 - Math.sin((i / 120) * Math.PI * 3.2) * h * 0.36 + (i / 120) * 20;
    return [x, y] as [number, number];
  });
  const p = interpolate(s, [at, at + dur], [0, 1], clamp);
  const k = Math.min(120, Math.floor(p * 120));
  const d = pts.slice(0, k + 1).map((q, i) => `${i ? "L" : "M"}${q[0].toFixed(1)},${q[1].toFixed(1)}`).join(" ");
  const [dx, dy] = pts[k];
  return (
    <svg width={w + 40} height={h + 60} style={{ overflow: "visible", filter: "drop-shadow(0 4px 8px rgba(0,0,0,0.7))" }}>
      <line x1={0} y1={h / 2 + 10} x2={w} y2={h / 2 + 10} stroke="rgba(255,255,255,0.25)" strokeWidth={3} strokeDasharray="10 12" />
      <path d={d} stroke="#fff" strokeWidth={14} fill="none" strokeLinecap="round" />
      <circle cx={dx} cy={dy - 40} r={24} fill="#fff" />
      <rect x={dx - 18} y={dy - 16} width={36} height={44} rx={12} fill="#fff" />
      {label ? <text x={w} y={h + 50} textAnchor="end" fontFamily={F.key} fontSize={58} fill="#ddd">{label}</text> : null}
    </svg>
  );
};

/* 两条岔路：从左边一点分出上下两条，label=[文字, 出现秒]，hi=哪条最后加粗（0 上 1 下），dimAt 另一条变灰 */
export const Fork2: React.FC<{ from: number; labels: [string, number][]; hi?: number; hiAt?: number; w?: number }> = ({ from, labels, hi, hiAt, w = 860 }) => {
  const s = useS();
  const ys = [70, 330];
  const x0 = 60, y0 = 200, x1 = w - 330;
  return (
    <svg width={w} height={420} style={{ overflow: "visible", filter: "drop-shadow(0 4px 8px rgba(0,0,0,0.7))" }}>
      {labels.map(([t, at], i) => {
        const p = interpolate(s, [at, at + 0.7], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
        const dim = hiAt !== undefined && s > hiAt && i !== hi;
        const bold = hiAt !== undefined && s > hiAt && i === hi;
        const y1 = ys[i];
        const path = `M ${x0} ${y0} C ${x0 + 220} ${y0}, ${x1 - 220} ${y1}, ${x1} ${y1}`;
        return (
          <g key={i} opacity={s < from ? 0 : 1}>
            <path d={path} stroke={dim ? "rgba(255,255,255,0.25)" : "#fff"} strokeWidth={bold ? 20 : 10} fill="none" pathLength={1} style={{ strokeDasharray: 1, strokeDashoffset: 1 - p }} />
            <text x={x1 + 24} y={y1 + 18} fontFamily={F.key} fontSize={86} fill={dim ? "rgba(255,255,255,0.35)" : "#fff"} opacity={p}>{t}</text>
          </g>
        );
      })}
      <circle cx={x0} cy={y0} r={22} fill="#fff" opacity={s < from ? 0 : 1} />
    </svg>
  );
};

/* 一张票（生成的空白票 + 代码叠字）：main 主字，sub 小字 */
export const Ticket: React.FC<{ main: string; sub?: string; w?: number }> = ({ main, sub, w = 920 }) => {
  const h = w * (393 / 900);
  return (
    <div style={{ position: "relative", width: w, height: h, filter: "drop-shadow(0 16px 26px rgba(0,0,0,0.6))" }}>
      <Img src={staticFile("img/g_ticket.png")} style={{ width: w, height: h, display: "block" }} />
      <div style={{ position: "absolute", left: w * 0.06, top: 0, width: w * 0.68, height: h, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 6 }}>
        {sub ? <div style={{ fontFamily: F.key, fontSize: w * 0.05, color: "#555", letterSpacing: 6 }}>{sub}</div> : null}
        <div style={{ fontFamily: F.key, fontSize: w * 0.11, color: "#141414", letterSpacing: 4 }}>{main}</div>
      </div>
    </div>
  );
};

/* 终端：lines=[秒, 文字]，到点一行行打出来 */
export const Terminal: React.FC<{ lines: [number, string][]; w?: number; title?: string }> = ({ lines, w = 960, title = "train.py" }) => {
  const s = useS();
  return (
    <div style={{ width: w, background: "rgba(16,16,18,0.94)", border: "3px solid #3a3a40", boxShadow: "0 18px 40px rgba(0,0,0,0.6)", fontFamily: "Menlo, monospace" }}>
      <div style={{ height: 42, borderBottom: "2px solid #333", display: "flex", alignItems: "center", gap: 10, padding: "0 16px" }}>
        {[0, 1, 2].map((i) => <div key={i} style={{ width: 14, height: 14, borderRadius: 7, background: "#666" }} />)}
        <div style={{ color: "#aaa", fontSize: 30, marginLeft: 14 }}>{title}</div>
      </div>
      <div style={{ padding: "16px 22px", minHeight: 200 }}>
        {lines.map(([at, t], i) => {
          if (s < at) return null;
          const n = Math.floor(interpolate(s, [at, at + 0.5], [0, t.length], clamp));
          return <div key={i} style={{ color: "#E8E8EC", fontSize: 42, lineHeight: 1.45, whiteSpace: "pre" }}>{t.slice(0, n)}</div>;
        })}
      </div>
    </div>
  );
};

/* 两周打卡：14 格，从 at 起逐格打勾（每格 step 秒） */
export const TwoWeeks: React.FC<{ at: number; step?: number }> = ({ at, step = 0.18 }) => {
  const s = useS();
  return (
    <div style={{ display: "grid", gridTemplateColumns: "repeat(7, 124px)", gap: 12, padding: 18, background: "#F4F2EC", boxShadow: "0 18px 40px rgba(0,0,0,0.55)" }}>
      {Array.from({ length: 14 }, (_, i) => {
        const k = interpolate(s, [at + i * step, at + i * step + 0.15], [0, 1], clamp);
        return (
          <div key={i} style={{ height: 112, border: "3px solid #222", position: "relative", display: "flex", alignItems: "flex-start", justifyContent: "flex-start", padding: 6, fontFamily: F.key, fontSize: 28, color: "#555" }}>
            {i + 1}
            <div style={{ position: "absolute", left: 0, right: 0, top: 10, bottom: 0, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: F.key, fontSize: 80, color: "#141414", opacity: k, transform: `scale(${0.6 + 0.4 * k})` }}>✓</div>
          </div>
        );
      })}
    </div>
  );
};

/* 设定卡：用生成的牌面，横排小标题 + 主字 */
export const SetCard: React.FC<{ title: string; main: string; w?: number }> = ({ title, main, w = 380 }) => {
  const h = w * (700 / 479);
  return (
    <div style={{ position: "relative", width: w, height: h, filter: "drop-shadow(0 14px 22px rgba(0,0,0,0.6))" }}>
      <Img src={staticFile("img/card_face.png")} style={{ width: w, height: h, display: "block" }} />
      <div style={{ position: "absolute", inset: 0, display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 16 }}>
        <div style={{ fontFamily: F.key, fontSize: w * 0.12, color: "#666" }}>{title}</div>
        <div style={{ fontFamily: F.key, fontSize: w * 0.2, color: "#141414", writingMode: "vertical-rl", letterSpacing: 4 }}>{main}</div>
      </div>
    </div>
  );
};
