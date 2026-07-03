import * as React from "react";

export interface SegmentOption {
  /** 选项值。 */
  value: string;
  /** 展示文案。 */
  label: string;
}

export interface SegmentedControlProps {
  /** 可选项列表。 */
  options: SegmentOption[];
  /** 当前选中值（受控）。 */
  value: string;
  /** 选择回调。 */
  onChange?: (value: string) => void;
  /** 无障碍标签。 */
  "aria-label"?: string;
}

/**
 * 分段选择器。用于「生成类型」「语气」等少量互斥选项的挑选，
 * 比下拉框更直观，适合不熟悉操作的用户。
 */
export function SegmentedControl({
  options,
  value,
  onChange,
  "aria-label": ariaLabel,
}: SegmentedControlProps) {
  return (
    <div className="la-segment" role="group" aria-label={ariaLabel}>
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          className="la-segment__item"
          aria-pressed={opt.value === value}
          onClick={() => onChange?.(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
