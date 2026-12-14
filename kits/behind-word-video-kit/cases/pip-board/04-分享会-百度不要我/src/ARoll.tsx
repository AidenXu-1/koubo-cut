import React from "react";
import { AbsoluteFill, staticFile } from "remotion";
import { Video } from "@remotion/media";
import { E, clamp01, lerp, noise1 } from "./lib/anim";
import { W, H } from "./lib/theme";
import { AROLL_FILE, FACE_X, FACE_Y } from "./config";
import TRACK from "./faceTrack.json";

/**
 * 人脸轨迹(scripts/face_track.py 用 macOS Vision 逐帧检测、锁定主讲人、平滑):录制时人会晃,
 * 圆窗按轨迹取景 → 脸始终在圆窗正中;脸高按中位数归一(人往前凑/往后靠时圆窗里大小不变)。
 * 只在窗口化时生效(按 frame 权重混合),全屏形态仍用固定 FACE_X/FACE_Y,保留自然的手持感。
 */
const TR = TRACK as { fps: number; x: number[]; y: number[]; h: number[] };
const REF_H = [...TR.h].sort((a, b) => a - b)[Math.floor(TR.h.length / 2)];
const faceAt = (T: number) => {
  const f = Math.max(0, Math.min(TR.x.length - 1.001, T * TR.fps));
  const i = Math.floor(f);
  const p = f - i;
  return { x: lerp(TR.x[i], TR.x[i + 1], p), y: lerp(TR.y[i], TR.y[i + 1], p), h: lerp(TR.h[i], TR.h[i + 1], p) };
};

/**
 * A-roll 全程一条轨道。「画面即图层」:只在几种形态之间连续补间(窗口矩形/内部取景/景深/明度),
 * 所以 A↔B 的切换永远是同一个物体在变形,不存在硬切。竖屏版:B-roll 时人缩进右上角金边圆窗。
 */
type Mode = {
  rect: [number, number, number, number]; // 窗口 x,y,w,h
  r: number; // 圆角
  z: number; // 内部视频缩放
  ax: number; // 焦点(人脸)落在窗口内的位置比例
  ay: number;
  blur: number;
  bright: number;
  sat: number;
  frame: number; // 窗口描边/投影强度
};

const FX = FACE_X; // 人脸焦点(视频像素),见 config.ts
const FY = FACE_Y;

export const MODES = {
  FULL: { rect: [0, 0, W, H], r: 0, z: 1, ax: FX / W, ay: FY / H, blur: 0, bright: 1, sat: 1, frame: 0 },
  // 退到后景:放大+强虚化+压暗 = 对焦从人移到前景 B-roll
  BACK: { rect: [0, 0, W, H], r: 0, z: 1.16, ax: FX / W, ay: FY / H, blur: 30, bright: 0.34, sat: 0.2, frame: 0 },
  // 右上金边圆窗:上方标题区在 0–500px,窗口放在它下沿,字幕(y≈1500)和标题区都让开
  PIP: { rect: [712, 520, 300, 300], r: 150, z: 0.68, ax: 0.5, ay: 0.52, blur: 0, bright: 1, sat: 1, frame: 1 },
} satisfies Record<string, Mode>;

export type ModeName = keyof typeof MODES;

/** [开始秒, 形态] —— 在该秒前 0.35s 开始变形,0.85s 完成。每个 B-roll 镜头的起点 = 一次形态切换。 */
export const AROLL_TRACK: [number, ModeName][] = [
  // 演讲场景：人全程全屏，补充素材叠在 A-roll 上
  [0, "FULL"],
];

/**
 * 全屏时的推拉(只在 FULL 形态生效,窗口化时自动淡掉)。相邻两个 key 只差 1 帧 = 跳切推近。
 * 开头运镜:1.21 → 0.4s 缓到 1.00 → 慢推到 1.10。
 */
const ZOOM: [number, number][] = [
  [0, 1.21],
  [0.4, 1.0],
  [5.67, 1.08],
  [5.7, 1.14], // 轮得着我们讲吗？当年百度都不要我
  [8.6, 1.14],
  [9.1, 1.0],
  [27.37, 1.02],
  [27.4, 1.12], // 找不到人
  [34.0, 1.12],
  [34.5, 1.0],
  [62.2, 1.0],
  [62.7, 1.1], // 展示 = 通用货币
  [65.3, 1.1],
  [65.8, 1.0],
  [141.57, 1.02],
  [141.6, 1.12], // 高投入高产出
  [152.3, 1.12],
  [152.8, 1.0],
  [183.07, 1.02],
  [183.1, 1.12], // 你是谁？
  [186.1, 1.12],
  [186.6, 1.0],
  [255.2, 1.0],
  [255.7, 1.1], // 标签 = 资源级别
  [258.9, 1.1],
  [259.4, 1.0],
  [282.07, 1.02],
  [282.1, 1.12], // 5年不停更
];
const zoomAt = (T: number) => {
  for (let i = 0; i < ZOOM.length - 1; i++) {
    const [a, va] = ZOOM[i];
    const [b, vb] = ZOOM[i + 1];
    if (T >= a && T < b) return b - a < 0.05 ? vb : lerp(va, vb, E.inOut(clamp01((T - a) / (b - a))));
  }
  return ZOOM[ZOOM.length - 1][1];
};

const PRE = 0.35;
const DUR = 0.85;

const mix = (a: Mode, b: Mode, p: number): Mode => ({
  rect: a.rect.map((v, i) => lerp(v, b.rect[i], p)) as Mode["rect"],
  r: lerp(a.r, b.r, p),
  z: lerp(a.z, b.z, p),
  ax: lerp(a.ax, b.ax, p),
  ay: lerp(a.ay, b.ay, p),
  blur: lerp(a.blur, b.blur, p),
  bright: lerp(a.bright, b.bright, p),
  sat: lerp(a.sat, b.sat, p),
  frame: lerp(a.frame, b.frame, p),
});

export const modeAt = (T: number, track: [number, ModeName][] = AROLL_TRACK): { m: Mode; name: ModeName; p: number } => {
  let cur: Mode = MODES[track[0][1]];
  let name: ModeName = track[0][1];
  let p = 1;
  for (let i = 1; i < track.length; i++) {
    const [t, n] = track[i];
    if (T < t - PRE) break;
    p = E.inOut(clamp01((T - (t - PRE)) / DUR));
    cur = mix(cur, MODES[n], p);
    name = n;
  }
  return { m: cur, name, p };
};

/** 全屏程度(0 = 窗口化/虚化,1 = 全屏清晰),给 B-roll 判断要不要让位 */
export const fullAt = (T: number) => {
  const { m } = modeAt(T);
  return (1 - m.frame) * (1 - clamp01(m.blur / 30));
};

/** layer:under = 画在 B-roll 下面(全屏/虚化时),over = 窗口化时画在 B-roll 上面(圆窗不被图盖住) */
export const ARoll: React.FC<{ T: number; track?: [number, ModeName][]; layer?: "under" | "over" }> = ({ T, track = AROLL_TRACK, layer = "under" }) => {
  const { m } = modeAt(T, track);
  const windowed = m.frame >= 0.5;
  const [x, y, w, h] = m.rect;
  const handheld = 1 - m.frame;
  const dx = noise1(T * 0.23, 1) * 7 * handheld;
  const dy = noise1(T * 0.19, 2) * 5 * handheld;
  const face = faceAt(T);
  const fx = lerp(FX, face.x, m.frame);
  const fy = lerp(FY, face.y, m.frame);
  const norm = lerp(1, Math.max(0.85, Math.min(1.2, REF_H / face.h)), m.frame);
  const zb = m.z * norm * lerp(1, zoomAt(T), handheld) * (1 + 0.01 * Math.sin(T * 0.17) * handheld);
  const vw = W * zb;
  const vh = H * zb;
  const left = w * m.ax - fx * zb + dx;
  const top = h * m.ay - fy * zb + dy;
  // 全屏时保证铺满(不露边)
  const L = Math.min(0, Math.max(w - vw, left));
  const Tp = Math.min(0, Math.max(h - vh, top));

  // 窗口化时,背后铺一层虚化压暗的同一画面(参考图那种「人在场的深色背景」)
  const bz = 1.2;
  return (
    <AbsoluteFill>
      {layer === "under" && m.frame > 0.01 && (
        <div style={{ position: "absolute", inset: 0, overflow: "hidden", opacity: m.frame }}>
          <div
            style={{
              position: "absolute",
              left: W / 2 - FX * bz,
              top: H * 0.5 - FY * bz,
              width: W * bz,
              height: H * bz,
              filter: "blur(34px) brightness(0.26) saturate(0.35)",
            }}
          >
            <Video src={staticFile(AROLL_FILE)} muted style={{ width: "100%", height: "100%" }} />
          </div>
        </div>
      )}
      {(layer === "over") === windowed && (
        <div
          style={{
            position: "absolute",
            left: x,
            top: y,
            width: w,
            height: h,
            borderRadius: m.r,
            overflow: "hidden",
            boxShadow: `0 24px 70px rgba(0,0,0,${0.7 * m.frame}), 0 0 0 4px rgba(214,190,130,${0.85 * m.frame}), 0 0 0 7px rgba(0,0,0,${0.5 * m.frame})`,
            background: "#000",
          }}
        >
          <div
            style={{
              position: "absolute",
              left: L,
              top: Tp,
              width: vw,
              height: vh,
              filter: `blur(${m.blur.toFixed(2)}px) brightness(${m.bright.toFixed(3)}) saturate(${m.sat.toFixed(3)})`,
            }}
          >
            <Video
              src={staticFile(AROLL_FILE)}
              muted
              style={{
                width: "100%",
                height: "100%",
                translate: "4.8px 8.6px"
              }}
            />
          </div>
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: m.r,
              opacity: m.frame,
              background: "linear-gradient(180deg, rgba(255,255,255,0.06), rgba(255,255,255,0) 30%)",
            }}
          />
        </div>
      )}
    </AbsoluteFill>
  );
};
