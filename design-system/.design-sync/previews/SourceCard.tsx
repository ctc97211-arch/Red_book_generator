import * as React from "react";
import { SourceCard, Button } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 420, maxWidth: "100%" }}>{children}</div>
);

/** 从链接获取到的灵感来源概览。 */
export const Default = () => (
  <Box>
    <SourceCard
      content={{
        platform: "xiaohongshu",
        author: "小满的家",
        title: "出租屋改造：200 块提升氛围感",
        body: "三个小改动，让租来的房子秒变温馨小家：暖光灯串、一块地毯、桌面绿植。",
        tags: ["租房好物", "出租屋改造", "氛围感"],
      }}
    />
  </Box>
);

/** 带操作按钮（编辑来源）。 */
export const WithAction = () => (
  <Box>
    <SourceCard
      action={
        <Button variant="ghost" size="sm">
          编辑
        </Button>
      }
      content={{
        platform: "bilibili",
        author: "数码测评君",
        title: "百元耳机横评：这几款真的香",
        body: "实测五款百元真无线耳机，从音质、延迟到佩戴感一次说清。",
        tags: ["数码", "耳机", "测评"],
      }}
    />
  </Box>
);
