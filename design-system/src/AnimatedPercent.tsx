import * as React from "react";

export type PercentSize = "sm" | "md" | "lg";
export type PercentTone = "primary" | "muted" | "success";

export interface AnimatedPercentProps {
  /** 目标百分比 0-100。 */
  value: number;
  /** 字号。 */
  size?: PercentSize;
  /** 配色。完成时可用 `success`。 */
  tone?: PercentTone;
  /** 数字从 0 跳动累加到目标值的时长（毫秒）。 */
  duration?: number;
}

/**
 * 跳动百分比。数字从 0 平滑累加到目标值，每次落定带轻微弹跳，
 * 让用户直观感到「正在运行」。用于各步骤的进度显示。
 */
export function AnimatedPercent({
  value,
  size = "md",
  tone = "primary",
  duration = 900,
}: AnimatedPercentProps) {
  const target = Math.min(100, Math.max(0, Math.round(value)));
  const [display, setDisplay] = React.useState(0);

  React.useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const from = 0;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration);
      // easeOutCubic
      const eased = 1 - Math.pow(1 - t, 3);
      setDisplay(Math.round(from + (target - from) * eased));
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);

  return (
    <span
      className={`la-percent la-percent--${size} la-percent--${tone}`}
      aria-label={`${target}%`}
    >
      <span className="la-percent__num">{display}</span>
      <span className="la-percent__sign">%</span>
    </span>
  );
}
