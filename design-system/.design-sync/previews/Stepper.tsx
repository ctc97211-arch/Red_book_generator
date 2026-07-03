import * as React from "react";
import { Stepper } from "@lingan/ui";

/** 选择生成几条内容（受控 1-10）。 */
export const Count = () => {
  const [n, setN] = React.useState(3);
  return (
    <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
      <span style={{ fontSize: 13, color: "var(--la-muted)", fontWeight: 700 }}>
        生成条数
      </span>
      <Stepper value={n} onChange={setN} min={1} max={10} />
    </div>
  );
};

/** 达到上限时 + 按钮禁用。 */
export const AtMax = () => <Stepper value={10} min={1} max={10} />;
