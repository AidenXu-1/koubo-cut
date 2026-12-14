import React from "react";
import { AbsoluteFill, Audio, getInputProps, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { ARoll } from "./ARoll";
import { Sfx } from "./Sfx";
import { Overlay } from "./overlay";
import { BaseBG, Grain, TCtx } from "./kit";
import { AROLL_FILE } from "./config";
import { Example } from "./scenes/Example";

/**
 * 图层顺序:底色 → A-roll(全屏/虚化底)→ B-roll → A-roll 圆窗(盖在 B-roll 上)→ 音效 → 颗粒暗角。
 * 人声单独一条 Audio(视频层全部静音,形态切换不会断声)。
 * 字幕、黑透和开头标题在 overlay.tsx。
 */
export const Main: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const T = frame / fps;
  return (
    <TCtx.Provider value={T}>
      <AbsoluteFill style={{ background: "#000" }}>
        <BaseBG />
        <ARoll T={T} />
        <Example />
        <ARoll T={T} layer="over" />
        <Overlay />
        {/* --props='{"sfxOnly":true}' 时只导音效 */}
        {!getInputProps().sfxOnly && <Audio src={staticFile(AROLL_FILE)} />}
        <Sfx />
        <Grain frame={frame} />
      </AbsoluteFill>
    </TCtx.Provider>
  );
};
