import * as React from "react";

export interface EmptyStateProps {
  /** 图标（emoji 或节点）。 */
  icon?: React.ReactNode;
  /** 主标题。 */
  title: string;
  /** 说明文案。 */
  description?: string;
  /** 行动区（按钮等）。 */
  action?: React.ReactNode;
}

/**
 * 空状态。在还没有内容时给出友好引导，告诉用户下一步该做什么，
 * 避免面向新手用户的界面出现空白。
 */
export function EmptyState({
  icon = "✨",
  title,
  description,
  action,
}: EmptyStateProps) {
  return (
    <div className="la-empty">
      <span className="la-empty__icon" aria-hidden>
        {icon}
      </span>
      <p className="la-empty__title">{title}</p>
      {description && <p className="la-empty__desc">{description}</p>}
      {action}
    </div>
  );
}
