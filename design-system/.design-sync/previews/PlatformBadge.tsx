import * as React from "react";
import { PlatformBadge } from "@lingan/ui";

const Row: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
    {children}
  </div>
);

/** 六大内容平台，各用品牌色圆点标识。 */
export const AllPlatforms = () => (
  <Row>
    <PlatformBadge platform="xiaohongshu" />
    <PlatformBadge platform="douyin" />
    <PlatformBadge platform="bilibili" />
    <PlatformBadge platform="kuaishou" />
    <PlatformBadge platform="wechat_article" />
    <PlatformBadge platform="wechat_video" />
  </Row>
);

/** 实心态，用平台品牌色强调当前来源。 */
export const Solid = () => (
  <Row>
    <PlatformBadge platform="xiaohongshu" solid />
    <PlatformBadge platform="bilibili" solid />
    <PlatformBadge platform="wechat_article" solid />
  </Row>
);

/** 未识别来源的兜底样式。 */
export const Unknown = () => <PlatformBadge platform="unknown" />;
