import * as React from "react";
import { PlatformBadge } from "./PlatformBadge";
import { TagList } from "./TagChip";
import type { Platform } from "./platforms";

export interface SourceContent {
  /** 来源平台。 */
  platform: Platform | string;
  /** 标题。 */
  title?: string;
  /** 正文 / 口播 / 摘要。 */
  body?: string;
  /** 话题标签。 */
  tags?: string[];
  /** 配图链接。 */
  images?: string[];
  /** 作者。 */
  author?: string;
}

export interface SourceCardProps {
  /** 灵感来源内容。 */
  content: SourceContent;
  /** 右上角操作区（如「编辑」按钮）。 */
  action?: React.ReactNode;
}

/**
 * 灵感来源卡片。展示从链接获取到的内容概览（平台、标题、正文、
 * 标签、配图），作为后续创作的参考。面向用户称为「内容来源」。
 */
export function SourceCard({ content, action }: SourceCardProps) {
  const { platform, title, body, tags = [], images = [], author } = content;
  return (
    <div className="la-source">
      <div className="la-source__head">
        <PlatformBadge platform={platform} solid />
        {action}
      </div>
      {title && (
        <div style={{ fontSize: 16, fontWeight: 800, lineHeight: 1.4 }}>
          {title}
        </div>
      )}
      {author && (
        <div style={{ fontSize: 12, color: "var(--la-muted)" }}>
          @{author}
        </div>
      )}
      {body && (
        <div
          style={{
            fontSize: 14,
            lineHeight: 1.8,
            color: "var(--la-ink-soft)",
            whiteSpace: "pre-wrap",
          }}
        >
          {body}
        </div>
      )}
      {tags.length > 0 && <TagList tags={tags} />}
      {images.length > 0 && (
        <div className="la-source__thumbs">
          {images.slice(0, 6).map((src, i) => (
            <img
              key={i}
              className="la-source__thumb"
              src={src}
              alt=""
              loading="lazy"
            />
          ))}
        </div>
      )}
    </div>
  );
}
