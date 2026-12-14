import React from "react";
import { C2_DUR, C2_SUBS } from "./data";
import { BEHIND_C2 } from "./behind";
import { Appear, mkT, People, Pill, Sfx, Stamp } from "./kit";
import { Bars, Bubble, Clip, Count, Crowd, FallAway, Ticker } from "./kit2";
import { ScoreBars, StuckBar } from "./kit3";

/* 1108 切2 · 年轻人拼的是专注
 * 母题：分数条（各 10 分 vs 一个 30 分 → 肌肉条涨不上去 → 结尾一根拉满）。前景 y≈110–520。 */
const T = mkT(C2_SUBS, C2_DUR);

export const C2: React.FC<{ overlayOnly?: boolean }> = ({ overlayOnly }) => {
  const t = {
    ten: T("你就是所有东西都到十分"), thirty: T("他是一个东西30分"), zero: T("另外两个东西0分"), world: T("这个世界"),
    site: T("比如说现在你去做"), users: T("它恰巧有100个用户"), money: T("1500块钱"), bros: T("你跟你三个哥们"), share: T("每个月需要分600块钱"),
    stuck: T("然后这个地方再卡死你"), promo: T("你想晋升"), vert: T("你想找垂直工作"), ai: T("你想学AI"), hold: T("卡住你"), over: T("那就完了"),
    know: T("你就知道"), split: T("哥们咱们散伙"), first: T("比如说你先做好一个领域"),
    piano: T("我想学个钢琴"), pool: T("我想学个台球"), vocal: T("不得连学个声乐吗"), ok: T("可以"), last: T("本年级倒数第一"), more: T("我想多试试"),
    pool2: T("学学台球"), dance: T("我想学交谊舞"), body: T("我想练练我体态"), crazy: T("疯了吧"),
    love: T("爱情里边"), ball: T("有很多篮球博主不可能"), cake: T("只会摊煎饼的"), chicken: T("就在炸鸡排的领域"), scope: T("认知要限定范围"),
    three: T("就说你刚才说了3件事"), biz: T("你的创业"), fin: T("在你的金融领域去求职"), wave: T("AI你想去迎接AI浪潮"), irrel: T("这三件事是"), all3: T("你想的是三件事我都要做"), none: T("不成"), now: T("你现在这种情况下"),
    shoulder: T("我每天练肩的时候"), leg: T("然后我练腿的"), ten2: T("我只能投入10分钟"), nogrow: T("我每个肌肉都没有变大"), describe: T("你可以描述你的想法"),
    ask: T("你说你能不能先"), deaf: T("但你的肌肉不理解你"), what: T("我告诉你什么叫正反馈"), egs: T("举个例子"),
    many: T("那么多人他们都创业不了"), accept: T("但是你接受不了"), others: T("为什么别人创业"), bs: T("这是扯淡"),
    gain: T("在中间就能收获经验"), iter: T("迭代思路"), noise: T("干扰信息全部排除掉"), can: T("这事能成"),
    excuse: T("我是在玩的借口而已"), calm: T("收收心呗你说呢"), pole: T("就一竿子捅破天"), meanwhile: T("当然我在捅破天的过程中"),
    gym: T("健美比赛"), rank: T("能排到名了"),
  };
  const wins: [number, number][] = [
    [t.ten, t.world], [t.site, t.know + 0.2], [t.know, t.first], [t.piano, t.crazy], [t.love, t.scope], [t.biz, t.now],
    [t.shoulder, t.what], [t.many, t.bs + 1], [t.gain, t.can + 1.5], [t.excuse, t.calm + 0.6], [t.pole, t.meanwhile + 1], [t.gym, C2_DUR],
  ];
  return (
    <Clip n="c2" subs={C2_SUBS} behind={BEHIND_C2} title={["什么都想试试", "哪样都没反馈?", "focus wins"]} titleTop={180} wins={wins} overlayOnly={overlayOnly}>
      {/* 各 10 分 vs 一个 30 分 */}
      <Appear from={t.ten} to={t.world} x={540} y={330} enter="fade" sfx="pop" float={false}>
        <ScoreBars groups={[["你", [["创业", 10, t.ten + 0.1], ["金融", 10, t.ten + 0.3], ["AI", 10, t.ten + 0.5]]], ["他", [["专长", 30, t.thirty], ["", 0, t.zero], ["", 0, t.zero + 0.1]]]]} />
      </Appear>

      {/* 英语学习网站：100 用户、1500–2000 */}
      <Appear from={t.site} to={t.bros} x={540} y={170} enter="up" sfx="pop" float={false}><Pill text="英语学习网站" size={80} kind="key" /></Appear>
      <Appear from={t.users} to={t.bros} x={300} y={380} enter="up" sfx="pop" float={false}><Count at={t.users} from={0} to={100} suffix=" 人" size={120} /></Appear>
      <Appear from={t.money} to={t.bros} x={760} y={380} enter="up" sfx="cash" float={false}><Count at={t.money} from={1500} to={2000} prefix="¥" size={110} /></Appear>
      {/* 四个哥们分钱 */}
      <Appear from={t.bros} to={t.stuck} x={540} y={300} enter="fade" float={false}><People n={4} at={t.bros} size={120} /></Appear>
      <Appear from={t.share} to={t.stuck} x={540} y={470} enter="up" sfx="cash" float={false}><Pill text="每人 600" size={70} kind="key" /></Appear>
      {/* 收入卡在半截 */}
      <Appear from={t.stuck} to={t.promo} x={540} y={330} enter="fade" float={false}><StuckBar at={t.stuck} v={0.3} label="月收入" /></Appear>
      <Appear from={t.promo} to={t.over} x={540} y={300} enter="fade" float={false}><Ticker words={[[t.promo, "晋升"], [t.vert, "垂直工作"], [t.ai, "学 AI"]]} size={120} /></Appear>
      <Appear from={t.hold} to={t.over + 0.8} x={760} y={420} enter="fade" float={false}><Stamp text="卡住" at={t.hold} color="#F2F2F2" size={96} /></Appear>
      <Sfx at={t.hold} name="stamp" />
      {/* 散伙 */}
      <Appear from={t.know} to={t.first} x={540} y={320} enter="fade" float={false}><People n={4} at={t.know} size={120} leaveAt={t.split} /></Appear>

      {/* 成绩倒数还想学一堆 */}
      <Appear from={t.piano} to={t.ok} x={540} y={320} enter="fade" float={false}><Ticker words={[[t.piano, "钢琴"], [t.pool, "台球"], [t.vocal, "声乐"]]} size={130} /></Appear>
      <Appear from={t.last} to={t.more + 0.4} x={540} y={320} enter="fade" float={false}><Stamp text="倒数第一" at={t.last} size={110} /></Appear>
      <Sfx at={t.last} name="stamp" />
      <Appear from={t.pool2} to={t.crazy} x={540} y={320} enter="fade" float={false}><Ticker words={[[t.pool2, "台球"], [t.dance, "交谊舞"], [t.body, "体态"]]} size={130} /></Appear>

      {/* 认知要限定领域 */}
      <Appear from={t.love} to={t.scope} x={540} y={320} enter="fade" float={false}><Ticker words={[[t.love, "恋爱"], [t.ball, "篮球"], [t.cake, "摊煎饼"], [t.chicken, "炸鸡排"]]} size={130} /></Appear>

      {/* 三件事 → 各拿 10 分 → 什么都做不成 */}
      <Appear from={t.biz} to={t.irrel} x={540} y={320} enter="fade" float={false}><Ticker words={[[t.biz, "创业"], [t.fin, "金融"], [t.wave, "AI"]]} size={130} /></Appear>
      <Appear from={t.all3} to={t.now} x={540} y={330} enter="fade" float={false}>
        <FallAway at={t.none}><ScoreBars groups={[["你", [["创业", 10, t.all3], ["金融", 10, t.all3 + 0.2], ["AI", 10, t.all3 + 0.4]]]]} /></FallAway>
      </Appear>

      {/* 健身：每块肌肉 10 分钟，都不长 */}
      <Appear from={t.shoulder} to={t.describe} x={540} y={330} enter="fade" float={false}>
        <ScoreBars groups={[["肌肉", [["肩", 3, t.shoulder], ["腿", 2, t.leg], ["胸", 3, t.ten2], ["背", 2, t.ten2 + 0.3]]]]} />
      </Appear>
      <Appear from={t.ask} to={t.what} x={600} y={250} enter="up" sfx="pos1" float={false}><Bubble text="先给我点正反馈？" side="right" size={58} /></Appear>
      <Appear from={t.deaf} to={t.what} x={420} y={430} enter="up" sfx="pos1" float={false}><Bubble text="……" side="left" size={58} /></Appear>

      {/* 那么多人创业不了，你成立公司就算赢 */}
      <Appear from={t.many} to={t.accept} x={540} y={330} enter="fade" float={false}><Crowd n={15} at={t.many} you perRow={8} size={92} /></Appear>
      <Appear from={t.others} to={t.bs + 1} x={540} y={350} enter="fade" sfx="pop" float={false}><Bars at={t.others + 0.2} rows={[["别人", 0.85, true], ["你", 0.2, false]]} w={860} /></Appear>

      {/* 全心全意：收获经验 / 迭代 / 排除干扰 */}
      <Appear from={t.gain} to={t.can + 1.5} x={540} y={320} enter="fade" float={false}><Ticker words={[[t.gain, "收获经验"], [t.iter, "迭代思路"], [t.noise, "排除干扰"]]} size={120} /></Appear>
      <Appear from={t.excuse} to={t.calm + 0.6} x={540} y={320} enter="fade" float={false}><Stamp text="借口" at={t.excuse} color="#F2F2F2" size={120} /></Appear>
      <Sfx at={t.excuse} name="stamp" />

      {/* 结尾：一根拉满 = 一竿子捅破天 */}
      <Appear from={t.pole} to={t.meanwhile + 1} x={540} y={330} enter="fade" sfx="rise" float={false}>
        <ScoreBars groups={[["主线", [["", 30, t.pole]]]]} />
      </Appear>
      <Appear from={t.gym} to={C2_DUR} x={540} y={320} enter="fade" float={false}><Ticker words={[[t.gym, "健美比赛"], [t.rank, "排到名了"]]} size={120} /></Appear>
    </Clip>
  );
};
