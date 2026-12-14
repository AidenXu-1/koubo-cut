import React, { createContext, useContext } from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { E, clamp01, env, kf, kfv, lerp, noise1, ramp } from "./lib/anim";
import { C, F, H, W, keyGradient } from "./lib/theme";

/* ───────── 全局时间(秒) ───────── */
export const TCtx = createContext(0);
export const useT = () => useContext(TCtx);

/* ───────── 镜头段:入场=从景深外对焦进来,出场=虚焦退走 ───────── */
export const Beat: React.FC<{
  from: number;
  to: number;
  children: React.ReactNode;
  inDur?: number;
  outDur?: number;
  z?: number;
}> = ({ from, to, children, inDur = 0.6, outDur = 0.4, z = 0 }) => {
  const T = useT();
  if (T < from - 0.3 || T > to + 0.2) return null;
  const pin = ramp(T, from - 0.2, from + inDur, E.out);
  const pout = ramp(T, to - outDur, to + 0.1, E.in);
  const op = clamp01(pin * 1.4) * (1 - pout);
  const sc = lerp(1.07, 1, pin) * lerp(1, 0.965, pout);
  const bl = (1 - pin) * 18 + pout * 16;
  return (
    <AbsoluteFill
      style={{
        opacity: op,
        scale: String(sc),
        filter: bl > 0.05 ? `blur(${bl.toFixed(2)}px)` : undefined,
        zIndex: z,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

/* ───────── 逐字显现:上浮 + 去模糊 + 淡入(AE 逐字错峰) ───────── */
export const Reveal: React.FC<{
  text: string;
  at: number;
  style?: React.CSSProperties;
  charStyle?: React.CSSProperties;
  stagger?: number;
  dur?: number;
  rise?: number;
  blur?: number;
  gradient?: boolean;
  out?: number; // 可选:单独退场时间
}> = ({ text, at, style, charStyle, stagger = 0.035, dur = 0.6, rise = 0.32, blur = 12, gradient, out }) => {
  const T = useT();
  const chars = Array.from(text);
  let k = 0;
  const outP = out !== undefined ? ramp(T, out, out + 0.35, E.in) : 0;
  return (
    <div style={{ ...style }}>
      {chars.map((ch, i) => {
        if (ch === "\n") return <br key={i} />;
        const idx = k++;
        const p = ramp(T, at + idx * stagger, at + idx * stagger + dur, E.brake);
        return (
          <span
            key={i}
            style={{
              display: "inline-block",
              whiteSpace: "pre",
              opacity: clamp01(p * 1.3) * (1 - outP),
              translate: `0 ${((1 - p) * rise + outP * -0.2).toFixed(3)}em`,
              filter: (1 - p) * blur + outP * 10 > 0.05 ? `blur(${((1 - p) * blur + outP * 10).toFixed(2)}px)` : undefined,
              ...(gradient ? keyGradient : {}),
              ...charStyle,
            }}
          >
            {ch}
          </span>
        );
      })}
    </div>
  );
};

/** 重点字:猴尊宋体 + 白→浅黄渐变 */
export const Key: React.FC<{
  text: string;
  at: number;
  size: number;
  style?: React.CSSProperties;
  stagger?: number;
  out?: number;
  glow?: number;
}> = ({ text, at, size, style, stagger = 0.06, out, glow = 0.35 }) => (
  <Reveal
    text={text}
    at={at}
    stagger={stagger}
    dur={0.75}
    blur={16}
    gradient
    out={out}
    style={{
      fontFamily: F.key,
      fontSize: size,
      lineHeight: 1.12,
      letterSpacing: "0.02em",
      filter: `drop-shadow(0 0 ${size * 0.18}px rgba(255,236,138,${glow * 0.35}))`,
      ...style,
    }}
  />
);

/** 普通说明文字 */
export const Label: React.FC<{
  text: string;
  at: number;
  size?: number;
  color?: string;
  style?: React.CSSProperties;
  out?: number;
  weight?: number;
}> = ({ text, at, size = 34, color = C.sub, style, out, weight = 500 }) => (
  <Reveal
    text={text}
    at={at}
    stagger={0.018}
    dur={0.5}
    rise={0.4}
    blur={8}
    out={out}
    style={{ fontFamily: F.sans, fontSize: size, color, fontWeight: weight, letterSpacing: "0.04em", ...style }}
  />
);

/** 淡入+上浮的通用容器 */
export const Pop: React.FC<{
  at: number;
  out?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
  rise?: number;
  scaleFrom?: number;
  dur?: number;
  ease?: (x: number) => number;
}> = ({ at, out, children, style, rise = 40, scaleFrom = 0.96, dur = 0.7, ease = E.brake }) => {
  const T = useT();
  const p = ramp(T, at, at + dur, ease);
  const q = out !== undefined ? ramp(T, out, out + 0.4, E.in) : 0;
  const b = (1 - p) * 14 + q * 12;
  return (
    <div
      style={{
        opacity: clamp01(p * 1.3) * (1 - q),
        translate: `0 ${((1 - p) * rise - q * 20).toFixed(2)}px`,
        scale: String(lerp(scaleFrom, 1, p) * lerp(1, 0.97, q)),
        filter: b > 0.05 ? `blur(${b.toFixed(2)}px)` : undefined,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** 胶囊标签 */
export const Chip: React.FC<{
  text: string;
  at: number;
  out?: number;
  accent?: boolean;
  size?: number;
  icon?: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ text, at, out, accent, size = 30, icon, style }) => {
  const T = useT();
  const glow = accent ? 0.5 + 0.5 * Math.sin((T - at) * 2.4) : 0;
  return (
    <Pop at={at} out={out} rise={24} scaleFrom={0.85} ease={E.back} dur={0.6} style={{ display: "inline-block", ...style }}>
      <div
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: size * 0.4,
          padding: `${size * 0.34}px ${size * 0.8}px`,
          borderRadius: 999,
          fontFamily: F.sans,
          fontWeight: 600,
          fontSize: size,
          letterSpacing: "0.04em",
          color: accent ? "#141414" : C.text,
          background: accent ? C.accent : "rgba(255,255,255,0.06)",
          border: accent ? "none" : `1.5px solid ${C.line2}`,
          boxShadow: accent ? `0 0 ${20 + glow * 24}px rgba(255,236,138,${0.25 + glow * 0.2})` : "none",
          backdropFilter: "blur(12px)",
          whiteSpace: "nowrap", // 放进 flex 行或窄容器时别折成两行
        }}
      >
        {icon}
        {text}
      </div>
    </Pop>
  );
};

/* ───────── 摄像机:关键帧推拉摇移 + 永不冻帧的慢漂移 ───────── */
export const Cam: React.FC<{
  keys: [number, number[]][]; // [t, [x, y, scale, rotDeg]]  x/y 为画面中心偏移(px)
  children: React.ReactNode;
  drift?: number;
  ease?: (x: number) => number;
  seed?: number;
}> = ({ keys, children, drift = 1, ease = E.inOut, seed = 3 }) => {
  const T = useT();
  const [x, y, s, r] = kfv(T, keys, ease);
  const dx = noise1(T * 0.21, seed) * 10 * drift;
  const dy = noise1(T * 0.17, seed + 5) * 7 * drift;
  const dr = noise1(T * 0.13, seed + 9) * 0.25 * drift;
  const ds = 1 + 0.006 * Math.sin(T * 0.4 + seed) * drift;
  return (
    <AbsoluteFill
      style={{
        transformOrigin: "50% 50%",
        translate: `${(-x + dx).toFixed(2)}px ${(-y + dy).toFixed(2)}px`,
        scale: String((s * ds).toFixed(4)),
        rotate: `${((r ?? 0) + dr).toFixed(3)}deg`,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};

/** 景深:离焦平面越远越糊 */
export const Depth: React.FC<{
  d: number;
  focus: number;
  k?: number;
  max?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
  dim?: number;
}> = ({ d, focus, k = 14, max = 22, children, style, dim = 0.35 }) => {
  const off = Math.abs(d - focus);
  const b = Math.min(max, off * k);
  return (
    <div
      style={{
        filter: b > 0.05 ? `blur(${b.toFixed(2)}px) brightness(${(1 - Math.min(1, off) * dim).toFixed(3)})` : undefined,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/* ───────── 截图取景器:虚拟摄像机 + 聚焦区(区外虚化压暗,区内清晰+黄框) ───────── */
export type Spot = { t: number; rect: [number, number, number, number]; label?: string; end?: number };

export const Shot: React.FC<{
  src: string;
  pw: number; // 页面 css 宽(图片像素/2)
  ph: number;
  frame: [number, number, number, number];
  cam: [number, number[]][]; // [t, [cx, cy, viewW]]
  spots?: Spot[];
  radius?: number;
  chrome?: string; // 顶部地址栏文字
  spotBlur?: number;
  seed?: number;
  tilt?: number;
  pins?: { x: number; y: number; n: string; at: number; out?: number }[];
}> = ({ src, pw, ph, frame, cam, spots = [], radius = 22, chrome, spotBlur = 5, seed = 1, tilt = 0, pins = [] }) => {
  const T = useT();
  const [fx, fy, fw, fh0] = frame;
  const barH = chrome ? 52 : 0;
  const fh = fh0 - barH;
  const [cx0, cy0, vw] = kfv(T, cam, E.inOut);
  const cx = cx0 + noise1(T * 0.2, seed) * 4;
  const cy = cy0 + noise1(T * 0.16, seed + 3) * 3;
  const s = fw / vw;
  const tx = fw / 2 - cx * s;
  const ty = fh / 2 - cy * s;

  // 当前聚焦区
  let on = 0;
  let rect: number[] = [0, 0, 10, 10];
  let label: string | undefined;
  let labelT = 0;
  if (spots.length) {
    const keys: [number, number[]][] = [];
    spots.forEach((sp) => keys.push([sp.t, sp.rect]));
    rect = kfv(T, keys.length === 1 ? [keys[0], [keys[0][0] + 1, keys[0][1]]] : keys, E.inOut);
    // 取已经开始的最后一个 spot
    let cur: Spot | undefined;
    for (const sp of spots) if (T >= sp.t - 0.3) cur = sp;
    const first = spots[0];
    const last = spots[spots.length - 1];
    const endT = last.end ?? 1e9;
    on = ramp(T, first.t - 0.3, first.t + 0.4, E.out) * (1 - ramp(T, endT - 0.3, endT + 0.2, E.inOut));
    if (cur && T < (cur.end ?? 1e9)) {
      label = cur.label;
      labelT = cur.t;
    }
  }
  const [rx, ry, rw, rh] = rect;
  const pad = 8;
  const inset = `inset(${ry - pad}px ${pw - rx - rw - pad}px ${ph - ry - rh - pad}px ${rx - pad}px round 12px)`;
  // 视口坐标下的框
  const bx = tx + (rx - pad) * s;
  const by = ty + (ry - pad) * s;
  const bw = (rw + pad * 2) * s;
  const bh = (rh + pad * 2) * s;

  const page = (extra: React.CSSProperties, key: string) => (
    <div
      key={key}
      style={{
        position: "absolute",
        left: 0,
        top: 0,
        width: pw,
        height: ph,
        transformOrigin: "0 0",
        translate: `${tx.toFixed(2)}px ${ty.toFixed(2)}px`,
        scale: String(s.toFixed(5)),
        ...extra,
      }}
    >
      <Img src={staticFile(src)} style={{ width: pw, height: ph, display: "block" }} />
    </div>
  );

  return (
    <div
      style={{
        position: "absolute",
        left: fx,
        top: fy,
        width: fw,
        height: fh0,
        borderRadius: radius,
        overflow: "hidden",
        background: "#0D1117",
        boxShadow: "0 40px 120px rgba(0,0,0,0.7), 0 0 0 1.5px rgba(255,255,255,0.12)",
        transform: tilt ? `perspective(2400px) rotateY(${tilt}deg)` : undefined,
      }}
    >
      {chrome && (
        <div
          style={{
            height: barH,
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "0 20px",
            background: "#18181A",
            borderBottom: `1px solid ${C.line}`,
          }}
        >
          {[0, 1, 2].map((i) => (
            <div key={i} style={{ width: 13, height: 13, borderRadius: 7, background: "#3A3A3D" }} />
          ))}
          <div
            style={{
              marginLeft: 18,
              flex: 1,
              height: 30,
              borderRadius: 8,
              background: "#0F0F10",
              color: C.sub,
              fontFamily: F.mono,
              fontSize: 17,
              display: "flex",
              alignItems: "center",
              padding: "0 14px",
            }}
          >
            {chrome}
          </div>
        </div>
      )}
      <div style={{ position: "relative", width: fw, height: fh, overflow: "hidden" }}>
        {page(
          {
            filter:
              on > 0.01
                ? `blur(${((on * spotBlur) / Math.max(0.6, s)).toFixed(2)}px) brightness(${(1 - on * 0.58).toFixed(3)})`
                : undefined,
          },
          "base",
        )}
        {on > 0.01 && page({ clipPath: inset }, "sharp")}
        {on > 0.01 && (
          <div
            style={{
              position: "absolute",
              left: bx,
              top: by,
              width: bw,
              height: bh,
              borderRadius: 12 * s,
              border: `2.5px solid ${C.accent}`,
              opacity: on,
              boxShadow: `0 0 28px rgba(255,236,138,0.35), inset 0 0 18px rgba(255,236,138,0.12)`,
            }}
          />
        )}
        {pins.map((pn, i) => {
          const pp = ramp(T, pn.at, pn.at + 0.5, E.back) * (pn.out !== undefined ? 1 - ramp(T, pn.out, pn.out + 0.3) : 1);
          if (pp <= 0.001) return null;
          const px = tx + pn.x * s;
          const py = ty + pn.y * s;
          const pulse = 1 + 0.5 * ((T - pn.at) % 1.2) / 1.2;
          return (
            <div key={i} style={{ position: "absolute", left: px - 28, top: py - 28, width: 56, height: 56, scale: String(pp) }}>
              <div style={{ position: "absolute", inset: 0, borderRadius: 28, border: `2px solid ${C.accent}`, scale: String(pulse), opacity: 1.6 - pulse }} />
              <div
                style={{
                  position: "absolute",
                  inset: 0,
                  borderRadius: 28,
                  background: C.accent,
                  color: "#141414",
                  fontFamily: F.sans,
                  fontWeight: 800,
                  fontSize: 28,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  boxShadow: "0 0 30px rgba(255,236,138,0.6)",
                }}
              >
                {pn.n}
              </div>
            </div>
          );
        })}
        {on > 0.01 && label && (
          <div
            style={{
              position: "absolute",
              top: Math.max(12, Math.min(fh - 60, by - 58 < 8 ? by + bh + 14 : by - 58)),
              left: Math.max(12, Math.min(fw - 420, bx)),
              opacity: on * ramp(T, labelT, labelT + 0.4),
              translate: `0 ${(1 - ramp(T, labelT, labelT + 0.5, E.brake)) * 14}px`,
              padding: "8px 18px",
              borderRadius: 10,
              background: C.accent,
              color: "#141414",
              fontFamily: F.sans,
              fontWeight: 700,
              fontSize: 24,
              whiteSpace: "nowrap",
            }}
          >
            {label}
          </div>
        )}
      </div>
    </div>
  );
};

/* ───────── AI 对话窗 ───────── */
export type Msg = { role: "user" | "ai"; text: string; at: number; type?: number };

const renderMarked = (s: string) => {
  // [[高亮]] → 黄色
  const parts = s.split(/(\[\[.*?\]\])/g);
  return parts.map((p, i) =>
    p.startsWith("[[") ? (
      <span key={i} style={{ color: C.accent, fontWeight: 700 }}>
        {p.slice(2, -2)}
      </span>
    ) : (
      <span key={i}>{p}</span>
    ),
  );
};

const typed = (s: string, n: number) => {
  // 截取 n 个可见字符,保留 [[ ]] 标记
  let out = "";
  let cnt = 0;
  let i = 0;
  while (i < s.length && cnt < n) {
    if (s.startsWith("[[", i)) {
      out += "[[";
      i += 2;
      continue;
    }
    if (s.startsWith("]]", i)) {
      out += "]]";
      i += 2;
      continue;
    }
    out += s[i];
    i++;
    cnt++;
  }
  if ((out.match(/\[\[/g) || []).length > (out.match(/\]\]/g) || []).length) out += "]]";
  return out;
};

export const Chat: React.FC<{
  frame: [number, number, number, number];
  msgs: Msg[];
  title?: string;
  size?: number;
}> = ({ frame, msgs, title = "AI 助手", size = 34 }) => {
  const T = useT();
  const [x, y, w, h] = frame;
  const shown = msgs.filter((m) => T >= m.at - 0.2);
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        width: w,
        height: h,
        borderRadius: 30,
        background: "linear-gradient(180deg, rgba(28,28,30,0.92), rgba(18,18,20,0.94))",
        boxShadow: "0 40px 120px rgba(0,0,0,0.6), 0 0 0 1.5px rgba(255,255,255,0.10)",
        overflow: "hidden",
        fontFamily: F.sans,
        backdropFilter: "blur(20px)",
      }}
    >
      <div
        style={{
          height: 76,
          display: "flex",
          alignItems: "center",
          gap: 14,
          padding: "0 32px",
          borderBottom: `1px solid ${C.line}`,
          color: C.text,
          fontSize: 26,
          fontWeight: 600,
          letterSpacing: "0.06em",
        }}
      >
        <Sparkle size={26} />
        {title}
        <div style={{ flex: 1 }} />
        <div style={{ width: 10, height: 10, borderRadius: 5, background: C.accent, opacity: 0.5 + 0.5 * Math.sin(T * 3) }} />
      </div>
      <div
        style={{
          position: "absolute",
          left: 32,
          right: 32,
          bottom: 36,
          display: "flex",
          flexDirection: "column",
          gap: 26,
        }}
      >
        {shown.map((m, i) => {
          const p = ramp(T, m.at - 0.2, m.at + 0.45, E.brake);
          const isUser = m.role === "user";
          const len = Array.from(m.text.replace(/\[\[|\]\]/g, "")).length;
          const typeDur = m.type ?? (isUser ? len * 0.045 : 0);
          let body: React.ReactNode;
          if (isUser) {
            const n = typeDur > 0 ? Math.floor(clamp01((T - m.at) / typeDur) * len) : len;
            const caret = n < len || Math.floor(T * 2.2) % 2 === 0;
            body = (
              <>
                {renderMarked(typed(m.text, n))}
                {n < len + 1 && T - m.at < typeDur + 1.5 && (
                  <span style={{ display: "inline-block", width: 3, height: size * 1.05, marginLeft: 3, background: caret ? C.accent : "transparent", verticalAlign: "middle" }} />
                )}
              </>
            );
          } else {
            const thinking = T < m.at + 0.7;
            body = thinking ? (
              <span style={{ letterSpacing: 8 }}>
                {[0, 1, 2].map((d) => (
                  <span key={d} style={{ opacity: 0.3 + 0.7 * Math.max(0, Math.sin(T * 8 - d * 0.9)) }}>
                    ●
                  </span>
                ))}
              </span>
            ) : (
              <Reveal text={m.text.replace(/\[\[|\]\]/g, "")} at={m.at + 0.7} stagger={0.02} dur={0.4} rise={0.3} blur={6} />
            );
          }
          return (
            <div
              key={i}
              style={{
                alignSelf: isUser ? "flex-end" : "flex-start",
                maxWidth: "88%",
                opacity: p,
                translate: `0 ${(1 - p) * 30}px`,
                display: "flex",
                gap: 16,
                alignItems: "flex-start",
              }}
            >
              {!isUser && (
                <div style={{ marginTop: 6 }}>
                  <Sparkle size={30} />
                </div>
              )}
              <div
                style={{
                  padding: isUser ? "20px 28px" : "8px 0",
                  borderRadius: 24,
                  borderBottomRightRadius: isUser ? 8 : 24,
                  background: isUser ? "#2A2A2D" : "transparent",
                  color: C.text,
                  fontSize: size,
                  lineHeight: 1.55,
                  letterSpacing: "0.02em",
                  fontWeight: 500,
                  whiteSpace: "pre-wrap",
                }}
              >
                {body}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* ───────── 小图形 ───────── */
export const Sparkle: React.FC<{ size?: number; color?: string }> = ({ size = 24, color = C.accent }) => (
  <svg width={size} height={size} viewBox="0 0 24 24">
    <path d="M12 1.5 C13 8 16 11 22.5 12 C16 13 13 16 12 22.5 C11 16 8 13 1.5 12 C8 11 11 8 12 1.5 Z" fill={color} />
  </svg>
);

export const GitHubMark: React.FC<{ size?: number; color?: string; style?: React.CSSProperties }> = ({ size = 64, color = "#fff", style }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" style={style}>
    <path
      fill={color}
      d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"
    />
  </svg>
);

export const StarIcon: React.FC<{ size?: number; fill?: string; stroke?: string; sw?: number }> = ({ size = 40, fill = "none", stroke = C.accent, sw = 1.6 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24">
    <path
      d="M12 2.2l2.95 6.2 6.8.85-5 4.7 1.28 6.75L12 17.4l-6.03 3.3 1.28-6.75-5-4.7 6.8-.85z"
      fill={fill}
      stroke={stroke}
      strokeWidth={sw}
      strokeLinejoin="round"
    />
  </svg>
);

/** 手绘感线条:按进度画出 */
export const DrawLine: React.FC<{
  d: string;
  at: number;
  dur?: number;
  w: number;
  h: number;
  color?: string;
  sw?: number;
  style?: React.CSSProperties;
  len?: number;
}> = ({ d, at, dur = 0.6, w, h, color = C.accent, sw = 5, style, len = 2000 }) => {
  const T = useT();
  const p = ramp(T, at, at + dur, E.inOut);
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} style={{ position: "absolute", overflow: "visible", ...style }}>
      <path d={d} fill="none" stroke={color} strokeWidth={sw} strokeLinecap="round" strokeDasharray={len} strokeDashoffset={len * (1 - p)} />
    </svg>
  );
};

/** 删除线:按被包裹元素的实际宽度划过 */
export const Strike: React.FC<{ at: number; children: React.ReactNode }> = ({ at, children }) => {
  const T = useT();
  const p = ramp(T, at, at + 0.32, E.inOut);
  return (
    <div style={{ position: "relative", display: "inline-block" }}>
      <div style={{ opacity: 1 - p * 0.45 }}>{children}</div>
      <div
        style={{
          position: "absolute",
          left: -8,
          right: -8,
          top: "54%",
          height: 7,
          borderRadius: 4,
          background: C.accent,
          boxShadow: "0 0 16px rgba(255,236,138,0.6)",
          transformOrigin: "0 50%",
          scale: `${p} 1`,
        }}
      />
    </div>
  );
};

/** 数字滚动 */
export const Counter: React.FC<{ from: number; to: number; at: number; dur?: number; fmt?: (n: number) => string; style?: React.CSSProperties }> = ({
  from,
  to,
  at,
  dur = 1.4,
  fmt = (n) => Math.round(n).toLocaleString("en-US"),
  style,
}) => {
  const T = useT();
  const p = ramp(T, at, at + dur, E.out);
  return <span style={style}>{fmt(lerp(from, to, p))}</span>;
};

/* ───────── 底层背景:深灰 + 缓慢漂移的点阵 + 顶光 ───────── */
export const BaseBG: React.FC = () => {
  const T = useT();
  const ox = (T * 6) % 48;
  const oy = (T * 3.5) % 48;
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      <AbsoluteFill
        style={{
          backgroundImage: "radial-gradient(rgba(255,255,255,0.09) 1.2px, transparent 1.3px)",
          backgroundSize: "48px 48px",
          backgroundPosition: `${ox}px ${oy}px`,
          maskImage: "radial-gradient(ellipse 70% 70% at 50% 45%, #000 20%, transparent 85%)",
          WebkitMaskImage: "radial-gradient(ellipse 70% 70% at 50% 45%, #000 20%, transparent 85%)",
        }}
      />
      <AbsoluteFill
        style={{
          background: `radial-gradient(ellipse 60% 50% at ${30 + 10 * Math.sin(T * 0.1)}% 0%, rgba(255,255,255,0.07), transparent 70%)`,
        }}
      />
    </AbsoluteFill>
  );
};

/* ───────── 胶片颗粒 + 暗角(全片统一质感) ───────── */
export const Grain: React.FC<{ frame: number }> = ({ frame }) => {
  const seed = frame % 12;
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0, opacity: 0.075, mixBlendMode: "overlay" }}>
        <filter id={`g${seed}`}>
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves={2} seed={seed} stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter={`url(#g${seed})`} />
      </svg>
      <AbsoluteFill style={{ background: "radial-gradient(ellipse 85% 80% at 50% 50%, transparent 55%, rgba(0,0,0,0.55) 100%)" }} />
    </AbsoluteFill>
  );
};

/** 侧边文字区的暗色渐变(FULL/SIDE 形态下压住 A-roll 保可读) */
export const SideShade: React.FC<{ side: "left" | "right"; at: number; to: number; strength?: number }> = ({ side, at, to, strength = 0.75 }) => {
  const T = useT();
  const o = env(T, at - 0.2, to + 0.2, 0.7, 0.5) * strength;
  return (
    <AbsoluteFill
      style={{
        opacity: o,
        background:
          side === "right"
            ? "linear-gradient(90deg, transparent 38%, rgba(8,8,9,0.85) 70%, rgba(8,8,9,0.95))"
            : "linear-gradient(270deg, transparent 38%, rgba(8,8,9,0.85) 70%, rgba(8,8,9,0.95))",
      }}
    />
  );
};

export { kf, env, ramp, E, lerp, clamp01, noise1 };
