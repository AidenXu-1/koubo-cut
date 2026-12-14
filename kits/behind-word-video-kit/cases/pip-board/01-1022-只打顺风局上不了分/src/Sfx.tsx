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
  [3.9, "pop"],
  [5.2, "pop"],
  [6.4, "pop"],
  [8.9, "shutter"],
  [9.5, "pop"],
  [12.9, "pop"],
  [14.9, "pop"],
  [16.6, "pop"],
  [20.9, "boom", { gain: 0.18 }],
  [23.9, "pop"],
  [24.7, "pop"],
  [25.0, "click"],
  [28.6, "pop"],
  [29.8, "pop"],
  [31.1, "whoosh1"],
  [32.5, "pop"],
  [35.3, "boom", { gain: 0.16 }],
  [38.7, "click"],
  [44.2, "rise"],
  [45.0, "pop"],
  [46.8, "pop"],
  [49.7, "click"],
  [50.75, "click"],
  [51.5, "click"],
  [52.5, "click"],
  [53.7, "click"],
  [57.2, "boom", { gain: 0.14 }],
  [59.5, "boom", { gain: 0.18 }],
  [62.5, "shutter"],
  [65.1, "pop"],
  [66.3, "shutter"],
  [70.3, "shutter"],
  [73.2, "pop"],
  [74.3, "pop"],
  [75.4, "pop"],
  [78.1, "pop"],
  [79.3, "slide"],
  [79.95, "boom", { gain: 0.16 }],
  [83.1, "boom", { gain: 0.18 }],
  [88.5, "pop"],
  [89.25, "pop"],
  [89.95, "pop"],
  [90.9, "pop"],
  [92.7, "pop"],
  [93.85, "pop"],
  [94.95, "pop"],
  [96.0, "boom", { gain: 0.18 }],
  [101.25, "pop"],
  [102.05, "pop"],
  [103.2, "boom", { gain: 0.22 }],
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
