export const C = {
  bg: "#0A0A0B",
  bg2: "#111113",
  panel: "#141416",
  panel2: "#1B1B1E",
  line: "rgba(255,255,255,0.10)",
  line2: "rgba(255,255,255,0.18)",
  text: "#EDEDED",
  sub: "#9C9C9F",
  dim: "#5E5E62",
  accent: "#FFEC8A",
  accentSoft: "rgba(255,236,138,0.14)",
  accentGlow: "rgba(255,236,138,0.45)",
};

export const F = {
  key: "HouZun",
  sans: '"PingFang SC", "Helvetica Neue", Helvetica, Arial, sans-serif',
  en: "Cherolina",
  mono: '"SF Mono", Menlo, Monaco, monospace',
};

/** 重点字渐变 #FFFFFF → #FFF3B7(竖向,逐字拆分时每字一致) */
export const keyGradient: React.CSSProperties = {
  backgroundImage: "linear-gradient(180deg, #FFFFFF 18%, #FFF3B7 92%)",
  WebkitBackgroundClip: "text",
  backgroundClip: "text",
  color: "transparent",
  WebkitTextFillColor: "transparent",
};

export const W = 1080;
export const H = 1920;
