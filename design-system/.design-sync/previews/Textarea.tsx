import * as React from "react";
import { Textarea } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 360 }}>{children}</div>
);

/** 多行文本，用于正文编辑。 */
export const Filled = () => (
  <Box>
    <Textarea defaultValue={"姐妹们，租来的房子也值得好好对待！\n分享我花 200 块改造出租屋的全过程，\n氛围感直接拉满，房东看了都想涨租🤣"} />
  </Box>
);

/** 占位提示态。 */
export const Placeholder = () => (
  <Box>
    <Textarea placeholder="把正文粘贴或输入到这里，可自由修改…" />
  </Box>
);
