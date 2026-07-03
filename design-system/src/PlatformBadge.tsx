import * as React from "react";
import { platformInfo, type Platform } from "./platforms";

export interface PlatformBadgeProps
  extends React.HTMLAttributes<HTMLSpanElement> {
  /** 内容来源平台。 */
  platform: Platform | string;
  /** 实心态：用平台品牌色作背景，用于强调当前来源。 */
  solid?: boolean;
  /** 覆盖展示文案（默认使用平台中文名）。 */
  label?: string;
}

/**
 * 平台徽标。用平台品牌色的圆点 + 中文名标示内容来源
 * （小红书 / 抖音 / B站 / 快手 / 公众号 / 视频号）。
 */
export function PlatformBadge({
  platform,
  solid = false,
  label,
  className,
  style,
  ...rest
}: PlatformBadgeProps) {
  const info = platformInfo(platform);
  const classes = [
    "la-badge",
    solid ? "la-badge--solid" : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <span
      className={classes}
      style={{ ["--la-plat" as string]: info.color, ...style }}
      {...rest}
    >
      <span className="la-badge__dot" aria-hidden />
      {label ?? info.label}
    </span>
  );
}
