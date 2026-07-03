import * as React from "react";
import { AnimatedPercent } from "@lingan/ui";

const Row: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div style={{ display: "flex", gap: 24, alignItems: "baseline" }}>
    {children}
  </div>
);

/** 三种字号的跳动百分比。 */
export const Sizes = () => (
  <Row>
    <AnimatedPercent value={42} size="sm" />
    <AnimatedPercent value={68} size="md" />
    <AnimatedPercent value={91} size="lg" />
  </Row>
);

/** 不同状态配色：进行中（蓝）、等待（灰）、完成（绿）。 */
export const Tones = () => (
  <Row>
    <AnimatedPercent value={55} size="md" tone="primary" />
    <AnimatedPercent value={0} size="md" tone="muted" />
    <AnimatedPercent value={100} size="md" tone="success" />
  </Row>
);
