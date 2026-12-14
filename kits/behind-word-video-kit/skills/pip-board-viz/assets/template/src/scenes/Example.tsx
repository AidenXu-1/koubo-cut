import React from "react";
import { Beat, Chip } from "../kit";
import { At, Card, KeyLine } from "../pipkit";

/**
 * 示例(写完删掉):全屏重点字 → 圆窗段放一张居中大图 + 胶囊。
 * 完整的关系图/标题墙/环形图/终端/数字滚动写法见 仓库 cases/pip-board 各案例的 src/scenes。
 */
export const Example: React.FC = () => (
  <>
    <KeyLine text="重点字" at={2.0} out={5.0} en="keyword" />
    <Beat from={6.0} to={14.0}>
      <Card img="img/placeholder.png" kind="icon" cx={540} cy={860} w={300} at={6.0} name="名字" role="role" />
      <At cx={540} cy={1330}>
        <Chip text="胶囊标签" at={7.5} size={40} accent />
      </At>
    </Beat>
  </>
);
