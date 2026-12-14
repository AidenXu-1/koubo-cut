import React from "react";
import { interpolate, spring, useCurrentFrame, Easing } from "remotion";
import { C1_DUR, C1_SUBS } from "./data";
import { BEHIND_C1 } from "./behind";
import { Appear, C, Card, F, FPS, mkT, Pill, Stamp, Sfx } from "./kit";
import { Bars, Bubble, Clip, FallAway, Ticker } from "./kit2";

/* 1119 面试篇完整版（5:30）。上半「面试不是考试」，下半「面试官手里有张评分表」。
 * 前景只放头顶以上 y≈110–740，说到才出；关键词见 _work/behind_spec.json。 */
const T = mkT(C1_SUBS, C1_DUR);
const SH = "0 2px 14px rgba(0,0,0,0.9), 0 0 3px rgba(0,0,0,0.5)";
const clamp = { extrapolateLeft: "clamp" as const, extrapolateRight: "clamp" as const };
const useT = () => useCurrentFrame() / FPS;
const kIn = (f: number, at: number) => spring({ frame: f - at * FPS, fps: FPS, config: { damping: 15, stiffness: 180 } });

/* 薪资区间：点从中间滑到最低下限 */
const PayRange: React.FC<{ at: number; slide: number }> = ({ at, slide }) => {
  const f = useCurrentFrame();
  const p = interpolate(f, [slide * FPS, (slide + 0.8) * FPS], [0.55, 0.04], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  const k = interpolate(f, [at * FPS, (at + 0.6) * FPS], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const low = f >= slide * FPS;
  return (
    <div style={{ width: 860, textAlign: "center" }}>
      <div style={{ fontFamily: F.key, fontSize: 56, color: "#C8C8CE", textShadow: SH, marginBottom: 26 }}>这个岗位的薪资</div>
      <div style={{ position: "relative", height: 34, borderRadius: 17, background: "rgba(255,255,255,0.18)", width: 860 * k }}>
        <div style={{ position: "absolute", left: `${p * 100}%`, top: 17, width: 54, height: 54, borderRadius: 27, background: "#fff", transform: "translate(-50%,-50%)", boxShadow: "0 0 24px rgba(255,255,255,0.7)", opacity: k }} />
      </div>
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 22, fontFamily: F.key, fontSize: 62, textShadow: SH }}>
        <span style={{ color: low ? "#fff" : "#9a9aa2" }}>下限</span><span style={{ color: "#9a9aa2" }}>上限</span>
      </div>
      <Sfx at={slide} name="slide" />
    </div>
  );
};

/* 试卷：两道题，答完打勾 */
const Exam: React.FC<{ rows: [string, string, number, number, number][] }> = ({ rows }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  return (
    <div style={{ width: 640, padding: "34px 44px 30px", background: "#F6F3EA", boxShadow: "0 18px 40px rgba(0,0,0,0.55)", transform: "rotate(-2deg)" }}>
      <div style={{ fontFamily: F.key, fontSize: 46, color: "#222", borderBottom: "3px solid #222", paddingBottom: 10, marginBottom: 18 }}>面试题</div>
      {rows.map(([q, a, tq, ta, tc]) => (t < tq ? null : (
        <div key={q} style={{ display: "flex", alignItems: "center", height: 104, fontFamily: F.key, fontSize: 64, color: "#222", opacity: Math.min(1, kIn(f, tq) * 2) }}>
          <span>{q}</span>
          <span style={{ marginLeft: 22, minWidth: 80, borderBottom: "3px solid #555", textAlign: "center", color: "#1d3b8f" }}>{t >= ta ? a : ""}</span>
          {t >= tc ? <span style={{ marginLeft: 40, fontSize: 90, color: C.red, transform: `scale(${0.4 + 0.6 * kIn(f, tc)})`, display: "inline-block" }}>✓</span> : null}
          <Sfx at={tc} name="pos1" />
        </div>
      )))}
    </div>
  );
};

/* GitHub 仓库卡：星数滚到几百 */
const Repo: React.FC<{ at: number; star: number }> = ({ at, star }) => {
  const f = useCurrentFrame();
  const n = Math.round(interpolate(f, [star * FPS, (star + 1) * FPS], [0, 386], { ...clamp, easing: Easing.out(Easing.cubic) }));
  return (
    <div style={{ width: 820, padding: "32px 40px", borderRadius: 18, background: "#0d1117", border: "2px solid #30363d", boxShadow: "0 18px 40px rgba(0,0,0,0.6)", fontFamily: F.sans, color: "#e6edf3" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 18, fontSize: 40 }}>
        <svg width="52" height="52" viewBox="0 0 16 16" fill="#e6edf3"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" /></svg>
        <span style={{ color: "#4493f8", fontWeight: 600 }}>open-source / 问题收集工具</span>
      </div>
      <div style={{ marginTop: 22, fontSize: 30, color: "#9198a1" }}>Public · 开源</div>
      <div style={{ marginTop: 26, display: "inline-flex", alignItems: "center", gap: 14, padding: "12px 24px", borderRadius: 12, border: "2px solid #3d444d", background: "#212830", fontSize: 40, fontWeight: 600 }}>
        <span style={{ color: f >= star * FPS ? "#e3b341" : "#9198a1" }}>★</span> Star <span style={{ padding: "2px 16px", borderRadius: 20, background: "#3d444d" }}>{n}</span>
      </div>
      <Sfx at={star} name="rise" />
      <Sfx at={at} name="click" />
    </div>
  );
};

/* 色卡 */
const Swatch: React.FC<{ color: string; name: string }> = ({ color, name }) => (
  <div style={{ background: "#fff", padding: 12, paddingBottom: 6, boxShadow: "0 18px 40px rgba(0,0,0,0.55)" }}>
    <div style={{ width: 280, height: 220, background: color }} />
    <div style={{ fontFamily: F.key, fontSize: 48, color: "#1a1a1a", textAlign: "center", padding: "8px 0 2px" }}>{name}</div>
  </div>
);

/* 大厂评分表：三栏逐项出现，前两栏打勾，影响力一栏空着 → 0 分 */
type Col = { name: string; at: number; items: [string, number][]; empty?: boolean };
const ScoreSheet: React.FC<{ cols: Col[]; zeroAt: number }> = ({ cols, zeroAt }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  return (
    <div style={{ width: 1010, padding: "24px 26px 20px", background: "#F6F3EA", boxShadow: "0 20px 46px rgba(0,0,0,0.6)" }}>
      <div style={{ fontFamily: F.key, fontSize: 54, color: "#1a1a1a", textAlign: "center", borderBottom: "3px solid #1a1a1a", paddingBottom: 12 }}>面试评分表 · 设计师</div>
      <div style={{ display: "flex", marginTop: 16 }}>
        {cols.map((c, ci) => {
          if (t < c.at - 0.05) return <div key={c.name} style={{ flex: 1 }} />;
          const zero = c.empty && t >= zeroAt;
          return (
            <div key={c.name} style={{ flex: 1, padding: "0 14px", borderLeft: ci ? "2px solid rgba(0,0,0,0.18)" : undefined, opacity: Math.min(1, kIn(f, c.at) * 2), background: zero ? `rgba(235,72,72,${0.12 * kIn(f, zeroAt)})` : undefined }}>
              <Sfx at={c.at} name="pop" />
              <div style={{ fontFamily: F.key, fontSize: 54, color: zero ? C.red : "#1a1a1a", textAlign: "center", marginBottom: 10 }}>{c.name}</div>
              {c.items.map(([it, at]) => (t < at ? null : (
                <div key={it} style={{ display: "flex", alignItems: "center", gap: 10, height: 58, fontFamily: F.sans, fontWeight: 600, fontSize: 38, color: "#333", opacity: Math.min(1, kIn(f, at) * 2) }}>
                  <span style={{ width: 36, height: 36, border: `3px solid ${zero ? C.red : "#444"}`, display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 26, color: "#1d3b8f", fontWeight: 900 }}>{c.empty ? "" : "✓"}</span>
                  {it}
                  {c.empty ? null : <Sfx at={at} name="click" />}
                </div>
              )))}
              <div style={{ textAlign: "center", marginTop: 8, height: 92, fontFamily: F.key, fontSize: 84, color: zero ? C.red : "#1d3b8f" }}>
                {c.empty ? (zero ? <span style={{ display: "inline-block", transform: `scale(${2 - kIn(f, zeroAt)})` }}>0</span> : "") : (t >= c.items[c.items.length - 1][1] + 0.4 ? "+" : "")}
              </div>
            </div>
          );
        })}
      </div>
      <Sfx at={zeroAt} name="stamp" />
    </div>
  );
};

/* galgame：游戏选项条（直角深色半透+细内框）→ 白色高亮条从 A 滑到 B → 选中闪两下 → 屏幕压暗出 BAD END（衬线大字+细线+「面试未通过」） */
const Gal: React.FC<{ at: number; move: number; pick: number; bad: number }> = ({ at, move, pick, bad }) => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const ease = Easing.bezier(0.25, 0.1, 0.25, 1);
  const ys = [340, 466];
  const W = 860, H = 104;
  const inK = (i: number) => interpolate(t, [at + 0.12 * i, at + 0.12 * i + 0.35], [0, 1], { ...clamp, easing: ease });
  const hl = interpolate(t, [move, move + 0.2], [ys[0], ys[1]], { ...clamp, easing: ease });
  const onB = t >= move + 0.1;
  const flash = t >= pick && t < pick + 0.36 ? (Math.floor((t - pick) / 0.09) % 2 === 0 ? 0.45 : 1) : 1;
  const out = interpolate(t, [bad, bad + 0.3], [1, 0], clamp);
  const aDim = interpolate(t, [pick, pick + 0.2], [1, 0.3], clamp);
  const veil = interpolate(t, [bad - 0.05, bad + 0.35], [0, 1], { ...clamp, easing: ease });
  const end = interpolate(t, [bad + 0.15, bad + 0.75], [0, 1], { ...clamp, easing: ease });
  const line = interpolate(t, [bad + 0.35, bad + 0.9], [0, 1], { ...clamp, easing: ease });
  const sub = interpolate(t, [bad + 0.6, bad + 1.0], [0, 1], clamp);
  const opt = (i: number, key: string, txt: string) => {
    const sel = (i === 1) === onB;
    return (
      <div key={key} style={{ position: "absolute", left: 540 - W / 2, top: ys[i] - H / 2 + 14 * (1 - inK(i)), width: W, height: H,
        opacity: inK(i) * out * (i === 0 ? aDim : 1), display: "flex", alignItems: "center", gap: 28, padding: "0 46px", boxSizing: "border-box",
        fontFamily: F.sans, fontWeight: 600, fontSize: 44, letterSpacing: "0.04em", color: sel ? "#141416" : "#F4F4F6", transition: "none" }}>
        <span style={{ fontFamily: "'Didot','Bodoni 72','Times New Roman',serif", fontWeight: 400, fontSize: 50, color: sel ? "#141416" : C.yel, width: 34 }}>{key}</span>
        <span>{txt}</span>
      </div>
    );
  };
  return (
    <div style={{ position: "absolute", left: -540, top: -400, width: 1080, height: 900 }}>
      {/* 结尾压暗：上浓下淡，不盖到人脸 */}
      <div style={{ position: "absolute", inset: 0, opacity: veil, background: "linear-gradient(180deg, rgba(4,4,6,0.9) 0%, rgba(4,4,6,0.82) 55%, rgba(4,4,6,0) 92%)" }} />
      {/* 选项底条 */}
      {[0, 1].map((i) => (
        <div key={i} style={{ position: "absolute", left: 540 - W / 2, top: ys[i] - H / 2 + 14 * (1 - inK(i)), width: W, height: H, opacity: inK(i) * out * (i === 0 ? aDim : 1),
          background: "rgba(10,10,14,0.66)", backdropFilter: "blur(8px)", boxShadow: "0 12px 30px rgba(0,0,0,0.45), inset 0 0 0 1.5px rgba(255,255,255,0.42)" }}>
          <div style={{ position: "absolute", inset: 7, border: "1px solid rgba(255,255,255,0.18)" }} />
        </div>
      ))}
      {/* 白色高亮条：A→B 滑过去 */}
      <div style={{ position: "absolute", left: 540 - W / 2, top: hl - H / 2 + 14 * (1 - inK(0)), width: W, height: H, opacity: inK(0) * out * flash,
        background: "rgba(255,255,255,0.95)", boxShadow: "0 0 34px rgba(255,255,255,0.35)" }} />
      {/* 光标：高亮条左外侧的小菱形，轻轻左右晃 */}
      <div style={{ position: "absolute", left: 540 - W / 2 - 40 + 5 * Math.sin(t * 7), top: hl - 11, width: 22, height: 22, transform: "rotate(45deg)", background: "#fff",
        opacity: inK(0) * out, boxShadow: "0 0 10px rgba(255,255,255,0.7)" }} />
      {opt(0, "A", "我带过新人、做过分享")}
      {opt(1, "B", "没有")}
      {/* 顶部提示 */}
      <div style={{ position: "absolute", left: 540, top: 236, transform: "translate(-50%,-50%)", opacity: inK(0) * out, display: "flex", alignItems: "center", gap: 22,
        fontFamily: F.sans, fontWeight: 500, fontSize: 30, letterSpacing: "0.5em", color: "rgba(255,255,255,0.82)", whiteSpace: "nowrap", textShadow: "0 2px 8px rgba(0,0,0,0.7)" }}>
        <span style={{ width: 90, height: 1.5, background: "rgba(255,255,255,0.6)" }} />请选择<span style={{ width: 90, height: 1.5, background: "rgba(255,255,255,0.6)", marginLeft: -15 }} />
      </div>
      {/* BAD END */}
      <div style={{ position: "absolute", left: 540, top: 360, transform: "translate(-50%,-50%)", opacity: end, filter: `blur(${(1 - end) * 8}px)`, whiteSpace: "nowrap",
        fontFamily: "'Didot','Bodoni 72','Times New Roman',serif", fontSize: 136, color: "#F2F2F4", letterSpacing: `${0.5 - 0.22 * end}em`, marginLeft: "0.14em" }}>BAD END</div>
      <div style={{ position: "absolute", left: 540 - 300 * line, top: 452, width: 600 * line, height: 1.5, background: "rgba(255,255,255,0.7)" }} />
      <div style={{ position: "absolute", left: 540, top: 510, transform: "translate(-50%,-50%)", opacity: sub, fontFamily: F.key, fontSize: 44, letterSpacing: "0.3em", color: C.grey, whiteSpace: "nowrap" }}>面试未通过</div>
      <Sfx at={at} name="click" /><Sfx at={move} name="click" /><Sfx at={pick} name="pos2" /><Sfx at={bad} name="boom" />
    </div>
  );
};

export const C1: React.FC<{ overlayOnly?: boolean }> = ({ overlayOnly }) => {
  const t = {
    ch1: T("面试里边"), q: T("你怎么策划一个"), a1: T("从平台"), a2: T("然后做竞品分析"), exam: T("这种回答方式叫做考试"),
    pay: T("考试仅仅只能要到"), payLow: T("薪资的最低下限"), sheet: T("比如说面试官问你"), q1: T("1+1等于几？"), a1x: T("等于2"), c1: T("过了"),
    q2: T("4+4等于几？"), a2x: T("等于8"), notExam: T("面试不是考试"),
    recall: T("你刚才说那句话"), know: T("他怎么可能不知道呢？"), recallEnd: T("在面试的时候+0.6"),
    repo: T("我用到GitHub上一个"), star: T("有几百颗星"), after: T("当收集以后"), isInt: T("这是面试"), stu: T("老师那你刚才说的"), stuEnd: T("你反复问到这个问题"),
    color: T("面试官问你"), blue: T("你回答蓝色"), wrong: T("面试官说错了错了错了"), green: T("正确答案应该是绿色"), colorEnd: T("他不是想听一个答案"),
    farm: T("因为我们家"), cows: T("养了几万头牛"), really: T("他真的问你颜色吗？"), farmEnd: T("你要通过一件事情"),
    q4: T("你的靠谱认真极客"), q4End: T("所以每次都问的"),
    score: T("最后拿60分70分吗？"), fix: T("要拿着面试去补"), fix2: T("补完了要改"), ch2: T("你要知道"), ch2End: T("你们认为他们是专业的人"),
    end1: T("那好的"), end2: T("那我们就到这吧"), small: T("小公司都这样"), big: T("大公司不会了"), std: T("顶级的公司"), stdEnd: T("这什么意思？"),
    hr: T("非常厉害的人力"), dir: T("设计总监"), dirNo: T("但设计总监他不知道"), how: T("怎么办？"),
    good: T("有的人面试心善"), p100: T("100%通过率"), p1: T("1%的通过率"), corp: T("美团滴滴网易阿里腾讯"), byte: T("字节"), corpEnd: T("我一直在让你们在"),
    newbie: T("一部分叫做新人培养"), test: T("考核这个人的延展度"), testEnd: T("比如他问你行业影响力"),
    media: T("你有没有做过自媒体啊？"), mediaNo: T("你说没做过"), next: T("那我们看下个题-0.5"), mediaEnd: T("不是"),
    total: T("大家给你个综合评分"), totalEnd: T("所以你别觉得这个问题"),
    layers: T("他是分了几层的"), zero: T("你全程没有这部分"), sheetEnd: T("所以有的时候面试官问你"),
    ask1: T("所以有的时候面试官问你+1.3"), no1: T("你说没有"), ask2: T("你平常喜欢跟"), no2: 311.93, say: T("说呀说呀！"),
    gal: T("但你不说"), galMove: T("快说！"), galPick: T("快说！+0.45"), bad: T("那你就过不了"), galEnd: T("所以看看大厂的标准+1"),
  };
  const cols: Col[] = [
    { name: "专业能力", at: T("专业能力"), items: [["切图", T("比如切图啊")], ["设计", T("设计啊")], ["banner", T("banner设计啊")], ["动效", T("动效啊")], ["适配", T("什么什么适配啊")]] },
    { name: "通用能力", at: T("通用能力"), items: [["沟通", T("沟通啊")], ["上下游", T("上下游打通啊")], ["工作交接", T("然后这个什么工作交接呀")], ["项目复盘", T("项目复盘啊")], ["洞察", T("洞察呀")], ["需求分析", T("然后需求分析啊")]] },
    { name: "影响力", at: T("影响力"), empty: true, items: [["带新人", T("带新人啊")], ["内部分享", T("组织内部分享啊")], ["对外发声", T("对外发声啊")]] },
  ];
  // 有前景时顶部压暗
  const wins: [number, number][] = [
    [t.ch1, t.exam], [t.pay, t.notExam], [t.recall, t.recallEnd], [t.repo, t.stuEnd], [t.color, t.colorEnd], [t.farm, t.farmEnd], [t.q4, t.q4End + 2.5],
    [t.score, t.ch2End], [t.end1, t.stdEnd], [t.hr, t.how], [t.good, t.corpEnd], [t.newbie, t.testEnd], [t.media, t.mediaEnd], [t.total, t.totalEnd],
    [t.layers, t.sheetEnd], [t.ask1, t.say], [t.gal, t.galEnd],
  ];
  return (
    <Clip n="c1" matte="windows" subs={C1_SUBS} behind={BEHIND_C1} title={["你在考试", "不是面试", "not an exam"]} wins={wins} overlayOnly={overlayOnly}>
      {/* ① 面试不是考试：一道面试题 + 你的标准答案 */}
      <Appear from={t.ch1} to={t.q} x={540} y={360} enter="up" sfx="pop"><Pill text="面试不是考试" size={96} kind="key" prefix="①" /></Appear>
      <Appear from={t.q} to={t.exam} x={470} y={250} enter="left" sfx="pop"><Bubble side="left" text="你怎么策划一个漫剧剧本？" /></Appear>
      <Appear from={t.a1} to={t.exam} x={600} y={420} enter="right" sfx="pop"><Bubble side="right" text="从平台、需求方看需求" /></Appear>
      <Appear from={t.a2} to={t.exam} x={680} y={570} enter="right" sfx="pop"><Bubble side="right" text="再做竞品分析" /></Appear>

      {/* 考试只能拿到薪资下限 */}
      <Appear from={t.pay} to={t.sheet} x={540} y={420} enter="up" float={false}><PayRange at={t.pay} slide={t.payLow} /></Appear>
      <Appear from={t.sheet} to={t.notExam} x={540} y={430} enter="drop" sfx="page">
        <Exam rows={[["1 + 1 =", "2", t.q1, t.a1x, t.c1], ["4 + 4 =", "8", t.q2, t.a2x, t.a2x + 0.5]]} />
      </Appear>

      {/* 你刚才那句话他知道吗？→ 掉出去 */}
      <Appear from={t.recall} to={t.recallEnd} x={560} y={400} enter="fade" float={false}>
        <FallAway at={t.know + 0.3}><Bubble side="right" text="从平台、需求方看需求，再做竞品分析" size={40} /></FallAway>
      </Appear>

      {/* 示范：GitHub 工具 → 一步步 */}
      <Appear from={t.repo} to={t.after} x={540} y={420} enter="up"><Repo at={t.repo} star={t.star} /></Appear>
      <Appear from={t.after} to={t.isInt} x={540} y={430} enter="fade" float={false}>
        <Ticker title="然后" size={120} words={[[T("我用到什么什么工具"), "××工具"], [T("做多方交叉对比"), "交叉对比"], [T("什么本地模型的东西"), "本地模型"], [T("去做验收和整理"), "验收整理"], [T("排查排重"), "排重"], [T("最后做什么什么样的梳理"), "梳理"]]} />
      </Appear>
      <Appear from={t.isInt} to={t.stu + 0.6} x={540} y={420} enter="fade" float={false}><Stamp text="这是面试" at={t.isInt} color="#fff" size={96} /></Appear>
      <Sfx at={t.isInt} name="stamp" />
      <Appear from={t.stu + 0.5} to={t.stuEnd} x={560} y={420} enter="right" sfx="pop"><Bubble side="right" text="老师，什么什么是什么什么？" /></Appear>

      {/* 喜欢什么颜色 */}
      <Appear from={t.color} to={t.colorEnd} x={440} y={210} enter="left" sfx="pop"><Bubble side="left" text="你喜欢什么颜色？" /></Appear>
      <Appear from={t.blue} to={t.colorEnd} x={330} y={520} enter="drop" rot={-4} sfx="shutter">
        <div style={{ position: "relative" }}>
          <Swatch color="#2F6FD8" name="蓝色" />
          {t.wrong ? <div style={{ position: "absolute", left: 150, top: 120 }}><Stamp text="错" at={t.wrong} size={110} /></div> : null}
        </div>
      </Appear>
      <Sfx at={t.wrong} name="stamp" />
      <Appear from={t.green} to={t.colorEnd} x={760} y={520} enter="drop" rot={4} sfx="shutter"><Swatch color="#3FA34D" name="绿色" /></Appear>

      {/* 3000 亩草原、几万头牛 */}
      <Appear from={t.farm} to={t.farmEnd} x={470} y={380} enter="drop" rot={-3} sfx="shutter"><Card src="img/cow_0.jpg" w={640} caption="3000多亩草原" /></Appear>
      <Appear from={t.cows} to={t.farmEnd} x={700} y={560} enter="right" rot={4} sfx="shutter"><Card src="img/cow_1.jpg" w={460} caption="几万头牛" /></Appear>

      {/* 素质 */}
      <Appear from={t.q4} to={t.q4End + 2.5} x={540} y={420} enter="fade" float={false}>
        <Ticker size={140} words={[[t.q4, "靠谱"], [t.q4 + 0.8, "认真"], [t.q4 + 1.6, "极客"], [T("视野资源"), "视野"], [T("视野资源+0.7"), "资源"], [T("然后抗压"), "抗压"], [T("一个高频交叉问题"), "高频交叉问题"]]} />
      </Appear>

      {/* 60 分 → 补 → 改 */}
      <Appear from={t.score} to={t.fix} x={540} y={420} enter="fade" float={false}><Stamp text="60分" at={t.score} size={120} /></Appear>
      <Sfx at={t.score} name="stamp" />
      <Appear from={t.fix} to={t.ch2} x={540} y={420} enter="fade" float={false}><Ticker size={150} words={[[t.fix, "补"], [t.fix2, "改"]]} /></Appear>

      {/* ② 面试官是什么人 */}
      <Appear from={t.ch2} to={t.ch2End} x={540} y={380} enter="up" sfx="whoosh"><Pill text="面试官是什么人" size={96} kind="key" prefix="②" /></Appear>
      <Appear from={t.end1} to={t.small} x={470} y={290} enter="left" sfx="pop"><Bubble side="left" text="那好的，没什么问题了" /></Appear>
      <Appear from={t.end2} to={t.small} x={430} y={440} enter="left" sfx="pop"><Bubble side="left" text="那我们就到这吧" /></Appear>
      <Appear from={t.small} to={t.stdEnd} x={540} y={420} enter="fade" float={false}>
        <Ticker size={120} words={[[t.small, "小公司：随便问"], [t.big, "大公司：有标准"], [t.std, "人才录用标准"]]} />
      </Appear>

      {/* 人力 vs 设计总监 */}
      <Appear from={t.hr} to={t.how} x={290} y={400} enter="up" sfx="pop">
        <div style={{ textAlign: "center" }}><Pill text="人力" size={100} kind="key" /><div style={{ fontFamily: F.key, fontSize: 48, color: "#B8B8C0", textShadow: SH, marginTop: 6 }}>会招人</div></div>
      </Appear>
      <Appear from={t.dir} to={t.how} x={790} y={400} enter="up" sfx="pop">
        <div style={{ textAlign: "center" }}><Pill text="设计总监" size={100} kind="key" />
          <div style={{ fontFamily: F.key, fontSize: 48, color: "#B8B8C0", textShadow: SH, marginTop: 6 }}>{useT() >= t.dirNo ? "不会看人" : "会设计"}</div></div>
      </Appear>

      {/* 心善 100% / 心黑 1% */}
      <Appear from={t.good} to={t.corp} x={470} y={360} enter="fade" float={false}><Bars at={t.p100} w={740} rows={[["心善", 1, true]]} /></Appear>
      <Appear from={T("有的人心黑")} to={t.corp} x={470} y={490} enter="fade" float={false}><Bars at={t.p1} w={740} rows={[["心黑", 0.02, false]]} /></Appear>
      <Appear from={t.p100 + 0.6} to={t.corp} x={940} y={360} enter="pop"><Pill text="100%" size={70} kind="key" /></Appear>
      <Appear from={t.p1 + 0.5} to={t.corp} x={940} y={490} enter="pop"><Pill text="1%" size={70} kind="dim" /></Appear>
      <Appear from={t.corp} to={t.corpEnd} x={540} y={420} enter="fade" float={false}>
        <Ticker title="都有自己的标准" size={140} words={[[t.corp, "美团"], [t.corp + 0.5, "滴滴"], [t.corp + 1.0, "网易"], [t.corp + 1.5, "阿里"], [t.corp + 2.0, "腾讯"], [t.byte, "字节"]]} />
      </Appear>

      {/* 新人培养 → 考核项 */}
      <Appear from={t.newbie} to={t.test} x={540} y={400} enter="up" sfx="pop"><Pill text="新人培养" size={110} kind="key" /></Appear>
      <Appear from={t.test} to={t.testEnd} x={540} y={430} enter="fade" float={false}>
        <Ticker title="考核" size={130} words={[[t.test, "延展度"], [T("考核这个人的抗压"), "抗压"], [T("考核这个人的新人培训"), "带新人"], [T("考核这个人分享能力"), "分享能力"]]} />
      </Appear>

      {/* 做过自媒体吗 */}
      <Appear from={t.media} to={t.mediaEnd} x={440} y={250} enter="left" sfx="pop"><Bubble side="left" text="你有没有做过自媒体？" /></Appear>
      <Appear from={t.mediaNo} to={t.mediaEnd} x={760} y={400} enter="right" sfx="pop"><Bubble side="right" text="没做过" /></Appear>
      <Appear from={t.next} to={t.mediaEnd} x={440} y={550} enter="left" sfx="pop"><Bubble side="left" text="好的，那我们看下个题" /></Appear>
      <Appear from={t.total} to={t.totalEnd} x={540} y={400} enter="up" sfx="pop"><Pill text="综合评分" size={110} kind="key" /></Appear>

      {/* 核心：评分表 */}
      <Appear from={t.layers} to={t.sheetEnd} x={540} y={430} enter="drop" sfx="page" float={false}><ScoreSheet cols={cols} zeroAt={t.zero} /></Appear>

      {/* 什么都行啊 → 没有 */}
      <Appear from={t.ask1} to={t.say} x={450} y={230} enter="left" sfx="pop"><Bubble side="left" text="做过一些什么都行啊" /></Appear>
      <Appear from={t.no1} to={t.say} x={790} y={360} enter="right" sfx="pop"><Bubble side="right" text="没有" /></Appear>
      <Appear from={t.ask2} to={t.say} x={480} y={490} enter="left" sfx="pop"><Bubble side="left" text="平常喜欢跟人聊天也行啊？" /></Appear>
      <Appear from={t.no2} to={t.say} x={790} y={620} enter="right" sfx="pop"><Bubble side="right" text="没有" /></Appear>

      {/* galgame：说呀！→ 你选了「没有」→ BAD END */}
      <Appear from={t.gal} to={t.galEnd} x={540} y={400} enter="fade" float={false}><Gal at={t.gal} move={t.galMove} pick={t.galPick} bad={t.bad} /></Appear>
    </Clip>
  );
};
