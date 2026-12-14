import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { Chip, Key, Label, Pop, Strike, useT } from "./kit";
import { E, lerp, ramp } from "./lib/anim";
import { C, F } from "./lib/theme";

/**
 * 演讲场景叠加部件：人全程全屏，补充素材叠在胸口以下、字幕以上（y≈980–1400）。
 * 所有部件用画面坐标；at/out 是秒。
 */

/** 托底：从画面最下面往上整片渐变，到脸下方淡完 */
export const LowShade: React.FC<{ at: number; to: number; strength?: number }> = ({ at, to, strength = 0.62 }) => {
  const T = useT();
  const k = ramp(T, at - 0.2, at + 0.4) * (1 - ramp(T, to - 0.3, to + 0.2));
  if (k <= 0) return null;
  return <AbsoluteFill style={{ background: `linear-gradient(0deg, rgba(0,0,0,${strength * k}) 0%, rgba(0,0,0,${strength * k * 0.9}) 28%, rgba(0,0,0,${strength * k * 0.6}) 44%, transparent 60%)` }} />;
};

/** 整段可见：from–to 之间显示，进出淡入淡出（不缩放，叠在人身上不晃） */
export const Seg: React.FC<{ from: number; to: number; children: React.ReactNode }> = ({ from, to, children }) => {
  const T = useT();
  if (T < from - 0.3 || T > to + 0.4) return null;
  const op = ramp(T, from - 0.15, from + 0.35) * (1 - ramp(T, to - 0.2, to + 0.25));
  return <AbsoluteFill style={{ opacity: op }}>{children}</AbsoluteFill>;
};

/** 居中容器 */
export const Mid: React.FC<{ cx?: number; cy: number; children: React.ReactNode; style?: React.CSSProperties }> = ({ cx = 540, cy, children, style }) => (
  <div style={{ position: "absolute", left: cx, top: cy, translate: "-50% -50%", ...style }}>{children}</div>
);

export type It = { text: string; at: number; accent?: boolean; strike?: number; dim?: number };

/** 一排/多排胶囊，自动换行居中；strike = 划掉的时刻，dim = 变灰的时刻 */
export const Chips: React.FC<{ cy: number; items: It[]; size?: number; width?: number; gap?: number }> = ({ cy, items, size = 38, width = 940, gap = 16 }) => {
  const T = useT();
  return (
    <Mid cy={cy} style={{ width, display: "flex", flexWrap: "wrap", justifyContent: "center", gap }}>
      {items.map((it) => {
        const chip = <Chip text={it.text} at={it.at} size={size} accent={it.accent && (it.dim === undefined || T < it.dim)} />;
        const d = it.dim !== undefined ? ramp(T, it.dim, it.dim + 0.4) : 0;
        return (
          <div key={it.text} style={{ opacity: 1 - 0.55 * d, filter: d > 0.01 ? `grayscale(${d})` : undefined }}>
            {it.strike !== undefined ? <Strike at={it.strike}>{chip}</Strike> : chip}
          </div>
        );
      })}
    </Mid>
  );
};

/** 竖排清单：标题 + 逐条出现、出现时打勾 */
export const Checklist: React.FC<{ cx?: number; cy: number; w?: number; title?: string; at: number; items: It[]; size?: number }> = ({ cx = 540, cy, w = 760, title, at, items, size = 38 }) => {
  const T = useT();
  return (
    <Mid cx={cx} cy={cy}>
      <Pop at={at} rise={30} dur={0.6}>
        <div style={{ width: w, padding: "26px 34px", borderRadius: 26, background: "rgba(20,20,22,0.82)", boxShadow: "0 26px 60px rgba(0,0,0,0.5), 0 0 0 1.5px rgba(255,255,255,0.10)", backdropFilter: "blur(14px)" }}>
          {title && <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: size * 0.72, color: C.sub, letterSpacing: "0.12em", marginBottom: 14 }}>{title}</div>}
          <div style={{ display: "grid", gridTemplateColumns: items.length > 4 ? "1fr 1fr" : "1fr", gap: "12px 26px" }}>
            {items.map((it) => {
              const p = ramp(T, it.at, it.at + 0.4, E.back);
              return (
                <div key={it.text} style={{ display: "flex", alignItems: "center", gap: 16, opacity: lerp(0.25, 1, ramp(T, it.at - 0.1, it.at + 0.2)) }}>
                  <div style={{ width: size * 0.95, height: size * 0.95, borderRadius: 10, border: `2px solid ${p > 0 ? C.accent : C.line2}`, display: "flex", alignItems: "center", justifyContent: "center",
                    background: p > 0 ? "rgba(255,236,138,0.14)" : "transparent", flex: "none" }}>
                    <span style={{ color: C.accent, fontFamily: F.sans, fontWeight: 800, fontSize: size * 0.7, scale: String(p) }}>✓</span>
                  </div>
                  <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: size, color: it.accent ? C.accent : C.text, whiteSpace: "nowrap" }}>{it.text}</div>
                </div>
              );
            })}
          </div>
        </div>
      </Pop>
    </Mid>
  );
};

/** 对话气泡（微信风）：side=left 别人说的（白底），right 自己说的（绿底） */
export const Bubble: React.FC<{ x: number; y: number; text: string; at: number; side?: "left" | "right"; size?: number; out?: number; who?: string }> = ({ x, y, text, at, side = "left", size = 36, out, who }) => (
  <div style={{ position: "absolute", left: side === "left" ? x : undefined, right: side === "right" ? 1080 - x : undefined, top: y }}>
    <Pop at={at} out={out} rise={22} scaleFrom={0.88} ease={E.back} dur={0.5} style={{ transformOrigin: side === "left" ? "left bottom" : "right bottom" }}>
      {who && <div style={{ fontFamily: F.sans, fontSize: size * 0.6, color: C.sub, marginBottom: 6, textAlign: side }}>{who}</div>}
      <div style={{ maxWidth: 640, padding: `${size * 0.42}px ${size * 0.6}px`, borderRadius: 16, fontFamily: F.sans, fontWeight: 500, fontSize: size, lineHeight: 1.3,
        background: side === "left" ? "#F2F2F2" : "#95EC69", color: "#111", boxShadow: "0 14px 34px rgba(0,0,0,0.45)" }}>{text}</div>
    </Pop>
  </div>
);

/** 一排图标（App 圆角）+ 名字，可单独失焦/划掉 */
export const Icons: React.FC<{ cy: number; size?: number; gap?: number; items: { img: string; name?: string; at: number; tag?: string; dim?: number; strike?: number }[] }> = ({ cy, size = 150, gap = 46, items }) => {
  const T = useT();
  return (
    <Mid cy={cy} style={{ display: "flex", gap, alignItems: "flex-start" }}>
      {items.map((it) => {
        const d = it.dim !== undefined ? ramp(T, it.dim, it.dim + 0.4) : 0;
        const s = it.strike !== undefined ? ramp(T, it.strike, it.strike + 0.3, E.inOut) : 0;
        return (
          <Pop key={it.img + it.at} at={it.at} rise={30} scaleFrom={0.9} dur={0.6}>
            <div style={{ position: "relative", display: "flex", flexDirection: "column", alignItems: "center", gap: 12, opacity: 1 - 0.6 * d, filter: d > 0.01 ? `blur(${4 * d}px) grayscale(${d})` : undefined }}>
              <Img src={staticFile(it.img)} style={{ width: size, height: size, borderRadius: size * 0.225, objectFit: "cover", boxShadow: "0 18px 40px rgba(0,0,0,0.55), 0 0 0 1.5px rgba(255,255,255,0.12)" }} />
              {it.name && <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: 32, color: C.text, whiteSpace: "nowrap" }}>{it.name}</div>}
              {it.tag && <Chip text={it.tag} at={it.at + 0.3} size={24} />}
              {s > 0 && <div style={{ position: "absolute", left: -14, right: -14, top: size / 2, height: 8, borderRadius: 4, background: "#FF6B5B", transformOrigin: "0 50%", scale: `${s} 1`, rotate: "-12deg" }} />}
            </div>
          </Pop>
        );
      })}
    </Mid>
  );
};

/** 箭头链：A → B → C，逐格出 */
export const Chain: React.FC<{ cy: number; items: It[]; size?: number }> = ({ cy, items, size = 38 }) => {
  const T = useT();
  return (
    <Mid cy={cy} style={{ display: "flex", alignItems: "center", gap: 14 }}>
      {items.map((it, i) => (
        <React.Fragment key={it.text}>
          {i > 0 && <div style={{ fontFamily: F.sans, fontSize: size, color: T >= it.at ? C.accent : "transparent" }}>→</div>}
          {it.strike !== undefined ? <Strike at={it.strike}><Chip text={it.text} at={it.at} size={size} accent={it.accent} /></Strike> : <Chip text={it.text} at={it.at} size={size} accent={it.accent} />}
        </React.Fragment>
      ))}
    </Mid>
  );
};

/** 中等大字（不带托底，叠素材时用）：猴尊宋体渐变 */
export const Big: React.FC<{ cy: number; text: string; at: number; size?: number; out?: number; cx?: number }> = ({ cy, text, at, size = 110, out, cx }) => (
  <Mid cx={cx} cy={cy} style={{ whiteSpace: "nowrap" }}><Key text={text} at={at} size={size} out={out} /></Mid>
);

/** 小说明字 */
export const Note: React.FC<{ cy: number; text: string; at: number; cx?: number; size?: number; color?: string }> = ({ cy, text, at, cx, size = 40, color = "#F2F2F2" }) => (
  <Mid cx={cx} cy={cy} style={{ whiteSpace: "nowrap" }}><Label text={text} at={at} size={size} color={color} weight={600} style={{ textShadow: "0 2px 12px rgba(0,0,0,0.85), 0 0 2px rgba(0,0,0,0.9)" }} /></Mid>
);

/** 数字跳档：按时间表依次显示，每次换档轻弹一下 */
export const Steps: React.FC<{ cy: number; cx?: number; steps: [number, string][]; size?: number; unit?: string; color?: string }> = ({ cy, cx, steps, size = 150, unit, color }) => {
  const T = useT();
  let cur = -1;
  steps.forEach(([t], i) => { if (T >= t) cur = i; });
  if (cur < 0) return null;
  const [t0, txt] = steps[cur];
  const p = ramp(T, t0, t0 + 0.35, E.back);
  return (
    <Mid cx={cx} cy={cy} style={{ display: "flex", alignItems: "baseline", gap: 10, scale: String(lerp(1.12, 1, p)) }}>
      <span style={{ fontFamily: F.key, fontSize: size, color: color ?? C.text, lineHeight: 1, filter: "drop-shadow(0 6px 20px rgba(0,0,0,0.6))" }}>{txt}</span>
      {unit && <span style={{ fontFamily: F.sans, fontWeight: 700, fontSize: size * 0.36, color: C.accent }}>{unit}</span>}
    </Mid>
  );
};

/**
 * 全屏 B-roll：图片铺满画面（cover），
 * cam = [[秒, 焦点x, 焦点y, 缩放]…]，焦点用「铺满后的画面坐标」，相邻两点之间 inOut 缓动、到点停住（不蠕动）；
 * spot = 某时刻起把其余部分压暗，只留 rect（同样是铺满后的坐标，跟着镜头走）。
 */
export const FullImage: React.FC<{ img: string; w: number; h: number; from: number; to: number; cam?: [number, number, number, number][]; spot?: { at: number; rect: [number, number, number, number] } }> = ({ img, w, h, from, to, cam = [], spot }) => {
  const T = useT();
  if (T < from - 0.3 || T > to + 0.4) return null;
  const k = Math.max(1080 / w, 1920 / h);
  const W = w * k, H = h * k;
  const keys: [number, number, number, number][] = cam.length ? cam : [[from, W / 2, H / 2, 1]];
  let [fx, fy, s] = [keys[0][1], keys[0][2], keys[0][3]];
  for (let i = 0; i < keys.length - 1; i++) {
    const [a, ...va] = keys[i];
    const [b, ...vb] = keys[i + 1];
    if (T >= b) { [fx, fy, s] = vb; continue; }
    if (T > a) { const p = E.inOut((T - a) / (b - a)); [fx, fy, s] = [lerp(va[0], vb[0], p), lerp(va[1], vb[1], p), lerp(va[2], vb[2], p)]; }
    break;
  }
  const left = Math.min(0, Math.max(1080 - W * s, 540 - fx * s));
  const top = Math.min(0, Math.max(1920 - H * s, 960 - fy * s));
  const op = ramp(T, from - 0.15, from + 0.3) * (1 - ramp(T, to - 0.2, to + 0.2));
  // 没给运镜的整屏图：在停留时间里慢慢放大 1 → 1.08
  const settle = cam.length ? lerp(1.04, 1, ramp(T, from, from + 0.8, E.brake)) : 1 + 0.08 * ramp(T, from, to, E.out);
  const sp = spot ? ramp(T, spot.at, spot.at + 0.5, E.inOut) : 0;
  return (
    <AbsoluteFill style={{ opacity: op, overflow: "hidden", background: "#000" }}>
      <div style={{ position: "absolute", left, top, width: W * s, height: H * s, scale: String(settle) }}>
        <Img src={staticFile(img)} style={{ width: "100%", height: "100%", display: "block" }} />
        {spot && sp > 0 && (
          <div style={{ position: "absolute", left: spot.rect[0] * s, top: spot.rect[1] * s, width: spot.rect[2] * s, height: spot.rect[3] * s,
            boxShadow: `0 0 0 4000px rgba(0,0,0,${0.62 * sp})`, borderRadius: 6 }} />
        )}
      </div>
    </AbsoluteFill>
  );
};

/** 慢慢放大：围绕 (cx,cy) 在 from–to 之间 1 → 1+amt，缓出 */
export const Grow: React.FC<{ cx?: number; cy: number; from: number; to: number; amt?: number; children: React.ReactNode }> = ({ cx = 540, cy, from, to, amt = 0.08, children }) => {
  const T = useT();
  const s = 1 + amt * ramp(T, from, to, E.out);
  return <AbsoluteFill style={{ transformOrigin: `${cx}px ${cy}px`, scale: String(s) }}>{children}</AbsoluteFill>;
};

/**
 * 一组对话气泡，整组在画面中间。
 * mode="zigzag"：组宽 width，单数条靠左、双数条靠右，竖着排；mode="wrap"：居中自动换行（一堆私信涌进来）。
 */
export const Bubbles: React.FC<{ cy: number; items: { text: string; at: number }[]; mode?: "zigzag" | "wrap"; width?: number; size?: number; gap?: number }> = ({ cy, items, mode = "zigzag", width = 760, size = 36, gap = 14 }) => (
  <Mid cy={cy} style={{ width, display: "flex", gap, ...(mode === "wrap" ? { flexWrap: "wrap", justifyContent: "center" } : { flexDirection: "column" }) }}>
    {items.map((it, i) => (
      <div key={it.text + i} style={{ display: "flex", justifyContent: mode === "wrap" ? "center" : i % 2 ? "flex-end" : "flex-start" }}>
        <Pop at={it.at} rise={22} scaleFrom={0.88} ease={E.back} dur={0.5} style={{ transformOrigin: i % 2 ? "right bottom" : "left bottom" }}>
          <div style={{ padding: `${size * 0.42}px ${size * 0.6}px`, borderRadius: 16, fontFamily: F.sans, fontWeight: 500, fontSize: size, lineHeight: 1.3, whiteSpace: "nowrap",
            background: "#F2F2F2", color: "#111", boxShadow: "0 14px 34px rgba(0,0,0,0.45)" }}>{it.text}</div>
        </Pop>
      </div>
    ))}
  </Mid>
);
