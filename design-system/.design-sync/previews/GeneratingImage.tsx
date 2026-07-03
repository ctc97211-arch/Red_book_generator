import * as React from "react";
import { GeneratingImage } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 220 }}>{children}</div>
);

/** 图片加工中：扫描线 + 微光 + 旋转 + 跳动百分比。 */
export const Generating = () => (
  <Box>
    <GeneratingImage percent={64} label="正在生成配图" />
  </Box>
);

/** 刚开始生成。 */
export const Starting = () => (
  <Box>
    <GeneratingImage percent={8} label="准备生成配图" />
  </Box>
);
