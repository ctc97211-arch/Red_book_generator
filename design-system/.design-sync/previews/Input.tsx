import * as React from "react";
import { Input } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 320 }}>{children}</div>
);

/** 有内容的输入框。 */
export const Filled = () => (
  <Box>
    <Input defaultValue="出租屋改造好物分享" />
  </Box>
);

/** 占位提示态。 */
export const Placeholder = () => (
  <Box>
    <Input placeholder="给你的内容起个标题…" />
  </Box>
);
