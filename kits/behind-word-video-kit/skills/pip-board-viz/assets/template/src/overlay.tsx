import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import SUBTITLES from "../_work/subtitles.json";
import TITLE from "./title.json";

type Subtitle = { start: number; end: number; zh: string; en: string };
type TitleSpec = { l1: string; l2: string; en: string; end?: number; top?: number };

const units = (text: string) => Array.from(text).reduce((sum, c) => sum + (c.charCodeAt(0) < 128 ? 0.55 : 1), 0);

/** 上下黑透：顶部 300px、底部 560px，全程。 */
export const Scrim: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: "none" }}>
    <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 300, background: "linear-gradient(180deg,rgba(0,0,0,0.75),rgba(0,0,0,0))" }} />
    <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 560, background: "linear-gradient(0deg,rgba(0,0,0,0.8),rgba(0,0,0,0))" }} />
  </AbsoluteFill>
);

/** 去句读，保留 3.5、3:20、1,000、GitHub.com 等内部符号。与 gate.subtitle_english 一致。 */
const subtitleEnglish = (text: string) =>
  text.replace(/(?<![A-Za-z0-9])[.']|[.'](?![A-Za-z0-9])|(?<!\d)[,:]|[,:](?!\d)|[?!;"“”…，。？！：；]/g, "").replace(/\s+/g, " ").trim();

/** 字幕：思源黑体约 60px，白字，右下黑阴影，30% 黑底框；英文 32px。 */
export const Subtitles: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const s = (SUBTITLES as Subtitle[]).find((x) => t >= x.start && t < x.end);
  if (!s) return null;
  const en = subtitleEnglish(s.en);
  const shadow = "3.5px 3.5px 2px rgba(0,0,0,0.9)";
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: 1445, display: "flex", justifyContent: "center" }}>
      <div style={{ background: "rgba(0,0,0,0.3)", padding: "20px 28px 22px", textAlign: "center", maxWidth: 1020 }}>
        <div style={{ fontFamily: "SubCN", fontSize: Math.min(60, 960 / Math.max(1, units(s.zh))), lineHeight: 1.2, whiteSpace: "nowrap", color: "#fff", textShadow: shadow }}>{s.zh}</div>
        {en ? (
          <div style={{ fontFamily: "SubCN", fontSize: Math.min(32, 1800 / Math.max(1, en.length)), lineHeight: 1.2, marginTop: 8, whiteSpace: "nowrap", color: "#E6E6E6", textShadow: shadow }}>{en}</div>
        ) : null}
      </div>
    </div>
  );
};

/** 片头：猴尊宋体，可分行，第二行白到淡黄渐变，Cherolina 小写英文，默认 7.5 秒。 */
export const OpeningTitle: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { l1, l2, en, end = 7.5, top = 250 } = TITLE as TitleSpec;
  if (!l1?.trim() || !en?.trim() || !Number.isFinite(end) || end <= 0) throw new Error("请填写本片中文标题、英文手写短语和有效退场时间");
  if (frame > end * fps) return null;
  const enter = frame / Math.min(1, end / 2);
  const k1 = Math.min(1, spring({ frame: enter - 3, fps, config: { damping: 16 } }));
  const k2 = Math.min(1, spring({ frame: enter - 21, fps, config: { damping: 16 } }));
  const out = interpolate(frame, [end * fps - Math.min(8, end * fps * .2), end * fps], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const size = Math.min(150, 980 / Math.max(1, units(l1), units(l2)));
  const base: React.CSSProperties = { fontFamily: "HouZun", fontSize: size, lineHeight: 1.12, textAlign: "center", whiteSpace: "nowrap" };
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top, opacity: out }}>
      <div style={{ ...base, color: "#fff", opacity: k1, filter: `blur(${(1 - k1) * 10}px) drop-shadow(0 6px 14px rgba(0,0,0,0.7))` }}>{l1}</div>
      {l2 && <div style={{ ...base, background: "linear-gradient(180deg,#fff,#FFF3B7)", WebkitBackgroundClip: "text", color: "transparent", opacity: k2, marginTop: 10 }}>{l2}</div>}
      <div style={{ fontFamily: "Cherolina", fontSize: 84, color: "#FFEC8A", textAlign: "right", paddingRight: 150, marginTop: -26, opacity: k2, whiteSpace: "nowrap" }}>{en.trim().toLowerCase()}</div>
    </div>
  );
};

export const Overlay: React.FC = () => (
  <>
    <Scrim />
    <OpeningTitle />
    <Subtitles />
  </>
);
