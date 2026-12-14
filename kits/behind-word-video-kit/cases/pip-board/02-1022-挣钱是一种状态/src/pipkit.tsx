import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { Chip, Key, Pop, useT } from "./kit";
import { E, lerp, ramp } from "./lib/anim";
import { C, F } from "./lib/theme";

/**
 * 圆窗风(circle-pip-viz)的通用件:关系图节点 / 连线 / 对焦表 / 摄像机落点 / 全屏重点字行。
 * 坐标都是「世界坐标」(1080×1920 画布,未经摄像机变换),摄像机用 kit 的 <Cam keys={…}>。
 */

/** 摄像机看向世界点 (qx,qy),缩放 s,让它落在画面 (fx,fy)。默认画面正中 —— 图要居中,圆窗压到一点没关系。 */
export const look = (qx: number, qy: number, s: number, fx = 540, fy = 960): number[] => [540 + s * (qx - 540) - fx, 960 + s * (qy - 960) - fy, s, 0];

export type NodeDef = {
  x: number; // 节点中心(世界坐标)
  y: number;
  img: string; // public/ 下的路径
  kind: "photo" | "icon";
  w: number; // 照片宽 / 图标边长
  ratio?: number; // 照片高宽比
  name?: string;
  role?: string; // 英文装饰(Cherolina),一律小写
  at: number; // 第一次出现(说到它)
};

/** 对焦表 [秒, 清楚的节点 id 列表 | "all"] → focusOf(T, id) 0..1。讲到谁谁清楚,其余虚化压暗。 */
export const makeFocus = (table: [number, string[] | "all"][]) => {
  const inSet = (s: string[] | "all", id: string) => (s === "all" || s.includes(id) ? 1 : 0);
  return (T: number, id: string) => {
    let k = 0;
    while (k + 1 < table.length && T >= table[k + 1][0]) k++;
    const prev = inSet(table[Math.max(0, k - 1)][1], id);
    return lerp(k ? prev : inSet(table[0][1], id), inSet(table[k][1], id), ramp(T, table[k][0], table[k][0] + 0.45, E.inOut));
  };
};

/**
 * 节点:照片 = 9px 直角白边 + 投影;图标 = App 圆角 + 投影。下面是名字(PingFang)+ 英文职位(Cherolina 黄)。
 * 名字和英文的总高约 100px(世界坐标),连线要从这块下面开始画,别压字。
 */
export const Node: React.FC<{ n: NodeDef; focus: number; out?: number }> = ({ n, focus, out }) => {
  const h = n.kind === "photo" ? n.w * (n.ratio ?? 1) : n.w;
  const blur = (1 - focus) * 9;
  return (
    <div
      style={{
        position: "absolute",
        left: n.x - n.w / 2,
        top: n.y - h / 2,
        width: n.w,
        filter: blur > 0.05 ? `blur(${blur.toFixed(2)}px) brightness(${(1 - (1 - focus) * 0.5).toFixed(3)})` : undefined,
      }}
    >
      <Pop at={n.at} out={out} rise={30} scaleFrom={0.9} dur={0.75}>
        {n.kind === "photo" ? (
          <div style={{ background: "#fff", padding: 9, boxShadow: "0 22px 50px rgba(0,0,0,0.6)" }}>
            <Img src={staticFile(n.img)} style={{ display: "block", width: "100%", height: h - 18, objectFit: "cover", filter: "saturate(0.85) contrast(1.05)" }} />
          </div>
        ) : (
          <Img src={staticFile(n.img)} style={{ display: "block", width: n.w, height: n.w, borderRadius: n.w * 0.225, boxShadow: "0 22px 50px rgba(0,0,0,0.6), 0 0 0 1.5px rgba(255,255,255,0.12)" }} />
        )}
        {(n.name || n.role) && (
          <div style={{ textAlign: "center", marginTop: 16, lineHeight: 1.1 }}>
            {n.name && <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: 34, color: C.text, letterSpacing: "0.02em" }}>{n.name}</div>}
            {n.role && <div style={{ fontFamily: F.en, fontSize: 46, color: C.accent }}>{n.role.toLowerCase()}</div>}
          </div>
        )}
      </Pop>
    </div>
  );
};

/**
 * 连线:按进度画出,带箭头;label 是线中间的小胶囊。accent = 黄色发光线(无箭头)。
 * 颜色必须实色:半透明的线和箭头三角叠在一起,重叠处会变亮穿帮。箭头按像素定大小,不跟线宽放大。
 */
/** 灰 → 点缀色的插值(lit 点亮用) */
const mixHex = (a: string, b: string, t: number) => {
  const h = (s: string, i: number) => parseInt(s.slice(1 + i * 2, 3 + i * 2), 16);
  return "#" + [0, 1, 2].map((i) => Math.round(h(a, i) + (h(b, i) - h(a, i)) * t).toString(16).padStart(2, "0")).join("");
};

/** lit = 这一秒起整条线变成点缀色并发光(「都连在一起」时把已有关系线逐条点亮)。 */
export const Edge: React.FC<{ d: string; at: number; label?: string; lx?: number; ly?: number; accent?: boolean; color?: string; lit?: number }> = ({ d, at, label, lx = 0, ly = 0, accent, color, lit }) => {
  const T = useT();
  const p = ramp(T, at, at + 0.7, E.inOut);
  const len = 1200;
  const L = lit === undefined ? 0 : ramp(T, lit, lit + 0.35, E.inOut);
  const col = color ?? (accent ? C.accent : L > 0 ? mixHex("#8E8E8E", C.accent, L) : "#8E8E8E");
  const id = `ah${Math.round(at * 100)}`;
  return (
    <>
      <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }}>
        <defs>
          <marker id={id} markerUnits="userSpaceOnUse" markerWidth="18" markerHeight="18" refX="4" refY="9" orient="auto">
            <path d="M0,2 L14,9 L0,16 z" fill={col} opacity={p > 0.92 ? 1 : 0} />
          </marker>
        </defs>
        <path
          d={d}
          fill="none"
          stroke={col}
          strokeWidth={accent ? 6 : 3.5 + 1.5 * L}
          strokeLinecap="round"
          strokeDasharray={len}
          strokeDashoffset={len * (1 - p)}
          markerEnd={accent ? undefined : `url(#${id})`}
          style={accent ? { filter: "drop-shadow(0 0 10px rgba(255,236,138,0.7))" } : L > 0 ? { filter: `drop-shadow(0 0 ${10 * L}px rgba(255,236,138,${0.7 * L}))` } : undefined}
        />
      </svg>
      {label && (
        <div style={{ position: "absolute", left: lx, top: ly, translate: "-50% -50%" }}>
          <Chip text={label} at={at + 0.35} size={26} />
        </div>
      )}
    </>
  );
};

/**
 * 全屏说话段的重点字:猴尊宋体,放在下巴下方、字幕(y≈1500)上方;en = Cherolina 黄色小写,压在右下。
 * 自带一条局部压暗带托字。children 可替换成自定义内容(划掉、胶囊等)。
 */
export const KeyLine: React.FC<{ text: string; at: number; out: number; en?: string; size?: number; top?: number; children?: React.ReactNode }> = ({ text, at, out, en, size = 170, top = 1150, children }) => {
  const T = useT();
  if (T < at - 0.2 || T > out + 0.6) return null;
  const shade = ramp(T, at - 0.2, at + 0.4) * (1 - ramp(T, out, out + 0.5));
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: `linear-gradient(0deg, rgba(0,0,0,${0.6 * shade}) 0%, rgba(0,0,0,${0.5 * shade}) 24%, rgba(0,0,0,${0.25 * shade}) 40%, transparent 56%)` }} />
      <div style={{ position: "absolute", left: 0, right: 0, top, display: "flex", flexDirection: "column", alignItems: "center" }}>
        <div style={{ position: "relative" }}>
          {children ?? <Key text={text} at={at} size={size} out={out} glow={0.6} />}
          {en && (
            <Pop at={at + 0.3} out={out} rise={14} style={{ position: "absolute", right: -30, bottom: -36 }}>
              <span style={{ fontFamily: F.en, fontSize: 96, color: C.accent }}>{en.toLowerCase()}</span>
            </Pop>
          )}
        </div>
      </div>
    </AbsoluteFill>
  );
};

/* ───────── 第 2–6 章用到的通用件(画面坐标,不走摄像机) ───────── */

/**
 * 居中大图卡:照片(直角 9px 白边)或图标(App 圆角),下面可带名字 + 英文小写。
 * 入场从 1.06 推到 1.0 后停住(图片不蠕动,到点停);focus 0..1 控制失焦。
 */
export const Card: React.FC<{
  img: string; kind: "photo" | "icon"; cx: number; cy: number; w: number; ratio?: number;
  at: number; out?: number; focus?: number; name?: string; role?: string; gray?: boolean; tilt?: number;
}> = ({ img, kind, cx, cy, w, ratio = 1, at, out, focus = 1, name, role, gray, tilt = 0 }) => {
  const T = useT();
  const h = kind === "photo" ? w * ratio : w;
  const settle = lerp(1.06, 1, ramp(T, at, at + 0.9, E.brake));
  const blur = (1 - focus) * 10;
  return (
    <div style={{ position: "absolute", left: cx - w / 2, top: cy - h / 2, width: w, scale: String(settle), rotate: `${tilt}deg`,
      filter: blur > 0.05 ? `blur(${blur.toFixed(2)}px) brightness(${(1 - (1 - focus) * 0.5).toFixed(3)})` : undefined }}>
      <Pop at={at} out={out} rise={36} scaleFrom={0.92} dur={0.75}>
        {kind === "photo" ? (
          <div style={{ background: "#fff", padding: 10, boxShadow: "0 26px 60px rgba(0,0,0,0.6)" }}>
            <Img src={staticFile(img)} style={{ display: "block", width: "100%", height: h - 20, objectFit: "cover", filter: gray ? "grayscale(1) contrast(1.1)" : "saturate(0.88) contrast(1.05)" }} />
          </div>
        ) : (
          <Img src={staticFile(img)} style={{ display: "block", width: w, height: w, borderRadius: w * 0.225, boxShadow: "0 26px 60px rgba(0,0,0,0.6), 0 0 0 1.5px rgba(255,255,255,0.12)" }} />
        )}
        {(name || role) && (
          <div style={{ textAlign: "center", marginTop: 18, lineHeight: 1.1 }}>
            {name && <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: 40, color: C.text }}>{name}</div>}
            {role && <div style={{ fontFamily: F.en, fontSize: 54, color: C.accent }}>{role.toLowerCase()}</div>}
          </div>
        )}
      </Pop>
    </div>
  );
};

/** 画面坐标的居中容器:把内容中心放到 (cx,cy) */
export const At: React.FC<{ cx: number; cy: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ cx, cy, children, style }) => (
  <div style={{ position: "absolute", left: cx, top: cy, translate: "-50% -50%", ...style }}>{children}</div>
);

/** 新闻标题卡(标题墙用):白纸黑字粗宋,从景深里飞到位、带一点倾斜;focus 控制前后景虚实 */
export const Headline: React.FC<{ text: string; sub?: string; at: number; cx: number; cy: number; tilt?: number; focus?: number; out?: number }> = ({ text, sub, at, cx, cy, tilt = 0, focus = 1, out }) => {
  const T = useT();
  const p = ramp(T, at, at + 0.8, E.brake);
  const q = out !== undefined ? ramp(T, out, out + 0.4, E.in) : 0;
  const b = (1 - p) * 20 + (1 - focus) * 8 + q * 10;
  return (
    <div style={{ position: "absolute", left: cx, top: cy, translate: "-50% -50%", rotate: `${tilt}deg`, scale: String(lerp(1.5, 1, p)),
      opacity: Math.min(1, p * 1.4) * (1 - q), filter: b > 0.05 ? `blur(${b.toFixed(2)}px) brightness(${(1 - (1 - focus) * 0.45).toFixed(3)})` : undefined }}>
      <div style={{ background: "#F2EFE8", padding: "26px 40px 22px", boxShadow: "0 26px 60px rgba(0,0,0,0.65)", minWidth: 520 }}>
        <div style={{ fontFamily: F.sans, fontSize: 22, color: "#8A1C1C", fontWeight: 700, letterSpacing: "0.2em", borderBottom: "2px solid #1A1A1A", paddingBottom: 8, marginBottom: 12 }}>BREAKING · AI</div>
        <div style={{ fontFamily: F.key, fontSize: 76, color: "#141414", lineHeight: 1.08 }}>{text}</div>
        {sub && <div style={{ fontFamily: F.sans, fontSize: 24, color: "#555", marginTop: 10 }}>{sub}</div>}
      </div>
    </div>
  );
};

/** 终端 / 编辑器面板:行按 at 逐字打出(type 秒);mode = retro(绿字老终端)/ ide(深色编辑器) */
export const Panel: React.FC<{
  cx: number; cy: number; w: number; h: number; title: string; at: number; out?: number; mode?: "retro" | "ide";
  lines: { text: string; at: number; type?: number; color?: string }[];
}> = ({ cx, cy, w, h, title, at, out, mode = "ide", lines }) => {
  const T = useT();
  const retro = mode === "retro";
  const fg = retro ? "#7CFF9A" : "#D4D4D4";
  return (
    <div style={{ position: "absolute", left: cx - w / 2, top: cy - h / 2, width: w, height: h }}>
      <Pop at={at} out={out} rise={40} scaleFrom={0.94} style={{ width: "100%", height: "100%" }}>
        <div style={{ width: "100%", height: "100%", borderRadius: retro ? 6 : 22, overflow: "hidden", background: retro ? "#06140A" : "#16171A",
          boxShadow: `0 30px 70px rgba(0,0,0,0.65), 0 0 0 1.5px ${retro ? "rgba(124,255,154,0.25)" : "rgba(255,255,255,0.12)"}` }}>
          <div style={{ height: 58, display: "flex", alignItems: "center", gap: 12, padding: "0 22px", background: retro ? "#0B2112" : "#202125", borderBottom: `1px solid ${C.line}` }}>
            {!retro && ["#FF5F57", "#FEBC2E", "#28C840"].map((c) => <div key={c} style={{ width: 16, height: 16, borderRadius: 8, background: c }} />)}
            <div style={{ fontFamily: F.mono, fontSize: 22, color: retro ? fg : C.sub, marginLeft: retro ? 0 : 10 }}>{title}</div>
          </div>
          <div style={{ padding: "26px 30px", fontFamily: F.mono, fontSize: 30, lineHeight: 1.55, color: fg, textShadow: retro ? "0 0 8px rgba(124,255,154,0.5)" : undefined }}>
            {lines.map((l, i) => {
              const n = Array.from(l.text).length;
              const k = Math.floor(n * ramp(T, l.at, l.at + (l.type ?? 0.8), E.linear));
              if (T < l.at) return <div key={i} style={{ height: "1.55em" }} />;
              return (
                <div key={i} style={{ color: l.color ?? fg, whiteSpace: "pre" }}>
                  {Array.from(l.text).slice(0, k).join("")}
                  {k < n && <span style={{ background: fg, color: "transparent" }}>_</span>}
                </div>
              );
            })}
          </div>
        </div>
      </Pop>
    </div>
  );
};

/**
 * 自循环环形图:两个节点在环上,箭头沿环转;spin = [[秒, 圈/秒]…] 控制转速(说到「速度就快了」加速)。
 * 中间放一个词(RSI)。
 */
export const Loop: React.FC<{ cx: number; cy: number; r: number; at: number; out?: number; a: string; b: string; center: string; spin: [number, number][] }> = ({ cx, cy, r, at, out, a, b, center, spin }) => {
  const T = useT();
  // 角度 = 转速积分(分段线性转速 → 逐段累加)
  let ang = 0;
  for (let i = 0; i < spin.length; i++) {
    const [t0, v0] = spin[i];
    const [t1, v1] = spin[i + 1] ?? [Math.max(T, t0), v0];
    if (T <= t0) break;
    const te = Math.min(T, t1);
    const f = (te - t0) / Math.max(1e-6, t1 - t0);
    ang += (te - t0) * (v0 + (v0 + (v1 - v0) * f)) / 2 * 360;
  }
  const arc = (from: number, to: number) => {
    const p = (d: number) => [cx + r * Math.cos(((d - 90) * Math.PI) / 180), cy + r * Math.sin(((d - 90) * Math.PI) / 180)];
    const [x0, y0] = p(from);
    const [x1, y1] = p(to);
    return `M${x0},${y0} A${r},${r} 0 0 1 ${x1},${y1}`;
  };
  const node = (label: string, deg: number) => {
    const x = cx + r * Math.cos(((deg - 90) * Math.PI) / 180);
    const y = cy + r * Math.sin(((deg - 90) * Math.PI) / 180);
    return (
      <div style={{ position: "absolute", left: x, top: y, translate: "-50% -50%" }}>
        <div style={{ padding: "18px 34px", borderRadius: 999, background: "#1B1B1E", border: `2px solid ${C.line2}`, fontFamily: F.sans, fontWeight: 600, fontSize: 40, color: C.text, whiteSpace: "nowrap", boxShadow: "0 20px 50px rgba(0,0,0,0.6)" }}>{label}</div>
      </div>
    );
  };
  return (
    <Pop at={at} out={out} rise={30} scaleFrom={0.9} style={{ position: "absolute", inset: 0 }}>
      <svg width={1080} height={1920} style={{ position: "absolute", left: 0, top: 0 }}>
        <defs>
          <marker id="loopah" markerUnits="userSpaceOnUse" markerWidth="26" markerHeight="26" refX="6" refY="13" orient="auto">
            <path d="M0,3 L20,13 L0,23 z" fill={C.accent} />
          </marker>
        </defs>
        <circle cx={cx} cy={cy} r={r} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={3} />
        <g transform={`rotate(${ang % 360} ${cx} ${cy})`}>
          <path d={arc(20, 150)} fill="none" stroke={C.accent} strokeWidth={7} strokeLinecap="round" markerEnd="url(#loopah)" style={{ filter: "drop-shadow(0 0 10px rgba(255,236,138,0.6))" }} />
          <path d={arc(200, 330)} fill="none" stroke={C.accent} strokeWidth={7} strokeLinecap="round" markerEnd="url(#loopah)" style={{ filter: "drop-shadow(0 0 10px rgba(255,236,138,0.6))" }} />
        </g>
      </svg>
      {node(a, 0)}
      {node(b, 180)}
      <div style={{ position: "absolute", left: cx, top: cy, translate: "-50% -50%", fontFamily: F.en, fontSize: 120, color: C.accent }}>{center.toLowerCase()}</div>
    </Pop>
  );
};

/** 大数字(猴尊宋体渐变)+ 单位,配 kit 的 Counter 滚动 */
export const BigNum: React.FC<{ cx: number; cy: number; from: number; to: number; at: number; dur?: number; fmt: (n: number) => string; unit?: string; size?: number; out?: number }> = ({ cx, cy, from, to, at, dur = 1.2, fmt, unit, size = 220, out }) => {
  const T = useT();
  const p = ramp(T, at, at + 0.4);
  const q = out !== undefined ? ramp(T, out, out + 0.4, E.in) : 0;
  return (
    <div style={{ position: "absolute", left: cx, top: cy, translate: "-50% -50%", opacity: p * (1 - q), textAlign: "center", whiteSpace: "nowrap",
      filter: `drop-shadow(0 0 ${size * 0.15}px rgba(255,236,138,0.25))` }}>
      <span style={{ fontFamily: F.key, fontSize: size, lineHeight: 1, backgroundImage: "linear-gradient(180deg, #FFFFFF 18%, #FFF3B7 92%)", WebkitBackgroundClip: "text", backgroundClip: "text", color: "transparent" }}>
        {fmt(lerp(from, to, ramp(T, at, at + dur, E.out)))}
      </span>
      {unit && <span style={{ fontFamily: F.key, fontSize: size * 0.4, color: C.accent, marginLeft: 12 }}>{unit}</span>}
    </div>
  );
};
