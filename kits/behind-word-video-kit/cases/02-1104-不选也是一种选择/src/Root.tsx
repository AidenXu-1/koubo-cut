import React from "react";
import { Composition, staticFile } from "remotion";
import { loadFont } from "@remotion/fonts";
import { C4 } from "./C4";

import { C4_DUR } from "./data";
import { FPS } from "./kit";

loadFont({ family: "HouZun", url: staticFile("fonts/houzun.woff2") + "?v=6", format: "woff2", weight: "400" });
loadFont({ family: "SubCN", url: staticFile("fonts/sub_cn.woff2") + "?v=2", format: "woff2", weight: "500" });
loadFont({ family: "Cherolina", url: staticFile("fonts/Cherolina.otf"), weight: "400" });

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="C4-不选也是一种选择" component={C4} durationInFrames={Math.round(C4_DUR * FPS)} fps={FPS} width={1080} height={1920} defaultProps={{ overlayOnly: false }} />
  </>
);
