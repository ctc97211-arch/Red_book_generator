import * as React from "react";
import { SegmentedControl } from "@lingan/ui";

const contentTypes = [
  { value: "xiaohongshu", label: "小红书" },
  { value: "video", label: "视频号" },
  { value: "official", label: "公众号" },
  { value: "douyin", label: "抖音" },
  { value: "bilibili", label: "B站" },
];

/** 生成类型选择（受控，展示选中态）。 */
export const ContentType = () => {
  const [v, setV] = React.useState("xiaohongshu");
  return (
    <SegmentedControl
      aria-label="生成类型"
      options={contentTypes}
      value={v}
      onChange={setV}
    />
  );
};

/** 语气选择。 */
export const Tone = () => {
  const [v, setV] = React.useState("种草");
  return (
    <SegmentedControl
      aria-label="语气"
      options={[
        { value: "种草", label: "真诚种草" },
        { value: "测评", label: "专业测评" },
        { value: "搞笑", label: "轻松搞笑" },
        { value: "共鸣", label: "情绪共鸣" },
      ]}
      value={v}
      onChange={setV}
    />
  );
};
