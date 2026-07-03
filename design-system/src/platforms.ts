/**
 * 平台标识与展示信息。产品支持从多个内容平台的链接获取灵感来源。
 */
export type Platform =
  | "xiaohongshu"
  | "douyin"
  | "bilibili"
  | "kuaishou"
  | "wechat_article"
  | "wechat_video"
  | "unknown";

export interface PlatformInfo {
  /** 中文展示名，直接面向普通用户。 */
  label: string;
  /** 品牌色，用于徽标圆点与实心态背景。 */
  color: string;
}

export const PLATFORMS: Record<Platform, PlatformInfo> = {
  xiaohongshu: { label: "小红书", color: "#ff2e4d" },
  douyin: { label: "抖音", color: "#22242b" },
  bilibili: { label: "B站", color: "#fb7299" },
  kuaishou: { label: "快手", color: "#ff7500" },
  wechat_article: { label: "公众号", color: "#07c160" },
  wechat_video: { label: "视频号", color: "#f5a623" },
  unknown: { label: "未知来源", color: "#8a9099" },
};

export function platformInfo(p: Platform | string | undefined): PlatformInfo {
  return PLATFORMS[(p as Platform) ?? "unknown"] ?? PLATFORMS.unknown;
}
