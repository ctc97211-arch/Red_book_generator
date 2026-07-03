import * as React from "react";
import { Field, Input, Textarea } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 320 }}>{children}</div>
);

/** 标签 + 输入框的标准字段。 */
export const WithInput = () => (
  <Box>
    <Field label="标题">
      <Input defaultValue="出租屋改造：低成本软装提升氛围感" />
    </Field>
  </Box>
);

/** 带辅助说明的多行字段。 */
export const WithTextarea = () => (
  <Box>
    <Field label="正文" hint="可以先改成你想要的口吻，再开始创作">
      <Textarea defaultValue={"三个小改动，让出租屋秒变温馨小家：\n1. 暖光灯串\n2. 一块地毯\n3. 桌面绿植"} />
    </Field>
  </Box>
);

/** 错误态：提示文案与边框转红。 */
export const ErrorState = () => (
  <Box>
    <Field label="链接" hint="没识别出平台，换一条链接试试" error>
      <Input defaultValue="https://example.com/xxxx" />
    </Field>
  </Box>
);
