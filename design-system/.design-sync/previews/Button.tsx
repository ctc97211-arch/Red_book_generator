import * as React from "react";
import { Button } from "@lingan/ui";

const Row: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
    {children}
  </div>
);

/** 页面主行动按钮 —— 引导用户完成最重要的一步。 */
export const PrimaryAction = () => (
  <Button variant="gradient" size="lg" leadingIcon="✨">
    开始创作
  </Button>
);

/** 四种视觉风格，按重要性区分主次。 */
export const Variants = () => (
  <Row>
    <Button variant="primary">一键生成</Button>
    <Button variant="secondary">采用这条</Button>
    <Button variant="ghost">复制文案</Button>
    <Button variant="gradient">开始创作</Button>
  </Row>
);

/** 三种尺寸。 */
export const Sizes = () => (
  <Row>
    <Button size="sm">小</Button>
    <Button size="md">中</Button>
    <Button size="lg">大</Button>
  </Row>
);

/** 加载态与禁用态。 */
export const States = () => (
  <Row>
    <Button variant="gradient" loading>
      正在创作
    </Button>
    <Button disabled>暂不可用</Button>
  </Row>
);

/** 占满整行的主按钮，用于卡片底部。 */
export const FullWidth = () => (
  <div style={{ width: 280 }}>
    <Button variant="gradient" size="lg" block leadingIcon="✨">
      一键生成同款内容
    </Button>
  </div>
);
