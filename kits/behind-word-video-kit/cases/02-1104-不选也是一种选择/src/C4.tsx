import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, Easing } from "remotion";
import { C4_DUR, C4_SUBS } from "./data";
import { BEHIND_C4 } from "./behind";
import { Appear, ARoll, Behind, bez, bezAt, C, Card, F, FPS, mkT, PersonFront, Scrim, Shade, Sfx, Stamp, Subtitles, Title } from "./kit";

const T = mkT(C4_SUBS, C4_DUR);

/* 文件一行：文件名打字打出来 */
const FileRow: React.FC<{ name: string; at: number }> = ({ name, at }) => {
  const f = useCurrentFrame();
  const n = Math.floor(interpolate(f, [at * FPS, (at + 0.45) * FPS], [0, name.length], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 18, width: 600, padding: "14px 22px", background: "rgba(250,250,252,0.95)", borderRadius: 14, boxShadow: "0 10px 26px rgba(0,0,0,0.45)" }}>
      <div style={{ width: 44, height: 52, background: "#3C6EDC", color: "#fff", fontFamily: F.sans, fontWeight: 900, fontSize: 30, display: "flex", alignItems: "center", justifyContent: "center", borderRadius: 4 }}>W</div>
      <div style={{ fontFamily: "Menlo, monospace", fontSize: 34, color: "#1a1a1a" }}>{name.slice(0, n)}</div>
    </div>
  );
};

/* 空白试卷：分数栏里一个闪着的问号 */
const Exam: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <div style={{ width: 420, height: 500, background: "#F8F6EE", boxShadow: "0 18px 40px rgba(0,0,0,0.55)", padding: 30, position: "relative", fontFamily: F.sans }}>
      <div style={{ fontWeight: 900, fontSize: 44, color: "#222" }}>期末试卷</div>
      <div style={{ position: "absolute", right: 26, top: 22, width: 110, height: 76, border: "4px solid #C83232", color: "#C83232", fontWeight: 900, fontSize: 52, display: "flex", alignItems: "center", justifyContent: "center", opacity: Math.floor(f / 10) % 2 ? 1 : 0.35 }}>?</div>
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} style={{ marginTop: i ? 44 : 56, display: "flex", gap: 14, alignItems: "flex-end" }}>
          <span style={{ fontSize: 26, color: "#555" }}>{i + 1}.</span>
          <div style={{ flex: 1, borderBottom: "3px solid #bbb" }} />
        </div>
      ))}
    </div>
  );
};

/* galgame：对话框 + 选项 + 光标 */
const Choice: React.FC<{ letter: string; text: string; state: "idle" | "hover" | "pick" | "wrong" }> = ({ letter, text, state }) => (
  <div style={{
    width: 820, padding: "20px 0", textAlign: "center", borderRadius: 18, fontFamily: F.sans, fontWeight: 800, fontSize: 46,
    background: state === "pick" ? "#FFFFFF" : state === "hover" ? "rgba(255,255,255,1)" : "rgba(250,250,252,0.86)",
    color: "#151515", boxShadow: state === "wrong" ? `0 0 0 8px ${C.red}, 0 10px 26px rgba(0,0,0,0.45)` : state === "pick" ? "0 0 0 6px #fff, 0 0 40px rgba(255,255,255,0.6)" : "0 10px 26px rgba(0,0,0,0.45)",
    transform: state === "hover" || state === "pick" ? "scale(1.06)" : undefined, outline: "3px solid rgba(20,20,20,0.15)", outlineOffset: -10,
  }}>{letter}　{text}</div>
);

const Gal: React.FC<{ t: Record<string, number> }> = ({ t }) => {
  const f = useCurrentFrame();
  const s = f / FPS;
  if (s < t.gal - 0.05 || s > t.chosen) return null;
  const out = interpolate(s, [t.chosen - 0.3, t.chosen], [1, 0], { extrapolateLeft: "clamp" });
  const enter = spring({ frame: f - t.gal * FPS, fps: FPS, config: { damping: 16 } });
  // 光标在哪个选项上
  const hover = s >= t.pickC ? 2 : s >= t.showC ? 2 : s >= t.b + 1.2 ? (Math.floor((s - t.b) * 1.2) % 2) : s >= t.b ? 1 : 0;
  const stateOf = (i: number): "idle" | "hover" | "pick" | "wrong" => {
    if (i === 2 && s >= t.wrong) return "wrong";
    if (i === 2 && s >= t.pickC) return "pick";
    return hover === i && s >= t.a ? "hover" : "idle";
  };
  const ys = [250, 380, 510];
  const items: [string, string, number][] = [["A", "今天送她花", t.a], ["B", "今天请她吃饭", t.b], ["C", "什么都不送", t.showC]];
  const red = interpolate(s, [t.wrong, t.wrong + 0.2], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const shake = s >= t.wrong && s < t.wrong + 0.35 ? Math.sin(f * 2.2) * 12 : 0;
  return (
    <div style={{ position: "absolute", inset: 0, opacity: out * Math.min(1, enter * 1.5), transform: `translateX(${shake}px)` }}>
      <div style={{ position: "absolute", left: 0, right: 0, top: 0, height: 900, background: `linear-gradient(180deg, rgba(160,20,30,${0.45 * red}), rgba(160,20,30,0))` }} />
      <div style={{ position: "absolute", left: 540, top: 140, transform: "translate(-50%,-50%)", fontFamily: F.en, fontSize: 80, color: "#E6E6EA", filter: "drop-shadow(0 4px 10px rgba(0,0,0,0.7))" }}>galgame</div>
      {items.map(([l, txt, at], i) => {
        if (s < at) return null;
        const k = spring({ frame: f - at * FPS, fps: FPS, config: { damping: 14, stiffness: 180 } });
        return (
          <div key={l} style={{ position: "absolute", left: 540, top: ys[i], transform: `translate(-50%,-50%) translateY(${(1 - k) * 40}px)`, opacity: Math.min(1, k * 2) }}>
            <Sfx at={at} name={i === 2 ? "pos2" : "click"} />
            <Choice letter={l} text={txt} state={stateOf(i)} />
          </div>
        );
      })}
      {s >= t.a + 0.4 ? (
        <div style={{ position: "absolute", left: 115, top: ys[hover], transform: "translate(-50%,-50%)", fontSize: 56, color: "#fff", filter: "drop-shadow(0 3px 6px rgba(0,0,0,0.8))", transition: "none" }}>▶</div>
      ) : null}
      {s >= t.wrong ? (
        <div style={{ position: "absolute", left: 820, top: 640, transform: "translate(-50%,-50%)" }}>
          <Sfx at={t.wrong} name="stamp" />
          <Stamp text="BAD END" at={t.wrong} size={76} />
        </div>
      ) : null}
    </div>
  );
};

/* 回扣 galgame：C 选项被光标连点三下（「每一次都挑这个错误选项选，选得还挺开心」） */
const RepeatPick: React.FC<{ at: number }> = ({ at }) => {
  const f = useCurrentFrame();
  const s = f / FPS;
  const clicks = [at + 0.5, at + 1.2, at + 1.9];
  const pulse = clicks.reduce((m, c) => Math.max(m, interpolate(s, [c, c + 0.08, c + 0.25], [0, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })), 0);
  const picked = s >= clicks[0];
  return (
    <div style={{ position: "relative", transform: `scale(${1 - pulse * 0.05})` }}>
      {clicks.map((c) => <Sfx key={c} at={c} name="click" />)}
      <Choice letter="C" text="什么都不送" state={picked ? "pick" : "idle"} />
      <div style={{ position: "absolute", left: -70, top: "50%", transform: `translateY(-50%) translateX(${pulse * 14}px)`, fontSize: 56, color: "#fff", filter: "drop-shadow(0 3px 6px rgba(0,0,0,0.8))" }}>▶</div>
    </div>
  );
};

/* 分叉路：从「我」画出 5 条路；hi 那条最后变黄并有个点跑过去 */
const Fork: React.FC<{ from: number; to: number; hiAt?: number }> = ({ from, to, hiAt }) => {
  const f = useCurrentFrame();
  const s = f / FPS;
  if (s < from || s > to) return null;
  const out = interpolate(s, [to - 0.3, to], [1, 0], { extrapolateLeft: "clamp" });
  const x0 = 170, y0 = 450, x1 = 780;
  const ends = [200, 325, 450, 575, 700];
  const hp = hiAt ? interpolate(s, [hiAt, hiAt + 0.9], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) }) : 0;
  const dot = bezAt(x0, y0, x1, ends[0], hp);
  return (
    <svg width={1080} height={1000} style={{ position: "absolute", left: 0, top: 0, opacity: out, filter: "drop-shadow(0 4px 8px rgba(0,0,0,0.7))" }}>
      {ends.map((y1, i) => {
        const p = interpolate(s, [from + 0.1 + i * 0.12, from + 0.7 + i * 0.12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
        const dimmed = hiAt && s > hiAt && i !== 0;  // 选中那条白色加粗，其余变暗
        return (
          <g key={i}>
            <path d={bez(x0, y0, x1, y1)} stroke={dimmed ? "rgba(255,255,255,0.3)" : "#fff"} strokeWidth={8} fill="none" pathLength={1} style={{ strokeDasharray: 1, strokeDashoffset: 1 - p }} />
            <circle cx={x1} cy={y1} r={14 * p} fill={dimmed ? "rgba(255,255,255,0.3)" : "#fff"} />
          </g>
        );
      })}
      {hiAt ? <path d={bez(x0, y0, x1, ends[0])} stroke="#fff" strokeWidth={16} fill="none" pathLength={1} style={{ strokeDasharray: 1, strokeDashoffset: 1 - hp }} /> : null}
      {hiAt && hp > 0 ? <circle cx={dot[0]} cy={dot[1]} r={22} fill="#fff" /> : null}
      {hiAt && hp >= 1 ? <text x={x1 + 34} y={ends[0] + 16} fontFamily={F.sans} fontWeight={900} fontSize={50} fill="#fff">就这条</text> : null}
      <circle cx={x0} cy={y0} r={26} fill="#fff" />
      <text x={x0} y={y0 + 74} textAnchor="middle" fontFamily={F.sans} fontWeight={800} fontSize={40} fill="#ddd">我</text>
    </svg>
  );
};

export const C4: React.FC<{ overlayOnly?: boolean }> = ({ overlayOnly }) => {
  const t = {
    stu: T("他们并不是懒"), refine: T("他们想法是精益求精"), mind: T("很多人有一种"),
    notsub: T("如果这个事情我没交"), notlose: T("那就不算输"), rule: T("在规定时间节点"), submit: T("交稿的永远比不交的强"), life: T("人生就是如此"),
    gal: T("如果你玩过galgame"), a: T("今天给送她花"), b: T("然后今天请她吃饭"), showC: T("你可以选第三个选项"), pickC: T("你现在在选这个"),
    wrong: T("那这个选项一定是错的"), chosen: T("注意"), chosen2: T("你也选完了"), suffer: T("那么你所遭受"),
    nonA: T("你选的是一个非A"), nonB: T("非A非B"), bad: T("这个选项就是错的"), think: T("老师我其实想得挺多"),
    roads: T("所以我有很多的路"), which: T("但是我不知道"), arrog: T("这句话透着"), less: T("那这种话我觉得"),
    pick: T("挑一个事干就好了"), every: T("而你每一次都挑"), notA: T("老师我不选A"), many: T("我是那种想得特别多"), donno: T("你都不知道你能干成"), pick2: T("挑着干一个"),
  };
  const files = ["作业_v1.docx", "作业_v2改.docx", "作业_终版.docx", "作业_终版2.docx", "作业_最终不改版.docx"];
  const wins: [number, number][] = [[7.6, t.mind], [t.notsub, t.rule], [t.submit, t.life], [t.gal, t.suffer], [t.every, t.notA], [t.nonA, t.think], [t.many, C4_DUR]];
  return (
    <AbsoluteFill style={{ background: overlayOnly ? "transparent" : "#000" }}>
      {overlayOnly ? null : <ARoll src="aroll_c4.mp4" />}
      {overlayOnly ? null : <Scrim part="top" />}
      <Shade wins={wins} />

      {/* ===== 人物背后的大字 ===== */}
{BEHIND_C4.map((b) => (
        <Behind key={b.id} from={b.from_} to={b.to} zh={b.zh} en={b.en} size={b.size} y={b.y} dimAt={b.dimAt} strikeAt={b.strikeAt} />
      ))}
      {overlayOnly ? null : <PersonFront src="person_c4.webm" wins={BEHIND_C4.map((b) => [b.from_, b.to] as [number, number])} />}
      {overlayOnly ? null : <Scrim part="bottom" />}

      {/* ===== 人物前面 ===== */}
      {files.map((n, i) => (
        <Appear key={n} from={7.6 + i * 0.62} to={t.mind} x={500 + (i % 2) * 60} y={200 + i * 108} enter="up" sfx="pop" float={false}>
          <FileRow name={n} at={7.6 + i * 0.62} />
        </Appear>
      ))}
      <Appear from={t.refine} to={t.mind} x={820} y={690} enter="fade" float={false}><Stamp text="未提交" at={t.refine} size={78} /></Appear>
      <Sfx at={t.refine} name="stamp" />

      <Appear from={t.notsub} to={t.rule} x={540} y={340} rot={-3} enter="up" sfx="page"><Exam /></Appear>

      <Gal t={t} />

      <Appear from={t.bad} to={t.think} x={540} y={420} enter="fade" float={false}><Stamp text="错的" at={t.bad} size={90} /></Appear>
      <Sfx at={t.bad} name="stamp" />

      <Appear from={t.every} to={t.notA} x={560} y={330} enter="up" sfx="pos2"><RepeatPick at={t.every} /></Appear>
      <Appear from={t.many} to={t.roads} x={540} y={360} rot={-2} enter="up" sfx="shutter"><Card src="img/thinker.jpg" w={360} /></Appear>

      <Appear from={t.roads} to={t.arrog} x={540} y={330} rot={-2} enter="up" sfx="shutter"><Card src="img/fork.jpg" w={620} /></Appear>
      <Fork from={t.pick2} to={C4_DUR} hiAt={t.pick2 + 0.6} />
      <Sfx at={t.pick2 + 0.6} name="rise" />

      {overlayOnly ? null : <Subtitles subs={C4_SUBS} />}
      {overlayOnly ? null : <Title l1="不选" l2="也是一种选择" en="choice" />}
    </AbsoluteFill>
  );
};


