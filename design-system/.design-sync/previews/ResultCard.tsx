import * as React from "react";
import { ResultCard } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 420, maxWidth: "100%" }}>{children}</div>
);

/** 一条生成好的内容方案。 */
export const Default = () => (
  <Box>
    <ResultCard
      index={1}
      onCopy={() => {}}
      onUse={() => {}}
      content={{
        title: "租房党必看！200 块把出租屋改出高级感✨",
        body:
          "谁说租来的房子不能好好住？\n分享我的三个平价改造小心机，\n灯光一换、地毯一铺，氛围感直接封顶～",
        tags: ["租房好物", "出租屋改造", "氛围感", "省钱"],
      }}
    />
  </Box>
);

/** 仅复制、无「采用」按钮。 */
export const CopyOnly = () => (
  <Box>
    <ResultCard
      index={2}
      onCopy={() => {}}
      content={{
        title: "百元耳机也能封神？这份横评帮你选",
        body: "音质、延迟、佩戴感一次说清，看完不踩雷。",
        tags: ["数码", "耳机", "测评"],
      }}
    />
  </Box>
);
