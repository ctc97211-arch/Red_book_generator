import * as React from "react";
import { Button } from "./Button";

export interface LinkInputProps {
  /** 当前链接值（受控）。 */
  value: string;
  /** 链接变化回调。 */
  onValueChange?: (value: string) => void;
  /** 点击行动按钮（获取灵感）时触发。 */
  onSubmit?: (value: string) => void;
  /** 输入框占位文案。 */
  placeholder?: string;
  /** 行动按钮文案。 */
  submitLabel?: string;
  /** 底部提示文案（如支持的平台）。 */
  hint?: React.ReactNode;
  /** 加载态。 */
  loading?: boolean;
}

/**
 * 链接粘贴条。产品的第一步：用户粘贴一条内容链接，点击行动按钮
 * 即可获取灵感来源。整合了图标、输入框与主按钮。
 */
export function LinkInput({
  value,
  onValueChange,
  onSubmit,
  placeholder = "粘贴 小红书 / 抖音 / B站 / 公众号 / 视频号 链接…",
  submitLabel = "获取灵感",
  hint,
  loading = false,
}: LinkInputProps) {
  return (
    <div className="la-linkinput">
      <div className="la-linkinput__bar">
        <span className="la-linkinput__icon" aria-hidden>
          🔗
        </span>
        <input
          className="la-linkinput__input"
          type="text"
          value={value}
          placeholder={placeholder}
          onChange={(e) => onValueChange?.(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") onSubmit?.(value);
          }}
        />
        <Button
          variant="gradient"
          loading={loading}
          onClick={() => onSubmit?.(value)}
        >
          {submitLabel}
        </Button>
      </div>
      {hint && <div className="la-linkinput__hint">{hint}</div>}
    </div>
  );
}
