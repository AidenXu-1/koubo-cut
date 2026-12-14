import React from "react";
import { Composition, staticFile } from "remotion";
import { loadFont } from "@remotion/fonts";
import { FONT_V } from "./fontVersion";
import { FPS } from "./kit";
import { C2 } from "./C2";
import { C2_DUR } from "./data";

// 字体文件名带版本（scripts/subset_font.sh 生成 fontVersion.ts）：不要用 ?v= 查询串，qa 打包会 404；同名文件会被 Studio 缓存
loadFont({ family: "HouZun", url: staticFile(`fonts/${FONT_V.houzun}`), format: "woff2", weight: "400" });
loadFont({ family: "SubCN", url: staticFile(`fonts/${FONT_V.sub}`), format: "woff2", weight: "500" });
loadFont({ family: "Cherolina", url: staticFile("fonts/Cherolina.otf"), weight: "400" });

// 一条切片一个 Composition：新增 C2.tsx… 后在这里照样加一行（id 用「C2-短标题」）
export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="C2-年轻人拼的是专注" component={C2} durationInFrames={Math.round(C2_DUR * FPS)} fps={FPS} width={1080} height={1920} defaultProps={{ overlayOnly: false }} />
  </>
);
