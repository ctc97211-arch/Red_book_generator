import * as React from "react";

export interface StepperProps {
  /** 当前数值（受控）。 */
  value: number;
  /** 数值变化回调。 */
  onChange?: (value: number) => void;
  /** 最小值。 */
  min?: number;
  /** 最大值。 */
  max?: number;
  /** 步进。 */
  step?: number;
}

/**
 * 数量步进器。用于选择「生成几条」，加减按钮比手动输入更省心。
 */
export function Stepper({
  value,
  onChange,
  min = 1,
  max = 10,
  step = 1,
}: StepperProps) {
  const clamp = (n: number) => Math.min(max, Math.max(min, n));
  return (
    <div className="la-stepper">
      <button
        type="button"
        className="la-stepper__btn"
        aria-label="减少"
        disabled={value <= min}
        onClick={() => onChange?.(clamp(value - step))}
      >
        −
      </button>
      <span className="la-stepper__value" aria-live="polite">
        {value}
      </span>
      <button
        type="button"
        className="la-stepper__btn"
        aria-label="增加"
        disabled={value >= max}
        onClick={() => onChange?.(clamp(value + step))}
      >
        +
      </button>
    </div>
  );
}
