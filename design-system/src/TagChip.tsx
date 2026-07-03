import * as React from "react";

export interface TagChipProps extends React.HTMLAttributes<HTMLSpanElement> {
  /** 标签文本。 */
  label: string;
  /** 中性配色（灰底）而非品牌色。 */
  neutral?: boolean;
  /** 传入后显示删除按钮并在点击时回调。 */
  onRemove?: () => void;
}

/**
 * 标签胶囊。用于来源标签与生成结果的话题标签，支持可删除态。
 */
export function TagChip({
  label,
  neutral = false,
  onRemove,
  className,
  ...rest
}: TagChipProps) {
  const classes = [
    "la-chip",
    neutral ? "la-chip--neutral" : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <span className={classes} {...rest}>
      {label}
      {onRemove && (
        <button
          type="button"
          className="la-chip__remove"
          aria-label={`移除 ${label}`}
          onClick={onRemove}
        >
          ✕
        </button>
      )}
    </span>
  );
}

export interface TagListProps {
  /** 标签数组。 */
  tags: string[];
  /** 中性配色。 */
  neutral?: boolean;
  /** 提供后每个标签可删除。 */
  onRemove?: (tag: string, index: number) => void;
}

/** 标签组：横向流式排列多个 TagChip。 */
export function TagList({ tags, neutral, onRemove }: TagListProps) {
  return (
    <div className="la-chips">
      {tags.map((t, i) => (
        <TagChip
          key={`${t}-${i}`}
          label={t}
          neutral={neutral}
          onRemove={onRemove ? () => onRemove(t, i) : undefined}
        />
      ))}
    </div>
  );
}
