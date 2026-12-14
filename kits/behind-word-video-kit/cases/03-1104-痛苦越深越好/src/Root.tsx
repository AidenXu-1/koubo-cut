import React from "react";
import { Composition, staticFile } from "remotion";
import { loadFont } from "@remotion/fonts";
import { C6 } from "./C6";

import { C6_DUR } from "./data";
import { FPS } from "./kit";

loadFont({ family: "HouZun", url: staticFile("fonts/houzun.woff2") + "?v=6", format: "woff2", weight: "400" });
loadFont({ family: "SubCN", url: staticFile("fonts/sub_cn.woff2") + "?v=2", format: "woff2", weight: "500" });
loadFont({ family: "Cherolina", url: staticFile("fonts/Cherolina.otf"), weight: "400" });

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="C6-痛苦越深越好" component={C6} durationInFrames={Math.round(C6_DUR * FPS)} fps={FPS} width={1080} height={1920} defaultProps={{ overlayOnly: false }} />
  </>
);
