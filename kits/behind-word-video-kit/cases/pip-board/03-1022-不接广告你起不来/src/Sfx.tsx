import React from "react";
import { Sequence, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { AROLL_TRACK, ModeName } from "./ARoll";

/**
 * 音效轨。素材在 public/sfx。
 * 每个音效:clip = 用文件里哪一段(有些文件里是 3-4 声连在一起,只取第一声),
 * lead = 提前多少秒起播,让「峰值」落在画面事件上(whoosh 类要提前)。
 */
type Clip = { file: string; from: number; to: number; lead: number; gain: number };

const S: Record<string, Clip> = {
  whoosh: { file: "whoosh.wav", from: 0, to: 1.0, lead: 0.55, gain: 0.46 },
  whoosh1: { file: "whoosh1.wav", from: 0, to: 0.8, lead: 0.35, gain: 0.42 },
  hu: { file: "hu.wav", from: 0, to: 0.85, lead: 0.3, gain: 0.45 },
  blow: { file: "blow.wav", from: 0, to: 0.55, lead: 0.2, gain: 0.4 },
  trans: { file: "trans.wav", from: 0, to: 0.5, lead: 0.15, gain: 0.3 },
  pan: { file: "pan.wav", from: 0, to: 0.62, lead: 0.1, gain: 0.14 },
  zoom: { file: "zoom.wav", from: 0, to: 0.7, lead: 0.1, gain: 0.1 },
  boom: { file: "boom.wav", from: 0, to: 2.2, lead: 0.02, gain: 0.42 },
  pos1: { file: "pos1.wav", from: 0, to: 0.9, lead: 0.02, gain: 0.28 },
  pos2: { file: "pos2.wav", from: 0, to: 1.1, lead: 0.02, gain: 0.28 },
  pos3: { file: "pos3.wav", from: 0, to: 1.4, lead: 0.02, gain: 0.26 },
  pop: { file: "pop.wav", from: 0, to: 0.38, lead: 0.0, gain: 0.2 },
  click: { file: "click.wav", from: 0, to: 0.23, lead: 0.0, gain: 0.24 },
  beep: { file: "beep.wav", from: 0, to: 0.31, lead: 0.0, gain: 0.24 },
  slide: { file: "slide.wav", from: 0, to: 0.48, lead: 0.0, gain: 0.24 },
  shutter: { file: "shutter.wav", from: 0, to: 0.33, lead: 0.0, gain: 0.3 },
  shutterHard: { file: "shutter_hard.wav", from: 0, to: 0.6, lead: 0.0, gain: 0.17 },
  shutterRetro: { file: "shutter_retro.wav", from: 0, to: 1.0, lead: 0.05, gain: 0.3 },
  type1: { file: "type1.wav", from: 0, to: 4.4, lead: 0.0, gain: 0.14 },
  type2: { file: "type2.wav", from: 0, to: 7.2, lead: 0.0, gain: 0.13 },
  chalk: { file: "chalk.wav", from: 0, to: 0.5, lead: 0.02, gain: 0.24 },
  rise: { file: "rise.wav", from: 0, to: 0.8, lead: 0.0, gain: 0.3 },
  cash: { file: "cash.wav", from: 0, to: 1.1, lead: 0.0, gain: 0.3 },
  page: { file: "page.wav", from: 0, to: 0.41, lead: 0.05, gain: 0.3 },
  page1: { file: "page1.wav", from: 0, to: 0.42, lead: 0.02, gain: 0.4 },
  pages: { file: "pages.wav", from: 0, to: 0.8, lead: 0.02, gain: 0.3 },
  gear: { file: "gear.wav", from: 0, to: 0.45, lead: 0.0, gain: 0.22 },
  gearlock: { file: "gearlock.wav", from: 0, to: 1.07, lead: 0.02, gain: 0.26 },
};

type Cue = [number, keyof typeof S] | [number, keyof typeof S, { gain?: number; dur?: number }];

/** A-roll 形态切换 → 自动配过渡气流声(按形态选轻重) */
const modeCuesFor = (track: [number, ModeName][]): Cue[] => {
  const out: Cue[] = [];
  for (let i = 1; i < track.length; i++) {
    const [t, m] = track[i];
    const prev = track[i - 1][1];
    const mid = t + 0.08;
    if (m === "PIP" || prev === "PIP") out.push([mid, "blow"]);
    else if (m.startsWith("SIDE") || prev.startsWith("SIDE") || m === "FULL") out.push([mid, "hu"]);
    else out.push([mid, i % 2 ? "whoosh" : "whoosh1"]);
  }
  return out;
};


/**
 * 音效卡点表:一行一个 [秒, 音效名, {gain?, dur?}]。
 * 秒 = 画面事件发生的时刻(和 scenes 里 Pop/Chip/spot 的 at 一致),lead 会自动把峰值对上。
 * A-roll 形态切换的气流声由 modeCuesFor 自动生成,这里不用写。下面只是示例。
 */
const CUES: Cue[] = [
  // [秒, 音效名, {gain?, dur?}]:图/卡片出现 shutter·pop,连线 chalk,数字 rise·cash,重点字 boom(0.16–0.22)
  [0.9, "shutter"],
  [2.15, "pop"],
  [2.7, "boom", { gain: 0.18 }],
  [6.2, "pop"],
  [7.6, "pop"],
  [11.6, "shutter"],
  [13.3, "pop"],
  [14.3, "slide"],
  [15.5, "pop"],
  [18.45, "boom", { gain: 0.18 }],
  [23.7, "chalk"],
  [24.4, "chalk"],
  [26.4, "rise"],
  [27.4, "click"],
  [28.4, "chalk"],
  [30.6, "pos2"],
  [34.4, "pop"],
  [38.0, "pop"],
  [39.4, "cash"],
  [40.9, "slide"],
  [41.6, "shutter"],
  [44.4, "pop"],
  [46.2, "slide"],
  [47.3, "boom", { gain: 0.18 }],
  [51.9, "pop"],
  [55.75, "boom", { gain: 0.2 }],
];

const FPS = 30;

export type SfxCue = Cue;

/** extra:开头变体等额外卡点;dropBefore:丢掉这个时间之前的基础卡点(给开头变体让位) */
export const Sfx: React.FC<{ track?: [number, ModeName][]; extra?: Cue[]; dropBefore?: number }> = ({ track = AROLL_TRACK, extra = [], dropBefore = 0 }) => {
  const all = [...modeCuesFor(track), ...CUES.filter((c) => c[0] >= dropBefore), ...extra];
  return (
  <>
    {all.map((c, i) => {
      const [t, key, opt] = c as [number, keyof typeof S, { gain?: number; dur?: number } | undefined];
      const clip = S[key];
      const len = opt?.dur ?? clip.to - clip.from;
      const gain = opt?.gain ?? clip.gain;
      const start = Math.max(0, Math.round((t - clip.lead) * FPS));
      const frames = Math.max(2, Math.round(len * FPS));
      const fadeF = Math.min(6, frames / 3);
      return (
        <Sequence key={i} from={start} durationInFrames={frames} layout="none" name={`sfx ${key} @${t}`}>
          <Audio
            src={staticFile(`sfx/${clip.file}`)}
            trimBefore={Math.round(clip.from * FPS)}
            trimAfter={Math.round((clip.from + len) * FPS) + 1}
            volume={(f) => gain * Math.min(1, (frames - f) / fadeF)}
          />
        </Sequence>
      );
    })}
  </>
  );
};
