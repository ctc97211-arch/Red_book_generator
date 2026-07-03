import * as React from "react";
import { Button } from "./Button";
import { TagList } from "./TagChip";

export interface ResultContent {
  /** 生成标题。 */
  title?: string;
  /** 生成正文。 */
  body?: string;
  /** 话题标签。 */
  tags?: string[];
  /** 封面图链接。 */
  cover?: string;
}

export interface ResultCardProps {
  /** 生成的内容。 */
  content: ResultContent;
  /** 序号（如「方案 1」）。 */
  index?: number;
  /** 复制按钮回调。 */
  onCopy?: () => void;
  /** 采用 / 收藏按钮回调（可选）。 */
  onUse?: () => void;
}

/**
 * 生成结果卡片。展示一条生成好的内容（封面、标题、正文、标签），
 * 附「复制」「采用」操作，方便用户对比多个方案后择优使用。
 */
export function ResultCard({
  content,
  index,
  onCopy,
  onUse,
}: ResultCardProps) {
  const { title, body, tags = [], cover } = content;
  return (
    <div className="la-result">
      <div className="la-result__head">
        <span className="la-result__index">
          {index != null ? `方案 ${index}` : "生成结果"}
        </span>
      </div>
      {cover && <img className="la-result__cover" src={cover} alt="" />}
      {title && <h3 className="la-result__title">{title}</h3>}
      {body && <p className="la-result__body">{body}</p>}
      {tags.length > 0 && <TagList tags={tags} />}
      <div className="la-result__foot">
        <Button variant="ghost" size="sm" onClick={onCopy}>
          复制文案
        </Button>
        {onUse && (
          <Button variant="secondary" size="sm" onClick={onUse}>
            采用这条
          </Button>
        )}
      </div>
    </div>
  );
}
