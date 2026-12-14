import "./index.css";
import React from "react";
import { Composition, staticFile } from "remotion";
import { loadFont } from "@remotion/fonts";
import { DURATION_FRAMES, FPS } from "./config";
import { FONT_V } from "./fontVersion";
import { Main } from "./Main";

// 猴尊宋体:scripts_subset.sh 按源码用字子集化成 woff2(改了文案要重跑);Cherolina 是英文装饰(一律小写)
// FONT_V 由 scripts_subset.sh 每次重写:字体子集变了 URL 就变,Studio 不会拿浏览器缓存里的旧子集(缺字回退系统字体)
loadFont({ family: "HouZun", url: staticFile("fonts/houzun.woff2") + "?v=" + FONT_V, format: "woff2", weight: "400" });
loadFont({ family: "SubCN", url: staticFile("fonts/sub_cn.woff2") + "?v=" + FONT_V, format: "woff2", weight: "400" });
loadFont({ family: "Cherolina", url: staticFile("fonts/Cherolina.otf"), weight: "400" });

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Main" component={Main} durationInFrames={DURATION_FRAMES} fps={FPS} width={1080} height={1920} />
  </>
);
