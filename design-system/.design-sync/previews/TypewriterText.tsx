import * as React from "react";
import { TypewriterText } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 420, maxWidth: "100%" }}>{children}</div>
);

/** 逐字打出的正文，末尾带闪烁光标。 */
export const Copy = () => (
  <Box>
    <TypewriterText
      fontSize="15px"
      text={"租房党必看！\n200 块把出租屋改出高级感 ✨\n灯光一换、地毯一铺，氛围感直接拉满～"}
    />
  </Box>
);

/** 打字机式的标题。 */
export const Title = () => (
  <Box>
    <TypewriterText fontSize="20px" text="正在为你创作同款文案…" />
  </Box>
);
