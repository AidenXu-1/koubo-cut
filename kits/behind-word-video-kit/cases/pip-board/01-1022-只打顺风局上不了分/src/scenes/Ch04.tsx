import React from "react";
import { C } from "../lib/theme";
import { At, Card, KeyLine } from "../pipkit";
import { Chip } from "../kit";
import { Big, Checklist, Chips, Icons, LowShade, Seg, Steps } from "../speechkit";

/**
 * 1022切4 只打顺风局永远上不了分（106.5s，1.18 倍速后）。分镜见 storyboard.md。
 * 直播近景：下巴 y≈1300，字幕 y≈1460–1540，标题常驻 y≈170–480（标题就是「世界在奖励生命力」，开头不重复做字）。
 * 全屏段的字压在下巴和字幕之间；要放图的段落人缩进右上圆窗（y 520–820），图放在 y 900–1400。
 */
export const Ch04: React.FC = () => (
  <>
    {/* 好手牌、好机制、稳赢才敢下局 */}
    <LowShade at={3.6} to={8.3} />
    <Seg from={3.6} to={8.3}>
      <Chips cy={1395} size={42} items={[{ text: "好手牌", at: 3.9 }, { text: "好机制", at: 5.2 }, { text: "稳赢才下局", at: 6.4, accent: true }]} />
    </Seg>

    {/* 王者荣耀：四个大神排到我 → 一开局就吵架，想摆烂 */}
    <Seg from={8.3} to={17.4}>
      <Card img="img/wzry.png" kind="icon" cx={540} cy={990} w={400} at={8.9} name="王者荣耀" />
    </Seg>
    <Seg from={8.3} to={14.6}>
      <Chips cy={1380} size={42} items={[{ text: "四个大神排到我", at: 9.5 }, { text: "带我飞", at: 12.9, accent: true }]} />
    </Seg>
    <Seg from={14.7} to={17.4}>
      <Chips cy={1380} size={42} items={[{ text: "一开局就吵架", at: 14.9 }, { text: "我都想摆烂了", at: 16.6, accent: true }]} />
    </Seg>

    <KeyLine text="永远上不了分" at={20.9} out={22.6} en="stuck" size={120} top={1270} />

    {/* 顺风局 vs 逆风局 */}
    <Seg from={22.7} to={28.3}>
      <Chips cy={1040} size={70} gap={40} items={[{ text: "顺风局", at: 23.9 }, { text: "逆风局", at: 24.7, accent: true }]} />
      <At cx={540} cy={1260}><Chip text="逆风局你打不了" at={25.0} size={42} /></At>
    </Seg>
    <Seg from={28.4} to={32.3}>
      <Chips cy={1000} size={56} gap={30} items={[{ text: "顺风局谁不会赢", at: 28.6, dim: 29.8 }]} />
      <Chips cy={1160} size={56} gap={30} items={[{ text: "直线踩油门", at: 29.8, dim: 31.0 }, { text: "弯道超车", at: 31.1, accent: true }]} />
    </Seg>
    <Seg from={32.4} to={36.0}>
      <At cx={540} cy={980}><Chip text="打赢几盘逆风局" at={32.5} size={48} /></At>
      <Big cy={1180} text="脱颖而出" at={35.3} size={130} />
    </Seg>

    {/* 33 岁的女孩：我比小年轻肯定不如 → 如果我手牌更好…… */}
    <Seg from={42.9} to={49.3}>
      <Steps cy={1000} steps={[[44.2, "33"]]} unit="岁" size={220} color={C.accent} />
      <Chips cy={1250} size={42} items={[{ text: "比小年轻肯定不如", at: 45.0 }, { text: "还能进这个行业？", at: 46.8 }]} />
    </Seg>
    <Seg from={49.4} to={59.4}>
      <Checklist cy={1010} w={820} title="如果我……" at={49.5} size={52} items={[
        { text: "年轻点", at: 49.7 }, { text: "手牌更好", at: 50.75 }, { text: "名校毕业", at: 51.5 }, { text: "智能专业", at: 52.5 }, { text: "电脑专业", at: 53.7 },
      ]} />
      <Big cy={1370} text="赢定了你再叫我" at={57.2} size={84} />
    </Seg>

    <KeyLine text="中国人的精气神" at={59.5} out={61.2} en="spirit" size={110} top={1280} />

    {/* 中国的 AI 公司都在打逆风局 */}
    <Seg from={62.2} to={66.0}>
      <Icons cy={1000} size={190} gap={36} items={[
        { img: "img/deepseek.png", name: "DeepSeek", at: 62.5 }, { img: "img/kimi.png", name: "Kimi", at: 62.75 }, { img: "img/qwen.png", name: "千问", at: 63.0 }, { img: "img/doubao.png", name: "豆包", at: 63.25 },
      ]} />
      <At cx={540} cy={1320}><Chip text="都在打逆风局" at={65.1} size={46} accent /></At>
    </Seg>
    {/* 如果我有那么多显卡、那么多 MIT 的学生 */}
    <Seg from={66.1} to={70.1}>
      <Card img="img/h100.jpg" kind="photo" cx={540} cy={1060} w={900} ratio={0.5625} at={66.3} name="那么多显卡" />
    </Seg>
    <Seg from={70.2} to={73.0}>
      <Card img="img/mit.jpg" kind="photo" cx={540} cy={1060} w={900} ratio={0.62} at={70.3} name="那么多 MIT 的学生" />
    </Seg>
    {/* 我都没有：没有我就不比了？ */}
    <Seg from={73.0} to={81.0}>
      <Chips cy={1000} size={46} width={900} items={[
        { text: "招不到人", at: 73.2, strike: 79.25 }, { text: "融资环境", at: 74.3, strike: 79.3 }, { text: "显卡", at: 75.4, strike: 79.35 }, { text: "英文数据", at: 78.1, strike: 79.4 },
      ]} />
      <Big cy={1260} text="没有我就不比了？" at={79.95} size={92} />
    </Seg>

    <KeyLine text="打逆风" at={83.1} out={84.9} en="underdog" size={140} top={1250} />

    {/* 我明明不如你，但是我不怕 */}
    <LowShade at={88.3} to={95.9} />
    <Seg from={88.3} to={92.5}>
      <Chips cy={1395} size={38} items={[{ text: "手牌不如你", at: 88.5 }, { text: "机会不如你", at: 89.25 }, { text: "起步不如你", at: 89.95 }, { text: "但我不怕", at: 90.9, accent: true }]} />
    </Seg>
    <Seg from={92.6} to={95.9}>
      <Chips cy={1395} size={38} items={[{ text: "岁数比我合适", at: 92.7 }, { text: "专业比我合适", at: 93.85 }, { text: "背景比我合适", at: 94.95 }]} />
    </Seg>

    <KeyLine text="不下牌桌" at={96.0} out={97.6} en="stay in" size={140} top={1250} />

    <LowShade at={101.1} to={103.0} />
    <Seg from={101.1} to={103.0}>
      <Chips cy={1395} size={44} items={[{ text: "不服输", at: 101.25 }, { text: "不认命", at: 102.05, accent: true }]} />
    </Seg>

    <KeyLine text="生命力" at={103.2} out={106.4} en="vitality" size={160} top={1240} />
  </>
);
