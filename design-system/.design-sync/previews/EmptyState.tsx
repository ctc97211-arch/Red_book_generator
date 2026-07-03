import * as React from "react";
import { EmptyState, Button } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 420, maxWidth: "100%" }}>{children}</div>
);

/** 结果区还没有内容时的友好引导。 */
export const Default = () => (
  <Box>
    <EmptyState
      title="还没有生成结果"
      description="粘贴一条链接，编辑好来源内容，点「开始创作」即可得到多条同款方案。"
    />
  </Box>
);

/** 带行动按钮的空状态。 */
export const WithAction = () => (
  <Box>
    <EmptyState
      icon="🔗"
      title="先从一条链接开始"
      description="把喜欢的内容链接粘进来，我们帮你获取灵感。"
      action={
        <Button variant="gradient" leadingIcon="✨">
          去粘贴链接
        </Button>
      }
    />
  </Box>
);
