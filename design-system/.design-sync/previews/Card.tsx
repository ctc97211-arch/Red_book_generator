import * as React from "react";
import { Card, LinkInput, PlatformBadge } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 520, maxWidth: "100%" }}>{children}</div>
);

/** 带步骤序号的卡片，用于分步引导。 */
export const WithStep = () => (
  <Box>
    <Card step={1} title="粘贴链接 · 获取灵感">
      <LinkInput value="" hint="支持主流内容平台" />
    </Card>
  </Box>
);

/** 标题右侧带操作区（徽标）。 */
export const WithAction = () => (
  <Box>
    <Card
      title="内容来源"
      action={<PlatformBadge platform="xiaohongshu" solid />}
    >
      <p style={{ margin: 0, color: "var(--la-ink-soft)", lineHeight: 1.8 }}>
        出租屋改造：三个小改动让家瞬间有氛围感。
      </p>
    </Card>
  </Box>
);

/** 纯内容卡片（无标题）。 */
export const Plain = () => (
  <Box>
    <Card>
      <p style={{ margin: 0, color: "var(--la-ink-soft)" }}>
        这是一张通用内容卡片，统一了圆角、边框与阴影。
      </p>
    </Card>
  </Box>
);
