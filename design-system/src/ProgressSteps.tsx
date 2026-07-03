import * as React from "react";
import { AnimatedPercent } from "./AnimatedPercent";

export type StepStatus = "pending" | "active" | "done";

export interface ProgressStep {
  /** 阶段标题（如「整理来源」「文案创作」「图片生成」「完成」）。 */
  label: string;
  /** 当前阶段状态。 */
  status: StepStatus;
  /** 阶段说明文案。 */
  message?: string;
  /** 该阶段的进度百分比（0-100），以跳动数字显示。 */
  percent?: number;
}

export interface ProgressStepsProps {
  /** 阶段列表。 */
  steps: ProgressStep[];
  /** 总进度百分比（0-100），驱动顶部进度条。 */
  percent?: number;
}

/**
 * 分阶段进度。以「整理来源 → 文案创作 → 图片生成 → 完成」的阶段卡片
 * 呈现，顶部进度条带流光，**每个阶段单独显示跳动百分比**，激活阶段图标
 * 会脉冲，让用户清楚感到项目正在运行。
 */
export function ProgressSteps({ steps, percent = 0 }: ProgressStepsProps) {
  return (
    <div className="la-progress">
      <div className="la-progress__bar">
        <div
          className="la-progress__fill"
          style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
        />
      </div>
      <div className="la-progress__steps">
        {steps.map((s, i) => {
          const pct =
            s.percent != null
              ? s.percent
              : s.status === "done"
              ? 100
              : s.status === "pending"
              ? 0
              : undefined;
          return (
            <div
              key={i}
              className={[
                "la-progress__step",
                s.status === "active" ? "la-progress__step--active" : "",
                s.status === "done" ? "la-progress__step--done" : "",
              ]
                .filter(Boolean)
                .join(" ")}
            >
              <div className="la-progress__step-head">
                <span className="la-progress__step-icon">
                  {s.status === "done" ? "✓" : i + 1}
                </span>
                {pct != null && (
                  <AnimatedPercent
                    value={pct}
                    size="sm"
                    tone={
                      s.status === "done"
                        ? "success"
                        : s.status === "pending"
                        ? "muted"
                        : "primary"
                    }
                  />
                )}
              </div>
              <span className="la-progress__step-label">{s.label}</span>
              {s.message && (
                <span className="la-progress__step-msg">{s.message}</span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
