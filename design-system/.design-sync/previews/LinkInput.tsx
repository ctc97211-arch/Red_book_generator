import * as React from "react";
import { LinkInput, PlatformBadge } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 520, maxWidth: "100%" }}>{children}</div>
);

/** 产品第一步：粘贴链接、一键获取灵感。 */
export const Default = () => (
  <Box>
    <LinkInput
      value=""
      hint={<span>支持 小红书 / 抖音 / B站 / 快手 / 公众号 / 视频号</span>}
    />
  </Box>
);

/** 已填入链接、并识别出来源平台。 */
export const Filled = () => (
  <Box>
    <LinkInput
      value="https://www.xiaohongshu.com/explore/abc123"
      hint={
        <span style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
          已识别来源 <PlatformBadge platform="xiaohongshu" />
        </span>
      }
    />
  </Box>
);

/** 获取中的加载态。 */
export const Loading = () => (
  <Box>
    <LinkInput value="https://v.douyin.com/xxxx" loading hint="正在读取内容…" />
  </Box>
);
