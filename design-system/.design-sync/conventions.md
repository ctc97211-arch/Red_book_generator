# 灵感改编 · 启发创作 —— 设计系统使用约定

面向普通用户的「一键内容生成」产品前端。核心流程：**粘贴一条内容链接 →
获取灵感来源 → 编辑来源内容 → 一键生成多条同款方案 → 复制/采用**。

> 文案红线：面向用户的界面**不要**出现「仿写 / 裂变 / 抓取 / 提取」等技术或
> 敏感字样。统一用「获取灵感 / 开始创作 / 一键生成 / 内容来源 / 生成结果」这类
> 友好说法。

## 引入与包裹

1. 必须引入一次样式（设计令牌 + 组件类都在这里）：`import "@lingan/ui/styles.css"`。
2. 把页面内容包在一个带 `className="la-root"` 的容器里 —— 它提供字体栈与基础排版；
   不包裹时组件仍可用，但字体会回退到浏览器默认。
3. 组件从库中直接引入：`import { Button, LinkInput, ... } from "@lingan/ui"`。

## 样式取向：设计令牌（CSS 变量）

本系统**不用工具类**（没有 Tailwind）。组件自带样式；你自己的布局 glue 一律用
`var(--la-*)` 令牌，不要写死颜色/间距，这样才与品牌一致。常用令牌：

- 品牌色：`--la-primary` `--la-primary-strong` `--la-primary-soft`
  `--la-accent`，渐变 `--la-brand-gradient`（主行动按钮/进度条用它）。
- 文字/中性：`--la-ink` `--la-ink-soft` `--la-muted` `--la-bg`
  `--la-surface` `--la-surface-soft` `--la-line`。
- 语义色：`--la-success` `--la-warn` `--la-danger`（各有 `*-soft` 浅底）。
- 圆角：`--la-radius-sm|md|lg|pill`；阴影：`--la-shadow-sm|md|lg`。
- 间距：`--la-space-1..8`（4/8/12/16/20/24/32）。
- 字号：`--la-text-xs..2xl`；字重：`--la-weight-normal|medium|bold`。

真源就是这一份样式表：`_ds/<folder>/styles.css`（内部 `@import "./_ds_bundle.css"`
即全部组件类）。要精修样式先读它。

## 组件清单（都在 `window.LinganUI` / `@lingan/ui`）

- **LinkInput** — 第一步的链接粘贴条（图标 + 输入框 + 渐变主按钮），`hint` 里可放
  平台徽标。行动按钮默认「获取灵感」。
- **PlatformBadge** — 平台徽标，`platform` 取 `xiaohongshu|douyin|bilibili|
  kuaishou|wechat_article|wechat_video|unknown`，`solid` 用品牌色强调当前来源。
- **SourceCard** — 「内容来源」卡：展示获取到的 平台/标题/正文/标签/配图。
- **Field / Input / Textarea** — 表单字段容器与输入控件（`error` 错误态）。
- **SegmentedControl** — 少量互斥选项的分段选择（生成类型、语气），比下拉更直观。
- **Stepper** — 数量步进器（生成几条，1-10）。
- **Button** — 行动按钮，`variant="gradient"` 承载页面最重要的一步（「开始创作」），
  另有 `primary|secondary|ghost`，`size="sm|md|lg"`，`loading` `block` `leadingIcon`。
- **ProgressSteps** — 分阶段进度（整理来源 → 正在创作 → 配图 → 完成）+ 顶部进度条。
- **ResultCard** — 单条生成结果（封面/标题/正文/标签 + 复制/采用）。
- **Card** — 通用容器，`step` 传序号做分步引导，`action` 放标题右侧内容。
- **TagChip / TagList** — 话题标签（`onRemove` 变可删除态）。
- **EmptyState** — 空状态友好引导（`icon` `title` `description` `action`）。

## 一个组合示例

```tsx
import { Card, LinkInput, PlatformBadge, Button } from "@lingan/ui";
import "@lingan/ui/styles.css";

<div className="la-root" style={{ display: "grid", gap: "var(--la-space-5)" }}>
  <Card step={1} title="粘贴链接 · 获取灵感">
    <LinkInput
      value={url}
      onValueChange={setUrl}
      onSubmit={fetchSource}
      hint={<span>支持 小红书 / 抖音 / B站 / 快手 / 公众号 / 视频号</span>}
    />
  </Card>

  <Button variant="gradient" size="lg" block leadingIcon="✨" onClick={run}>
    一键生成同款内容
  </Button>
</div>;
```
