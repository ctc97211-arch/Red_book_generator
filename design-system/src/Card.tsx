import * as React from "react";

export interface CardProps
  extends Omit<React.HTMLAttributes<HTMLDivElement>, "title"> {
  /** 卡片标题。 */
  title?: React.ReactNode;
  /** 步骤序号。传入后在标题前显示渐变圆形序号。 */
  step?: number;
  /** 标题右侧的附加内容（徽标、说明等）。 */
  action?: React.ReactNode;
}

/**
 * 内容卡片。设计系统的通用容器，统一圆角、边框、阴影与标题排版，
 * 可选步骤序号用于分步引导流程。
 */
export function Card({
  title,
  step,
  action,
  className,
  children,
  ...rest
}: CardProps) {
  return (
    <div
      className={["la-card", className ?? ""].filter(Boolean).join(" ")}
      {...rest}
    >
      {(title || action) && (
        <div className="la-card__title">
          {step != null && <span className="la-card__step">{step}</span>}
          <span style={{ flex: 1 }}>{title}</span>
          {action}
        </div>
      )}
      {children}
    </div>
  );
}
