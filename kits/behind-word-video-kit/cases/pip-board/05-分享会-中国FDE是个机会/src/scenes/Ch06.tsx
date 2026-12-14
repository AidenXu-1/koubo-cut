import React from "react";
import { KeyLine } from "../pipkit";
import { Bubbles, Chain, Checklist, Chips, Icons, LowShade, Seg } from "../speechkit";

/** 06 中国FDE是个机会（126.9s）。分镜见 storyboard.md；演讲场景：人全屏，素材叠在胸口以下。 */
export const Ch06: React.FC = () => (
  <>
    <LowShade at={6.5} to={34.4} />
    <LowShade at={34.4} to={64.0} />
    <LowShade at={73.7} to={101.0} />

    {/* FDE 的前提 */}
    <Seg from={6.5} to={18.9}>
      <Checklist cy={1170} w={700} size={46} title="FDE 出现的前提" at={6.5}
        items={[{ text: "闭源模型", at: 9.8 }, { text: "能统一定价", at: 13.4 }, { text: "有公司买服务", at: 16.3, accent: true }]} />
    </Seg>

    {/* 谁先招 FDE */}
    <Seg from={19.2} to={27.6}>
      <Icons cy={1200} size={140} gap={40} items={[
        { img: "img/palantir.png", name: "Palantir", tag: "军工", at: 20.1 },
        { img: "img/openai.png", name: "OpenAI", at: 24.0 },
        { img: "img/anthropic.png", name: "Anthropic", at: 24.5 },
        { img: "img/gemini.png", name: "Gemini", at: 25.4 },
      ]} />
    </Seg>

    {/* 干什么 */}
    <Seg from={27.7} to={34.3}>
      <Chips cy={1190} size={46} items={[{ text: "模型部署", at: 30.1 }, { text: "需求收集", at: 32.3 }]} />
    </Seg>

    {/* 中国：开源 → 自己部署 → 不付费 → 何谈售后 */}
    <Seg from={34.4} to={64.0}>
      <Icons cy={1110} size={110} items={[{ img: "img/deepseek.png", at: 47.1 }]} />
      <Chain cy={1290} size={35} items={[
        { text: "开源", at: 35.4 },
        { text: "自己部署", at: 48.5 },
        { text: "没付钱", at: 59.4 },
        { text: "何谈售后？", at: 60.6, accent: true },
      ]} />
    </Seg>

    <KeyLine text="信息差" at={70.1} out={73.3} en="info gap" />

    <Seg from={73.7} to={77.0}>
      <Chain cy={1200} size={44} items={[{ text: "说自己是FDE", at: 74.3 }, { text: "好找工作", at: 75.4, accent: true }]} />
    </Seg>

    {/* 老板的反应 */}
    <Seg from={81.4} to={86.9}>
      <Bubbles cy={1170} width={640} items={[{ text: "你是FDE？太了不起了！", at: 81.7 }, { text: "我要跟你谈合作", at: 83.0 }, { text: "我要投资你", at: 83.8 }]} />
    </Seg>

    {/* 九死一生也学到了 */}
    <Seg from={87.1} to={101.0}>
      <Checklist cy={1180} w={900} size={44} title="就算九死一生，你也学到了" at={87.1}
        items={[{ text: "怎么融资", at: 89.4 }, { text: "怎么路演", at: 90.5 }, { text: "股权配比", at: 91.7 }, { text: "市场需求", at: 93.0 }, { text: "迭代周期", at: 94.4 }, { text: "一批创业的朋友", at: 95.5, accent: true }]} />
    </Seg>

    <KeyLine text="是个机会" at={108.5} out={111.2} en="chance" />
    <KeyLine text="当红炸鸡" at={123.5} out={126.6} en="hottest" />
  </>
);
