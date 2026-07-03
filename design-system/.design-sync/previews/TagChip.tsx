import * as React from "react";
import { TagChip } from "@lingan/ui";

const Row: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
    {children}
  </div>
);

/** 品牌色标签。 */
export const Default = () => (
  <Row>
    <TagChip label="租房好物" />
    <TagChip label="出租屋改造" />
    <TagChip label="氛围感" />
  </Row>
);

/** 中性配色标签。 */
export const Neutral = () => (
  <Row>
    <TagChip label="小红书" neutral />
    <TagChip label="家居" neutral />
  </Row>
);

/** 可删除态：编辑标签时使用。 */
export const Removable = () => (
  <Row>
    <TagChip label="租房" onRemove={() => {}} />
    <TagChip label="好物分享" onRemove={() => {}} />
  </Row>
);
