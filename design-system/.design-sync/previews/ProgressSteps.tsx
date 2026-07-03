import * as React from "react";
import { ProgressSteps } from "@lingan/ui";

const Box: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ width: 620, maxWidth: "100%" }}>{children}</div>
);

/** 生成进行中：图片生成阶段激活，每步单独显示跳动百分比。 */
export const InProgress = () => (
  <Box>
    <ProgressSteps
      percent={62}
      steps={[
        { label: "整理来源", status: "done", message: "已读取内容", percent: 100 },
        { label: "文案创作", status: "done", message: "已生成 3 条", percent: 100 },
        { label: "图片生成", status: "active", message: "正在加工配图", percent: 48 },
        { label: "完成", status: "pending", percent: 0 },
      ]}
    />
  </Box>
);

/** 全部完成。 */
export const Completed = () => (
  <Box>
    <ProgressSteps
      percent={100}
      steps={[
        { label: "整理来源", status: "done", percent: 100 },
        { label: "文案创作", status: "done", percent: 100 },
        { label: "图片生成", status: "done", percent: 100 },
        { label: "完成", status: "done", message: "已生成 3 条", percent: 100 },
      ]}
    />
  </Box>
);

/** 刚开始：文案创作阶段激活。 */
export const Starting = () => (
  <Box>
    <ProgressSteps
      percent={22}
      steps={[
        { label: "整理来源", status: "done", percent: 100 },
        { label: "文案创作", status: "active", message: "逐字创作中", percent: 35 },
        { label: "图片生成", status: "pending", percent: 0 },
        { label: "完成", status: "pending", percent: 0 },
      ]}
    />
  </Box>
);
