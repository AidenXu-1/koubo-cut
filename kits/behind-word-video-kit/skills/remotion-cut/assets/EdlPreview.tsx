import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Video } from "@remotion/media";
import { EDL, EDL_SUBS } from "./edl_preview";

const Subs: React.FC = () => {
  const t = useCurrentFrame() / EDL.fps;
  const line = EDL_SUBS.find(([a, b]) => t >= a && t < b);
  if (!line) return null;
  return (
    <div style={{ position: "absolute", left: 0, right: 0, top: 1445, display: "flex", justifyContent: "center" }}>
      <div style={{ background: "rgba(0,0,0,0.3)", padding: "20px 28px 22px", color: "#fff", fontFamily: "PingFang SC, Hiragino Sans GB, sans-serif", fontWeight: 500, fontSize: 60, lineHeight: 1.2, whiteSpace: "nowrap", textShadow: "3.5px 3.5px 2px rgba(0,0,0,0.9)" }}>
        {line[2]}
      </div>
    </div>
  );
};

const Markers: React.FC = () => {
  const f = useCurrentFrame();
  const i = EDL.segs.findIndex((s) => f >= s.at && f < s.at + s.to - s.from);
  const s = EDL.segs[Math.max(0, i)];
  const sourceFrame = s.from + f - s.at;
  const justCut = i > 0 && f - s.at < 8;
  return (
    <>
      <div style={{ position: "absolute", left: 28, top: 28, padding: "10px 16px", background: justCut ? "#FFEC8A" : "rgba(0,0,0,0.62)", color: justCut ? "#000" : "#fff", font: "600 34px Menlo, monospace" }}>
        源 {(sourceFrame / EDL.fps).toFixed(2)}s · 段 {i + 1}/{EDL.segs.length}
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 12, background: "rgba(255,255,255,0.18)" }}>
        {EDL.segs.slice(1).map((x) => (
          <div key={x.at} style={{ position: "absolute", left: `${(x.at / EDL.frames) * 100}%`, width: 3, top: 0, bottom: 0, background: "#FFEC8A" }} />
        ))}
        <div style={{ position: "absolute", left: `${(f / EDL.frames) * 100}%`, width: 5, top: -8, bottom: 0, background: "#fff" }} />
      </div>
    </>
  );
};

export const EdlPreview: React.FC<{ showMarkers?: boolean }> = ({ showMarkers = true }) => (
  <AbsoluteFill style={{ background: "#000" }}>
    {EDL.segs.map((s) => (
      <Sequence key={s.at} from={s.at} durationInFrames={s.to - s.from} premountFor={20}>
        <Video src={staticFile("cut_source.mp4")} trimBefore={s.from} muted objectFit="cover" style={{ width: "100%", height: "100%" }} />
      </Sequence>
    ))}
    <Audio src={staticFile(EDL.audio)} />
    <Subs />
    {showMarkers ? <Markers /> : null}
  </AbsoluteFill>
);
