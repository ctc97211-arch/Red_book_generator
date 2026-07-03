// 灵感改编 · 启发创作 —— 组件设计系统入口
// 使用前请 `import "@lingan/ui/styles.css"` 引入设计系统样式。

export { Button } from "./Button";
export type { ButtonProps, ButtonVariant, ButtonSize } from "./Button";

export { PlatformBadge } from "./PlatformBadge";
export type { PlatformBadgeProps } from "./PlatformBadge";

export { Field, Input, Textarea } from "./Field";
export type { FieldProps, InputProps, TextareaProps } from "./Field";

export { LinkInput } from "./LinkInput";
export type { LinkInputProps } from "./LinkInput";

export { TagChip, TagList } from "./TagChip";
export type { TagChipProps, TagListProps } from "./TagChip";

export { SegmentedControl } from "./SegmentedControl";
export type {
  SegmentedControlProps,
  SegmentOption,
} from "./SegmentedControl";

export { Stepper } from "./Stepper";
export type { StepperProps } from "./Stepper";

export { Card } from "./Card";
export type { CardProps } from "./Card";

export { SourceCard } from "./SourceCard";
export type { SourceCardProps, SourceContent } from "./SourceCard";

export { ProgressSteps } from "./ProgressSteps";
export type {
  ProgressStepsProps,
  ProgressStep,
  StepStatus,
} from "./ProgressSteps";

export { AnimatedPercent } from "./AnimatedPercent";
export type {
  AnimatedPercentProps,
  PercentSize,
  PercentTone,
} from "./AnimatedPercent";

export { TypewriterText } from "./TypewriterText";
export type { TypewriterTextProps } from "./TypewriterText";

export { GeneratingImage } from "./GeneratingImage";
export type { GeneratingImageProps } from "./GeneratingImage";

export { ResultCard } from "./ResultCard";
export type { ResultCardProps, ResultContent } from "./ResultCard";

export { EmptyState } from "./EmptyState";
export type { EmptyStateProps } from "./EmptyState";

export { PLATFORMS, platformInfo } from "./platforms";
export type { Platform, PlatformInfo } from "./platforms";
