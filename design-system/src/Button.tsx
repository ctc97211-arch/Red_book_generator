import * as React from "react";

export type ButtonVariant =
  | "primary"
  | "gradient"
  | "secondary"
  | "ghost";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** 视觉风格。`gradient` 用于页面主行动按钮（如「开始创作」）。 */
  variant?: ButtonVariant;
  /** 尺寸。`lg` 用于醒目的主按钮。 */
  size?: ButtonSize;
  /** 占满整行宽度。 */
  block?: boolean;
  /** 加载态：显示旋转指示并禁用点击。 */
  loading?: boolean;
  /** 按钮前的图标（emoji 或图标节点）。 */
  leadingIcon?: React.ReactNode;
}

/**
 * 主行动按钮。面向普通用户的文案（「开始创作」「一键生成」），
 * 通过 `variant` 区分主次，`gradient` 承载页面最重要的一步操作。
 */
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      variant = "primary",
      size = "md",
      block = false,
      loading = false,
      leadingIcon,
      className,
      children,
      disabled,
      ...rest
    },
    ref
  ) {
    const classes = [
      "la-btn",
      `la-btn--${variant}`,
      `la-btn--${size}`,
      block ? "la-btn--block" : "",
      className ?? "",
    ]
      .filter(Boolean)
      .join(" ");

    return (
      <button
        ref={ref}
        className={classes}
        disabled={disabled || loading}
        aria-busy={loading || undefined}
        {...rest}
      >
        {loading ? (
          <span className="la-btn__spinner" aria-hidden />
        ) : (
          leadingIcon && <span aria-hidden>{leadingIcon}</span>
        )}
        {children}
      </button>
    );
  }
);
