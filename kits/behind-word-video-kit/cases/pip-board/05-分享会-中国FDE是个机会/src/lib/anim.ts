import { Easing } from "remotion";

export const FPS = 30;

export const E = {
  out: Easing.bezier(0.16, 1, 0.3, 1),
  inOut: Easing.bezier(0.65, 0, 0.35, 1),
  // AE 常见「强刹车」上浮:出点 influence≈72
  brake: Easing.bezier(0.22, 0.9, 0.28, 1),
  back: Easing.bezier(0.34, 1.45, 0.64, 1),
  in: Easing.bezier(0.55, 0, 0.9, 0.4),
  linear: (x: number) => x,
};

export const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
export const lerp = (a: number, b: number, p: number) => a + (b - a) * p;

/** 0→1 between seconds a..b */
export const ramp = (T: number, a: number, b: number, ease: (x: number) => number = E.out) =>
  ease(clamp01((T - a) / Math.max(1e-6, b - a)));

/** piecewise keyframes: [[t, v], ...] (seconds). Holds before first / after last. */
export const kf = (T: number, keys: [number, number][], ease: (x: number) => number = E.inOut) => {
  if (T <= keys[0][0]) return keys[0][1];
  for (let i = 0; i < keys.length - 1; i++) {
    const [t0, v0] = keys[i];
    const [t1, v1] = keys[i + 1];
    if (T <= t1) return lerp(v0, v1, ease(clamp01((T - t0) / Math.max(1e-6, t1 - t0))));
  }
  return keys[keys.length - 1][1];
};

/** multi-dim keyframes */
export const kfv = (T: number, keys: [number, number[]][], ease: (x: number) => number = E.inOut) => {
  const n = keys[0][1].length;
  const out: number[] = [];
  for (let d = 0; d < n; d++) out.push(kf(T, keys.map(([t, v]) => [t, v[d]] as [number, number]), ease));
  return out;
};

/** in/out envelope: 0 before a, 1 during, 0 after b */
export const env = (T: number, a: number, b: number, inDur = 0.5, outDur = 0.35) =>
  ramp(T, a, a + inDur) * (1 - ramp(T, b - outDur, b, E.inOut));

/** deterministic hash noise */
export const hash = (n: number) => {
  const s = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return s - Math.floor(s);
};

/** smooth value noise in [-1, 1] */
export const noise1 = (x: number, seed = 0) => {
  const i = Math.floor(x);
  const f = x - i;
  const u = f * f * (3 - 2 * f);
  return lerp(hash(i + seed * 57.3), hash(i + 1 + seed * 57.3), u) * 2 - 1;
};
