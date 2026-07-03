import * as React from "react";

export interface FieldProps extends React.HTMLAttributes<HTMLLabelElement> {
  /** 字段标签。 */
  label: string;
  /** 辅助说明或错误提示。 */
  hint?: string;
  /** 错误态：标签控件与提示转为红色。 */
  error?: boolean;
  /** 表单控件（Input / Textarea / Select 等）。 */
  children: React.ReactNode;
}

/**
 * 表单字段容器：统一「标签 + 控件 + 提示」的排版与间距，
 * 供来源编辑区和各类选项使用。
 */
export function Field({
  label,
  hint,
  error = false,
  className,
  children,
  ...rest
}: FieldProps) {
  const classes = [
    "la-field",
    error ? "la-field--error" : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");
  return (
    <label className={classes} {...rest}>
      <span className="la-field__label">{label}</span>
      {children}
      {hint && <span className="la-field__hint">{hint}</span>}
    </label>
  );
}

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

/** 单行输入框，样式与设计系统统一。 */
export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  function Input({ className, ...rest }, ref) {
    return (
      <input
        ref={ref}
        className={["la-input", className ?? ""].filter(Boolean).join(" ")}
        {...rest}
      />
    );
  }
);

export type TextareaProps =
  React.TextareaHTMLAttributes<HTMLTextAreaElement>;

/** 多行文本框，用于正文等长文本编辑。 */
export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  TextareaProps
>(function Textarea({ className, ...rest }, ref) {
  return (
    <textarea
      ref={ref}
      className={["la-textarea", className ?? ""].filter(Boolean).join(" ")}
      {...rest}
    />
  );
});
