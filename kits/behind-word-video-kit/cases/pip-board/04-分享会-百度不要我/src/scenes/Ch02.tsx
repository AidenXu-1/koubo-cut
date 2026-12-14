import React from "react";
import { Pop, useT } from "../kit";
import { E, ramp } from "../lib/anim";
import { C, F } from "../lib/theme";
import { KeyLine } from "../pipkit";
import { Big, Bubbles, Chips, Icons, LowShade, Mid, Seg, Steps } from "../speechkit";

/** 02 百度不要我给顶流讲AI（297.2s）。分镜见 storyboard.md；演讲场景：人全屏，素材叠在胸口以下。 */

/** 你 ⇄ 他：信息换钱 */
const Exchange: React.FC<{ cy: number; at: [number, number, number] }> = ({ cy, at }) => {
  const T = useT();
  const arrow = ramp(T, at[2], at[2] + 0.5, E.out);
  const side = (who: string, what: string, t: number, accent?: boolean) => (
    <Pop at={t} rise={30} dur={0.5}>
      <div style={{ width: 330, padding: "24px 0", textAlign: "center", borderRadius: 24, background: "rgba(20,20,22,0.82)", boxShadow: `0 0 0 1.5px ${accent ? C.accent : C.line2}` }}>
        <div style={{ fontFamily: F.sans, fontSize: 34, color: C.sub }}>{who}</div>
        <div style={{ fontFamily: F.key, fontSize: 64, color: accent ? C.accent : C.text, marginTop: 4 }}>{what}</div>
      </div>
    </Pop>
  );
  return (
    <Mid cy={cy} style={{ display: "flex", alignItems: "center", gap: 26 }}>
      {side("你有", "信息 · 知识", at[0])}
      <div style={{ fontFamily: F.sans, fontWeight: 700, fontSize: 64, color: C.accent, opacity: arrow, scale: String(0.6 + 0.4 * arrow) }}>⇄</div>
      {side("他有", "钱", at[1], true)}
    </Mid>
  );
};

/** 示意的小工具窗口：各家 Token 余量 */
const TokenApp: React.FC<{ cy: number; at: number }> = ({ cy, at }) => {
  const T = useT();
  const rows: [string, number][] = [["Claude", 0.62], ["GPT", 0.35], ["Gemini", 0.81]];
  return (
    <Mid cy={cy}>
      <Pop at={at} rise={30} dur={0.6}>
        <div style={{ width: 640, borderRadius: 22, overflow: "hidden", background: "#17181B", boxShadow: "0 26px 60px rgba(0,0,0,0.55), 0 0 0 1.5px rgba(255,255,255,0.12)" }}>
          <div style={{ height: 52, display: "flex", alignItems: "center", gap: 10, padding: "0 20px", background: "#202125" }}>
            {["#FF5F57", "#FEBC2E", "#28C840"].map((c) => <div key={c} style={{ width: 14, height: 14, borderRadius: 7, background: c }} />)}
            <div style={{ fontFamily: F.sans, fontSize: 24, color: C.sub, marginLeft: 10 }}>Token 余量</div>
            <div style={{ marginLeft: "auto", fontFamily: F.sans, fontSize: 20, color: C.dim }}>示意</div>
          </div>
          <div style={{ padding: "22px 28px", display: "flex", flexDirection: "column", gap: 18 }}>
            {rows.map(([n, v], i) => {
              const p = ramp(T, at + 0.6 + i * 0.25, at + 1.6 + i * 0.25, E.out);
              return (
                <div key={n} style={{ display: "flex", alignItems: "center", gap: 18 }}>
                  <div style={{ width: 110, fontFamily: F.sans, fontWeight: 600, fontSize: 28, color: C.text }}>{n}</div>
                  <div style={{ flex: 1, height: 18, borderRadius: 9, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                    <div style={{ width: `${v * p * 100}%`, height: "100%", borderRadius: 9, background: i === 0 ? C.accent : "#8E8E8E" }} />
                  </div>
                  <div style={{ width: 70, textAlign: "right", fontFamily: F.mono, fontSize: 24, color: C.sub }}>{Math.round(v * p * 100)}%</div>
                </div>
              );
            })}
          </div>
        </div>
      </Pop>
    </Mid>
  );
};

/** 后台通知卡，一张张叠上来 */
const Notice: React.FC<{ cy: number; items: { text: string; at: number }[] }> = ({ cy, items }) => (
  <Mid cy={cy} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
    {items.map((it) => (
      <Pop key={it.text} at={it.at} rise={26} dur={0.45}>
        <div style={{ width: 640, display: "flex", alignItems: "center", gap: 18, padding: "16px 22px", borderRadius: 20, background: "rgba(245,245,245,0.94)", boxShadow: "0 14px 34px rgba(0,0,0,0.45)" }}>
          <div style={{ width: 46, height: 46, borderRadius: 12, background: "#FE2C55", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: F.sans, fontWeight: 800, fontSize: 26 }}>信</div>
          <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: 32, color: "#111" }}>{it.text}</div>
          <div style={{ marginLeft: "auto", fontFamily: F.sans, fontSize: 22, color: "#888" }}>私信</div>
        </div>
      </Pop>
    ))}
  </Mid>
);

/** 投入 vs 回报两条柱 */
const Bars: React.FC<{ cy: number; rows: { label: string; value: string; w: number; at: number; accent?: boolean }[] }> = ({ cy, rows }) => {
  const T = useT();
  return (
    <Mid cy={cy} style={{ display: "flex", flexDirection: "column", gap: 22 }}>
      {rows.map((r) => {
        const p = ramp(T, r.at, r.at + 0.8, E.out);
        return (
          <div key={r.label} style={{ display: "flex", alignItems: "center", gap: 20, opacity: Math.min(1, p * 3) }}>
            <div style={{ width: 120, fontFamily: F.sans, fontWeight: 600, fontSize: 34, color: C.text }}>{r.label}</div>
            <div style={{ width: r.w * p, height: 56, borderRadius: 12, background: r.accent ? C.accent : "#8E8E8E" }} />
            <div style={{ fontFamily: F.key, fontSize: 54, color: r.accent ? C.accent : C.text, whiteSpace: "nowrap" }}>{r.value}</div>
          </div>
        );
      })}
    </Mid>
  );
};

/** 邀约卡（只写文字，不放品牌 logo） */
const Invite: React.FC<{ cy: number; at: number; ask: number }> = ({ cy, at, ask }) => {
  const T = useT();
  const blink = Math.floor(T * 2) % 2 === 0;
  return (
    <Mid cy={cy}>
      <Pop at={at} rise={30} dur={0.6}>
        <div style={{ width: 760, padding: "28px 34px", borderRadius: 22, background: "#F4F1EA", boxShadow: "0 26px 60px rgba(0,0,0,0.55)", color: "#1A1A1A" }}>
          <div style={{ fontFamily: F.sans, fontSize: 24, color: "#8A1C1C", fontWeight: 700, letterSpacing: "0.16em" }}>假设 · 内部分享邀请</div>
          <div style={{ fontFamily: F.key, fontSize: 52, marginTop: 10 }}>某消费品牌</div>
          <div style={{ fontFamily: F.sans, fontSize: 30, marginTop: 6, color: "#444" }}>主题：员工 AI 化转型</div>
          <div style={{ height: 2, background: "#D8D2C4", margin: "20px 0" }} />
          <div style={{ fontFamily: F.sans, fontSize: 32, fontWeight: 600, opacity: ramp(T, ask, ask + 0.3) }}>
            讲师个人介绍：<span style={{ display: "inline-block", width: 4, height: 34, background: "#1A1A1A", verticalAlign: "middle", opacity: blink ? 1 : 0 }} />
          </div>
        </div>
      </Pop>
    </Mid>
  );
};

export const Ch02: React.FC = () => (
  <>
    <LowShade at={9.0} to={17.0} />
    <LowShade at={41.5} to={56.0} />
    <LowShade at={67.8} to={80.8} />
    <LowShade at={89.7} to={138.4} />
    <LowShade at={161.8} to={170.0} />
    <LowShade at={177.0} to={183.0} />
    <LowShade at={189.7} to={223.0} />
    <LowShade at={263.1} to={279.5} />

    <Seg from={9.4} to={17.0}>
      <Chips cy={1160} size={40} width={760} items={[
        { text: "DeepSeek 首席工程师", at: 10.1, strike: 14.7 }, { text: "腾讯 首席工程师", at: 11.4, strike: 14.8 }, { text: "文心一言 工程师", at: 13.4, strike: 14.9 },
      ]} />
    </Seg>

    <KeyLine text="找不到人" at={27.4} out={29.4} en="nobody" />
    <KeyLine text="网上留痕" at={30.9} out={34.0} en="leave a trace" />

    <Seg from={41.5} to={56.0}>
      <Exchange cy={1150} at={[41.7, 43.5, 44.2]} />
      <Big cy={1320} text="谁知道你有信息？" at={45.6} size={72} />
    </Seg>

    <KeyLine text="展示 = 通用货币" at={62.2} out={65.3} en="currency" size={120} />

    <Seg from={67.8} to={80.8}>
      <Chips cy={1080} size={40} items={[{ text: "老板想连接 AI", at: 67.8 }, { text: "你想找人变现", at: 74.2 }]} />
      <Chips cy={1310} size={44} items={[{ text: "都得被展示过", at: 78.6, accent: true }]} />
    </Seg>

    <KeyLine text="展示留痕" at={84.0} out={86.3} en="show up" />

    <Seg from={89.7} to={106.0}>
      <TokenApp cy={1200} at={94.9} />
    </Seg>

    <Seg from={106.2} to={112.6}>
      <Icons cy={1150} size={140} gap={90} items={[{ img: "img/github.png", name: "GitHub 发帖", at: 107.6 }, { img: "img/x.png", name: "X 写心得", at: 108.8 }]} />
      <Chips cy={1340} size={40} items={[{ text: "咨询、合作找上门", at: 110.8, accent: true }]} />
    </Seg>

    <Seg from={113.9} to={120.3}>
      <Notice cy={1160} items={[{ text: "想请你来演讲", at: 115.8 }, { text: "想请你来分享", at: 117.1 }, { text: "想请你做企业培训", at: 118.1 }]} />
    </Seg>
    <Seg from={120.4} to={125.2}>
      <Steps cy={1200} size={150} steps={[[121.9, "X 万"], [123.1, "Y 万"]]} unit="/ 次培训" color={C.accent} />
    </Seg>

    <Seg from={125.3} to={138.4}>
      <Bars cy={1210} rows={[{ label: "投入", value: "X 万", w: 220, at: 130.5 }, { label: "赚回", value: "Y 万", w: 400, at: 135.8, accent: true }]} />
    </Seg>

    <KeyLine text="高投入 高产出" at={141.6} out={143.4} en="windfall" size={130} />
    <KeyLine text="上网猛捞" at={149.7} out={152.3} en="cast the net" />

    <Seg from={161.8} to={170.0}>
      <Bubbles cy={1110} mode="wrap" width={900} size={34} items={["老师在吗", "想合作", "能约个课吗", "报价多少", "在吗？", "想请您讲一次", "怎么联系"].map((t, i) => ({ text: t, at: 162.5 + i * 0.22 }))} />
      <Chips cy={1360} size={44} items={[{ text: "吞不下来", at: 163.9, accent: true }]} />
    </Seg>

    <Seg from={177.0} to={183.0}>
      <Chips cy={1210} size={48} items={[{ text: "伐木", at: 177.3 }, { text: "做筷子", at: 178.3 }, { text: "烧碗", at: 179.7 }]} />
    </Seg>

    <KeyLine text="你是谁？" at={183.1} out={186.1} en="who are you" />

    <Seg from={189.7} to={210.0}>
      <Invite cy={1170} at={190.2} ask={206.6} />
    </Seg>

    <Seg from={210.1} to={223.0}>
      <Chips cy={1210} size={42} width={860} items={[{ text: "爆款文章作者", at: 212.9 }, { text: "畅销书作者", at: 217.0 }, { text: "全网粉丝数", at: 219.8 }, { text: "连续日更多少天", at: 221.2 }]} />
    </Seg>

    <KeyLine text="标签 = 资源级别" at={255.2} out={258.9} en="level" size={120} />

    <Seg from={263.1} to={273.5}>
      <Chips cy={1210} size={40} width={900} items={[
        { text: "抖音近百万粉", at: 264.7, accent: true }, { text: "连续更新几千条", at: 266.0 }, { text: "全网总点赞", at: 267.9 }, { text: "总直播场数", at: 269.9 }, { text: "带过的学生数", at: 271.0 },
      ]} />
    </Seg>

    <Seg from={275.2} to={279.5}>
      <Chips cy={1200} size={50} items={[{ text: "一共发了 5 条", at: 275.4, strike: 276.9 }, { text: "单条 100 万", at: 276.0, strike: 277.1 }]} />
    </Seg>

    <KeyLine text="5年不停更" at={282.1} out={285.0} en="consistency" />
  </>
);
