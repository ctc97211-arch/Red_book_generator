import * as React from "react";
import { AnimatedPercent } from "./AnimatedPercent";

export interface GeneratingImageProps {
  /** 生成进度 0-100，显示为跳动百分比。 */
  percent?: number;
  /** 状态文案。 */
  label?: string;
  /** 生成完成后展示的图片地址；提供后停止加工动画。 */
  src?: string;
  /** 是否已完成（无 src 时也可用于收尾）。 */
  done?: boolean;
}

/**
 * 图片生成占位。生成过程中显示扫描线 + 微光 + 旋转指示 + 跳动百分比，
 * 让用户明确感到「图片正在加工」；完成后淡出为最终图片。
 */
export function GeneratingImage({
  percent = 0,
  label = "正在生成配图",
  src,
  done = false,
}: GeneratingImageProps) {
  const finished = done || !!src;
  return (
    <div className={`la-genimg${finished ? " la-genimg--done" : ""}`}>
      {src ? (
        <img className="la-genimg__img" src={src} alt="" />
      ) : (
        <>
          {!finished && <div className="la-genimg__scan" />}
          <div className="la-genimg__body">
            {!finished && <div className="la-genimg__spinner" aria-hidden />}
            <div className="la-genimg__label">{label}</div>
            {!finished && (
              <AnimatedPercent value={percent} size="md" />
            )}
          </div>
        </>
      )}
    </div>
  );
}
