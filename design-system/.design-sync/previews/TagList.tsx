import * as React from "react";
import { TagList } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 360 }}>{children}</div>
);

/** 一组话题标签。 */
export const Default = () => (
  <Box>
    <TagList tags={["租房好物", "出租屋改造", "氛围感", "省钱攻略", "家居"]} />
  </Box>
);

/** 可删除的标签组，用于来源编辑。 */
export const Editable = () => (
  <Box>
    <TagList tags={["租房", "好物分享", "干货"]} onRemove={() => {}} />
  </Box>
);
