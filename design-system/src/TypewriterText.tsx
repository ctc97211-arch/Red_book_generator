import * as React from "react";

export interface TypewriterTextProps {
  /** 要逐字打出的文本，支持换行。 */
  text: string;
  /** 每个字之间的间隔（毫秒）。 */
  speed?: number;
  /** 是否显示闪烁光标。 */
  caret?: boolean;
  /** 文本字号（CSS 值，如 "16px"）。 */
  fontSize?: string;
}

/**
 * 打字机文本。文字逐字跳入并带闪烁光标，营造「正在创作文案」的动态感。
 * 用纯 CSS 逐字动画实现：挂载即开始打字，动画结束后稳定显示完整文本。
 */
export function TypewriterText({
  text,
  speed = 32,
  caret = true,
  fontSize,
}: TypewriterTextProps) {
  const chars = React.useMemo(() => Array.from(text), [text]);
  return (
    <div className="la-typewriter" style={fontSize ? { fontSize } : undefined}>
      {chars.map((ch, i) =>
        ch === "\n" ? (
          <br key={i} />
        ) : (
          <span
            key={i}
            className="la-typewriter__char"
            style={{ animationDelay: `${i * speed}ms` }}
          >
            {ch === " " ? " " : ch}
          </span>
        )
      )}
      {caret && (
        <span
          className="la-typewriter__caret"
          style={{ animationDelay: `${chars.length * speed}ms` }}
          aria-hidden
        />
      )}
    </div>
  );
}
