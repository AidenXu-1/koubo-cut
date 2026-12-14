import React from "react";
import { AbsoluteFill, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig, Easing } from "remotion";
import { Audio, Video } from "@remotion/media";

/** 画布 1080×1920。人头顶约在 y≈750，上方 110–740 是包装区。 */
export const C = {
  yel: "#FFEC8A",
  red: "#EB4848",
  white: "#FFFFFF",
  grey: "#BEBEC4",
  dim: "#7C7C84",
  panel: "rgba(14,14,18,0.78)",
};
export const F = { key: "HouZun", sans: "'PingFang SC','Source Han Sans CN','Noto Sans SC',sans-serif", en: "Cherolina" };
export const FPS = 30;

/* ---------------- 时间：字幕开头 → 秒 ---------------- */
export type Subs = [number, number, string, string?][];
export const mkT = (subs: Subs, dur: number) => (e: string | number): number => {
  if (typeof e === "number") return e;
  if (e === "end") return dur;
  const m = e.match(/^(.*?)([+-]\d+(\.\d+)?)?$/)!;
  const line = m[1].split("/")[0];
  const off = parseFloat(m[2] || "0");
  const hit = subs.find((s) => s[2].startsWith(line));
  if (!hit) throw new Error("找不到字幕「" + line + "」");
  return hit[0] + off;
};

/* ---------------- 音效 ---------------- */
const SFX: Record<string, [string, number, number]> = {
  // 名字: [文件, 截取长度, 音量]
  pop: ["pop.wav", 0.38, 0.22],
  click: ["click.wav", 0.23, 0.26],
  pos1: ["pos1.wav", 0.9, 0.26],
  pos2: ["pos2.wav", 1.1, 0.26],
  pos3: ["pos3.wav", 1.4, 0.24],
  whoosh: ["whoosh.wav", 1.0, 0.36],
  hu: ["hu.wav", 0.85, 0.4],
  blow: ["blow.wav", 0.55, 0.36],
  shutter: ["shutter.wav", 0.33, 0.3],
  stamp: ["shutter_hard.wav", 0.6, 0.22],
  boom: ["boom.wav", 2.2, 0.18],
  rise: ["rise.wav", 0.8, 0.28],
  cash: ["cash.wav", 1.1, 0.28],
  page: ["page.wav", 0.41, 0.3],
  type: ["type1.wav", 2.0, 0.14],
  slide: ["slide.wav", 0.48, 0.24],
  chalk: ["chalk.wav", 0.5, 0.24],
  beep: ["beep.wav", 0.31, 0.22],
  gear: ["gear.wav", 0.45, 0.22],
};
export const Sfx: React.FC<{ at: number; name: string; lead?: number }> = ({ at, name, lead = 0 }) => {
  const s = SFX[name];
  if (!s) return null;
  return (
    <Sequence from={Math.max(0, Math.round((at - lead) * FPS))} durationInFrames={Math.round(s[1] * FPS)} layout="none">
      <Audio src={staticFile("sfx/" + s[0])} volume={s[2]} />
    </Sequence>
  );
};

/* ---------------- 进出场容器 ---------------- */
type Enter = "pop" | "up" | "left" | "right" | "drop" | "fade";
export const Appear: React.FC<{
  from: number; to: number; x: number; y: number; enter?: Enter; rot?: number;
  exitTo?: { x: number; y: number; rot?: number }; sfx?: string; float?: boolean; z?: number;
  move?: { at: number; x: number; y: number; scale?: number; rot?: number }; children: React.ReactNode;
}> = ({ from, to, x, y, enter = "pop", rot = 0, exitTo, sfx, float = true, z = 0, move, children }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const a = from * fps;
  const b = to * fps;
  if (f < a - 1 || f > b + 1) return sfx ? <Sfx at={from} name={sfx} /> : null;
  const k = spring({ frame: f - a, fps, config: { damping: 15, stiffness: 170, mass: 0.8 } });
  const out = interpolate(f, [b - 9, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.cubic) });
  let dx = 0, dy = 0, sc = 1, r = rot;
  if (enter === "pop") sc = 0.55 + 0.45 * k;
  if (enter === "up") dy = 70 * (1 - k);
  if (enter === "left") { dx = -420 * (1 - k); r = rot - 14 * (1 - k); }
  if (enter === "right") { dx = 420 * (1 - k); r = rot + 14 * (1 - k); }
  if (enter === "drop") { dy = -260 * (1 - k); sc = 1.15 - 0.15 * k; }
  let px = x, py = y, ps = 1;
  if (move) {
    const m = spring({ frame: f - move.at * fps, fps, config: { damping: 18, stiffness: 120 } });
    px = x + (move.x - x) * m;
    py = y + (move.y - y) * m;
    ps = 1 + ((move.scale ?? 1) - 1) * m;
    r = r + ((move.rot ?? rot) - rot) * m;
  }
  let op = Math.min(1, k * 1.6);
  let blur = (1 - Math.min(1, k * 1.4)) * 14;
  if (exitTo) {
    const e = interpolate(f, [b - 12, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.quad) });
    px += (exitTo.x - px) * e;
    py += (exitTo.y - py) * e;
    r += ((exitTo.rot ?? r) - r) * e;
    op *= 1 - interpolate(e, [0.6, 1], [0, 1], { extrapolateLeft: "clamp" });
  } else {
    op *= 1 - out;
    blur += out * 10;
    sc *= 1 - 0.06 * out;
  }
  const fl = float ? Math.sin((f - a) / 38) * 5 : 0;
  return (
    <>
      {sfx ? <Sfx at={from} name={sfx} /> : null}
      <div style={{
        position: "absolute", left: px + dx, top: py + dy + fl, zIndex: z,
        transform: `translate(-50%,-50%) rotate(${r}deg) scale(${sc * ps})`,
        opacity: op, filter: blur > 0.2 ? `blur(${blur}px)` : undefined,
      }}>{children}</div>
    </>
  );
};

/* ---------------- 标签（11-06 用户选 A 版） ----------------
 * 正文猴尊宋体（和标题、重点字同款），不加底框、不加下划线；
 * 序号用同字体小号黄字放在正文上方居中；dim → 灰字；red → 红字。否定不用划线：用 kit2 的 FallAway 或 Behind 的 dimAt 或 Stamp。 */
const NUM: Record<string, string> = { "①": "01", "②": "02", "③": "03", "④": "04", "⑤": "05" };
const SH = "0 2px 14px rgba(0,0,0,0.9), 0 0 3px rgba(0,0,0,0.5)";
export const Pill: React.FC<{ text: string; size?: number; kind?: "dark" | "key" | "dim" | "yellow" | "red"; prefix?: string; style?: React.CSSProperties }> = ({
  text, size = 54, kind = "dark", prefix, style,
}) => {
  const s = size * 1.12;   // 宋体字面比黑体小，放大一点
  const fg = { dark: "#F2F2F4", key: "#FFFFFF", dim: "#A6A6AE", yellow: "#FFFFFF", red: "#FF6A6A" }[kind];
  const num = prefix ? NUM[prefix] ?? prefix : null;
  return (
    <div style={{ position: "relative", display: "inline-block", textAlign: "center", whiteSpace: "nowrap", ...style }}>
      {num ? <div style={{ fontFamily: F.key, fontSize: s * 0.36, letterSpacing: "0.3em", paddingLeft: "0.3em", color: C.yel, textShadow: SH, marginBottom: s * 0.06 }}>{num}</div> : null}
      <span style={{ position: "relative", fontFamily: F.key, fontSize: s, lineHeight: 1.15, color: fg, letterSpacing: "0.04em", textShadow: SH }}>
        {text}
      </span>
    </div>
  );
};

/** 从 at 秒开始 0→1 的划线进度 */
export const useProg = (at: number, dur = 0.35) => {
  const f = useCurrentFrame();
  return interpolate(f, [at * FPS, (at + dur) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
};

/* ---------------- 真图卡 ---------------- */
export const Card: React.FC<{ src: string; w: number; caption?: string; dimmed?: number }> = ({ src, w, caption, dimmed = 0 }) => (
  <div style={{ background: "#fff", padding: 10, paddingBottom: caption ? 6 : 10, boxShadow: "0 18px 40px rgba(0,0,0,0.55)", position: "relative" }}>
    <Img src={staticFile(src)} style={{ width: w, display: "block", filter: dimmed ? `grayscale(${dimmed}) brightness(${1 - dimmed * 0.5})` : undefined }} />
    {caption ? <div style={{ fontFamily: F.sans, fontWeight: 700, fontSize: 30, color: "#1a1a1a", textAlign: "center", padding: "8px 0 4px" }}>{caption}</div> : null}
  </div>
);

/* ---------------- 盖章 ---------------- */
export const Stamp: React.FC<{ text: string; at: number; color?: string; size?: number; rot?: number }> = ({ text, at, color = C.red, size = 84, rot = -9 }) => {
  const f = useCurrentFrame();
  const k = spring({ frame: f - at * FPS, fps: FPS, config: { damping: 11, stiffness: 260, mass: 0.6 } });
  const sc = 2.3 - 1.3 * k;
  return (
    <div style={{
      transform: `rotate(${rot}deg) scale(${sc})`, opacity: Math.min(1, k * 2.5),
      border: `8px solid ${color}`, color, fontFamily: F.sans, fontWeight: 900, fontSize: size,
      padding: `${size * 0.12}px ${size * 0.36}px`, letterSpacing: "0.06em", whiteSpace: "nowrap",
      textShadow: "0 4px 18px rgba(0,0,0,0.5)", boxShadow: "0 4px 18px rgba(0,0,0,0.35)", background: "rgba(10,10,12,0.25)",
    }}>{text}</div>
  );
};

/* ---------------- 小人 ---------------- */
export const Person: React.FC<{ size?: number; color?: string }> = ({ size = 96, color = "#ECECF0" }) => (
  <svg width={size * 0.9} height={size} viewBox="0 0 90 100" style={{ filter: "drop-shadow(0 6px 10px rgba(0,0,0,0.55))" }}>
    <circle cx="45" cy="21" r="20" fill={color} />
    <path d="M8 100 C8 62 22 48 45 48 C68 48 82 62 82 100 Z" fill={color} />
  </svg>
);

/** 一排小人逐个弹出；leaveAt 后依次往右走掉 */
export const People: React.FC<{ n: number; at: number; size?: number; gap?: number; leaveAt?: number; colors?: (string | undefined)[]; bubbleAt?: number }> = ({
  n, at, size = 110, gap = 18, leaveAt, colors, bubbleAt,
}) => {
  const f = useCurrentFrame();
  return (
    <div style={{ display: "flex", gap }}>
      {Array.from({ length: n }).map((_, i) => {
        const k = spring({ frame: f - (at + i * 0.07) * FPS, fps: FPS, config: { damping: 12, stiffness: 200 } });
        const lv = leaveAt ? interpolate(f, [(leaveAt + (n - 1 - i) * 0.08) * FPS, (leaveAt + 0.7 + (n - 1 - i) * 0.08) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.in(Easing.quad) }) : 0;
        const bk = bubbleAt ? spring({ frame: f - (bubbleAt + i * 0.1) * FPS, fps: FPS, config: { damping: 10, stiffness: 220 } }) : 0;
        const walk = lv > 0 ? Math.abs(Math.sin(lv * 18)) * -10 : 0;
        return (
          <div key={i} style={{ position: "relative", transform: `translate(${lv * 900}px, ${(1 - k) * 60 + walk}px) scale(${0.5 + 0.5 * k})`, opacity: Math.min(1, k * 2) * (1 - lv * 0.9) }}>
            {bubbleAt ? (
              <div style={{ position: "absolute", left: "50%", bottom: size + 8, transform: `translateX(-50%) scale(${bk})`, background: "#fff", color: "#111", borderRadius: 18, padding: "4px 14px", fontFamily: F.sans, fontWeight: 800, fontSize: 30, whiteSpace: "nowrap" }}>
                {["巴拉", "叭叭", "吧啦", "巴拉", "叭叭", "吧啦"][i % 6]}
              </div>
            ) : null}
            <Person size={size} color={colors?.[i] ?? "#ECECF0"} />
          </div>
        );
      })}
    </div>
  );
};

/* ---------------- 重点字 ---------------- */
export const KeyWord: React.FC<{ from: number; to: number; zh: string; en?: string; y?: number; size?: number }> = ({ from, to, zh, en, y = 420, size = 128 }) => {
  const f = useCurrentFrame();
  if (f < from * FPS - 1 || f > to * FPS + 1) return <Sfx at={from} name="boom" />;
  const out = interpolate(f, [to * FPS - 8, to * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const chars = Array.from(zh);
  return (
    <>
      <Sfx at={from} name="boom" />
      <div style={{ position: "absolute", left: 0, right: 0, top: y, transform: "translateY(-50%)", textAlign: "center", opacity: 1 - out, filter: out ? `blur(${out * 10}px)` : undefined }}>
        <div style={{ display: "inline-block", position: "relative", filter: "drop-shadow(0 6px 18px rgba(0,0,0,0.75))" }}>
          {chars.map((c, i) => {
            const k = spring({ frame: f - (from + i * 0.045) * FPS, fps: FPS, config: { damping: 14, stiffness: 190 } });
            return (
              <span key={i} style={{
                display: "inline-block", fontFamily: F.key, fontSize: size, lineHeight: 1.1,
                background: "linear-gradient(180deg,#FFFFFF 0%,#FFF3B7 100%)", WebkitBackgroundClip: "text", color: "transparent",
                transform: `translateY(${(1 - k) * 40}px) scale(${1 + (1 - k) * 0.4})`, opacity: Math.min(1, k * 2), filter: `blur(${(1 - Math.min(1, k * 1.3)) * 12}px)`,
              }}>{c}</span>
            );
          })}
          {en ? (
            <div style={{ position: "absolute", right: -size * 0.3, bottom: -size * 0.42, fontFamily: F.en, fontSize: size * 0.5, color: C.yel, opacity: interpolate(f, [(from + 0.25) * FPS, (from + 0.5) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }), whiteSpace: "nowrap" }}>{en.toLowerCase()}</div>
          ) : null}
        </div>
      </div>
    </>
  );
};

/* ---------------- 画线（SVG 路径描出来） ---------------- */
export const bez = (x0: number, y0: number, x1: number, y1: number) => `M ${x0} ${y0} C ${x0 + (x1 - x0) * 0.45} ${y0}, ${x1 - (x1 - x0) * 0.45} ${y1}, ${x1} ${y1}`;
export const bezAt = (x0: number, y0: number, x1: number, y1: number, t: number) => {
  const p = [[x0, y0], [x0 + (x1 - x0) * 0.45, y0], [x1 - (x1 - x0) * 0.45, y1], [x1, y1]];
  const u = 1 - t;
  const c = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
  return [c.reduce((s, ci, i) => s + ci * p[i][0], 0), c.reduce((s, ci, i) => s + ci * p[i][1], 0)];
};

/* ---------------- 底层：A-roll、黑透、顶部托底、预览字幕和标题 ---------------- */
export const ARoll: React.FC<{ src: string }> = ({ src }) => (
  <AbsoluteFill>
    <Video src={staticFile(src)} objectFit="cover" style={{ width: "100%", height: "100%" }} />
  </AbsoluteFill>
);

/* 黑透：top 放在 A-roll 上面；bottom 要放在抠像人物层之上（否则人物层出现时把底部黑透盖掉，一闪一闪） */
export const Scrim: React.FC<{ part?: "top" | "bottom" | "both" }> = ({ part = "both" }) => (
  <AbsoluteFill style={{ pointerEvents: "none" }}>
    {part !== "bottom" ? <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 300, background: "linear-gradient(180deg,rgba(0,0,0,0.75),rgba(0,0,0,0))" }} /> : null}
    {part !== "top" ? <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 560, background: "linear-gradient(0deg,rgba(0,0,0,0.8),rgba(0,0,0,0))" }} /> : null}
  </AbsoluteFill>
);

/** 包装出现时顶部压暗托底（墙面偏亮） */
export const Shade: React.FC<{ wins: [number, number][] }> = ({ wins }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  let a = 0;
  for (const [s, e] of wins) {
    a = Math.max(a, interpolate(t, [s - 0.2, s + 0.15, e, e + 0.35], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));
  }
  return <AbsoluteFill style={{ background: "linear-gradient(180deg,rgba(0,0,0,0.62) 0%,rgba(0,0,0,0.35) 45%,rgba(0,0,0,0) 100%)", height: 900, opacity: a }} />;
};

const units = (text: string) => Array.from(text).reduce((sum, c) => sum + (c.charCodeAt(0) < 128 ? 0.55 : 1), 0);

/** 字幕：照剪映个人预设量出来的样子（1103 成片实测）——思源黑体中粗 60px 白字、右下黑阴影、30% 黑直角底框，
 *  底框上沿 y=1445、左右留 28px；下面加一行小号英文（11-06 用户要双语，英文小一点）。 */
export const Subtitles: React.FC<{ subs: Subs }> = ({ subs }) => {
  const t = useCurrentFrame() / FPS;
  const s = subs.find(([a, b]) => t >= a && t < b);
  if (!s) return null;
  const sh = "3.5px 3.5px 2px rgba(0,0,0,0.9)";
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: 1445, display: "flex", justifyContent: "center" }}>
      <div style={{ background: "rgba(0,0,0,0.3)", padding: "20px 28px 22px", textAlign: "center", maxWidth: 1020 }}>
        <div style={{ fontFamily: "SubCN", fontWeight: 500, fontSize: Math.min(60, 960 / Math.max(1, units(s[2]))), lineHeight: 1.05, color: "#fff", textShadow: sh, WebkitTextStroke: "0.8px #fff", whiteSpace: "nowrap" }}>{s[2]}</div>
        {s[3] ? <div style={{ fontFamily: "SubCN", fontWeight: 500, fontSize: Math.min(32, 1800 / Math.max(1, s[3].length)), lineHeight: 1.2, marginTop: 8, whiteSpace: "nowrap", color: "#E6E6EA", textShadow: sh, letterSpacing: "0.01em" }}>{s[3]}</div> : null}
      </div>
    </div>
  );
};

export const Title: React.FC<{ l1: string; l2: string; en: string; end?: number; top?: number }> = ({ l1, l2, en, end = 7.5, top = 250 }) => {
  const f = useCurrentFrame();
  if (!l1?.trim() || !en?.trim() || !Number.isFinite(end) || end <= 0) throw new Error("请填写本片中文标题、英文手写短语和有效退场时间");
  if (f > end * FPS) return null;
  const enter = f / Math.min(1, end / 2);
  const k1 = Math.min(1, spring({ frame: enter - 3, fps: FPS, config: { damping: 16 } }));
  const k2 = Math.min(1, spring({ frame: enter - 21, fps: FPS, config: { damping: 16 } }));
  const out = interpolate(f, [end * FPS - Math.min(8, end * FPS * .2), end * FPS], [1, 0], { extrapolateLeft: "clamp" });
  const size = Math.min(150, 980 / Math.max(1, units(l1), units(l2)));
  const st: React.CSSProperties = { fontFamily: F.key, fontSize: size, lineHeight: 1.12, textAlign: "center", whiteSpace: "nowrap", filter: "drop-shadow(0 6px 14px rgba(0,0,0,0.7))" };
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top, opacity: out }}>
      <div style={{ ...st, color: "#fff", opacity: k1, filter: `blur(${(1 - k1) * 10}px) drop-shadow(0 6px 14px rgba(0,0,0,0.7))` }}>{l1}</div>
      {l2 && <div style={{ ...st, background: "linear-gradient(180deg,#fff,#FFF3B7)", WebkitBackgroundClip: "text", color: "transparent", opacity: k2, marginTop: 10 }}>{l2}</div>}
      <div style={{ fontFamily: F.en, fontSize: 84, color: C.yel, textAlign: "right", paddingRight: 150, marginTop: -26, opacity: k2, whiteSpace: "nowrap" }}>{en.trim().toLowerCase()}</div>
    </div>
  );
};

/* ---------------- 人物在前：抠像透明视频（Vision 人像分割，_work/matte/person.sh） ----------------
 * 只在背后有大字的时间段叠上（前后各留 0.2s），其余时间直接用原画面，避免抠像边缘一直在。 */
export const PersonFront: React.FC<{ src: string; wins: [number, number][]; perWin?: boolean }> = ({ src, wins, perWin }) => {   // perWin：用 person_<id>_w<i>.webm 分段抠像（person_windows.py）
  const merged: [number, number][] = [];
  for (const [a, b] of [...wins].sort((x, y) => x[0] - y[0])) {
    const s = Math.max(0, a - 0.2), e = b + 0.2;
    if (merged.length && s <= merged[merged.length - 1][1]) merged[merged.length - 1][1] = Math.max(merged[merged.length - 1][1], e);
    else merged.push([s, e]);
  }
  return (
    <>
      {merged.map(([s, e], i) => (
        <Sequence key={s} from={Math.round(s * FPS)} durationInFrames={Math.round((e - s) * FPS)} layout="none">
          <AbsoluteFill style={{ pointerEvents: "none" }}>
            <Video src={staticFile(perWin ? src.replace(/\.webm$/, `_w${i}.webm`) : src)} trimBefore={perWin ? 0 : Math.round(s * FPS)} muted objectFit="cover" style={{ width: "100%", height: "100%" }} />
          </AbsoluteFill>
        </Sequence>
      ))}
    </>
  );
};

/** 人物背后的大字：放在 A-roll 之上、PersonFront 之下，头部会挡住一部分。
 *  dimAt 之后变灰下沉（比如「忠诚」价值掉没了）。y 由 scripts/behind_place.py 按抠像实测头顶算好。 */
export const Behind: React.FC<{ from: number; to: number; zh: string; en?: string; y?: number; size?: number; dimAt?: number }> = ({
  from, to, zh, en, y = 800, size = 230, dimAt,
}) => {
  const f = useCurrentFrame();
  if (f < from * FPS - 1 || f > to * FPS + 1) return <Sfx at={from} name="boom" />;
  const out = interpolate(f, [to * FPS - 9, to * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const dim = dimAt ? interpolate(f, [dimAt * FPS, (dimAt + 0.6) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) : 0;
  const chars = Array.from(zh);
  const fs = Math.min(size, 960 / Math.max(1, chars.length));
  return (
    <>
      <Sfx at={from} name="boom" />
      <div style={{ position: "absolute", left: 0, right: 0, top: y, transform: "translateY(-50%)", textAlign: "center", opacity: 1 - out, filter: out ? `blur(${out * 12}px)` : undefined }}>
        <div style={{ display: "inline-block", position: "relative" }}>
          {chars.map((c, i) => {
            const k = spring({ frame: f - (from + i * 0.05) * FPS, fps: FPS, config: { damping: 15, stiffness: 160 } });
            return (
              <span key={i} style={{
                display: "inline-block", fontFamily: F.key, fontSize: fs, lineHeight: 1, letterSpacing: "0.02em",
                color: `rgb(${255 - dim * 120},${255 - dim * 118},${250 - dim * 110})`,
                textShadow: "0 8px 40px rgba(0,0,0,0.55)",
                transform: `translateY(${(1 - k) * 80 + dim * 40}px)`, opacity: Math.min(1, k * 2) * (1 - dim * 0.55), filter: `blur(${(1 - Math.min(1, k * 1.3)) * 16}px)`,
              }}>{c}</span>
            );
          })}
          {en ? <div style={{ position: "absolute", right: -fs * 0.12, top: -fs * 0.16, fontFamily: F.en, fontSize: fs * 0.36, color: C.yel, whiteSpace: "nowrap", opacity: interpolate(f, [(from + 0.3) * FPS, (from + 0.6) * FPS], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) }}>{en.toLowerCase()}</div> : null}
        </div>
      </div>
    </>
  );
};
