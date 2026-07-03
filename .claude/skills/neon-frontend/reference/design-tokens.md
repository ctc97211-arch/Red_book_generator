# 设计令牌（炫彩科技 · 并行生成版）

高保真：颜色、字号、圆角、动效时长都是最终值，可直接照抄。

## :root 变量（贴到目标 CSS 顶部）
```css
:root {
  /* 文字 */
  --ink: #eaf2ff;          /* 主文字 */
  --sub: #8fa3c8;          /* 次要文字 */
  --dim: #6d81a8;          /* 三级 / 标签 */
  /* 线条 / 玻璃 */
  --line: rgba(120, 170, 255, 0.16);
  --glass: rgba(255, 255, 255, 0.03);
  --glass-2: rgba(255, 255, 255, 0.06);
  /* 主题色 */
  --cyan: #38e0ff;
  --cyan-soft: #7fe3ff;
  --mint: #7ee8c8;
  --orange: #ff9a3d;       /* 进行中数字 */
  --gold: #ffd166;         /* 完成数字 */
  --pink: #ff4fa3;         /* 激活呼吸边框 */
  --pink-soft: #ff9ac6;
  --green: #35e6a0;
  --green-soft: #7be8bf;   /* 完成 pill */
  --radius: 18px;
}
```

## 背景
- 基础：`linear-gradient(160deg,#050a18 0%,#070f24 42%,#03060f 100%)`
- 色斑：青 `rgba(56,224,255,.24)`、粉 `rgba(255,79,163,.16)`、蓝 `rgba(96,140,255,.2)`（各自 `filter:blur(18-22px)` + `radial-gradient`）
- 网格线：`rgba(120,170,255,.06)`，`background-size:64px 64px`
- 星光：3px 圆点，青 `#38e0ff` / 橙 `#ff8a3d`，各自 2-5s 随机闪烁周期 + 随机延迟

## 文字
- 主 `#eaf2ff`；次 `#8fa3c8`；三级/标签 `#6d81a8`
- 标题渐变：`linear-gradient(90deg,#8fe9ff,#c9b8ff,#8fe9ff)`
- 总进度数字渐变：`linear-gradient(90deg,#38e0ff,#7ee8c8,#38e0ff)`
- 渐变文字做法：`background-size:300% 100%; -webkit-background-clip:text; background-clip:text; color:transparent;` + `nfGradText` 4-5s 流动 + `nfBreathe` 3-3.4s 呼吸缩放

## 状态色
- 等待中：灰蓝 `#586a8c` / pill 背景 `rgba(255,255,255,.06)`
- 进行中：青 `#7fe3ff`（pill/文字）/ 橙 `#ff9a3d`（数字）/ pill 背景 `rgba(56,224,255,.16)`
- 已完成：绿 `#7be8bf`（pill）/ 金 `#ffd166`（数字）/ pill 背景 `rgba(53,230,160,.16)`
- 当前激活呼吸边框：粉 `#ff4fa3`
- LIVE 徽标：粉 `#ff5da2` 圆点 + `#ff9ac6` 等宽文字，背景 `rgba(255,79,163,.14)`

## 吉祥物阶段配色（天线/眼灯颜色）
空闲 `#7fc8ff` → 读取 `#38e0ff` → 整理 `#c9b8ff` → 生成 `#ff9ac6` → 完成 `#7be8bf`

## 关键词云 4 色循环
| 色 | 文字 | 背景 | 边框 | 发光 |
|---|---|---|---|---|
| 青 | `#7fe3ff` | `rgba(56,224,255,.1)` | `rgba(56,224,255,.4)` | `rgba(56,224,255,.22)` |
| 粉 | `#ff9ac6` | `rgba(255,93,162,.1)` | `rgba(255,93,162,.4)` | `rgba(255,93,162,.22)` |
| 金 | `#ffd166` | `rgba(255,209,102,.08)` | `rgba(255,209,102,.38)` | `rgba(255,209,102,.2)` |
| 绿 | `#7be8bf` | `rgba(53,230,160,.09)` | `rgba(53,230,160,.38)` | `rgba(53,230,160,.2)` |

## 活动日志 4 项配色（并行任务标识）
`#c9b8ff` / `#7fe3ff` / `#ffd166` / `#ff9ac6`

## 图块 4 色占位渐变（去噪动画底色）
```
linear-gradient(135deg,#1c3a6e,#38e0ff)
linear-gradient(135deg,#3d2f6e,#ff5da2)
linear-gradient(135deg,#1c3a6e,#5b7bff)
linear-gradient(135deg,#2f3a6e,#38e0ff)
```

## 圆角 / 间距 / 字号
- 圆角：卡片 16-18px；小按钮/输入框 12-15px；pill 999px；模态框 24px；手机预览外框 20-26px；图块 9px
- 间距：面板内边距 30-34px；卡片间距 12-15px；卡片内边距 14-16px
- 字号：总进度圆环数字 30px/800；巨大百分比 18px/800；卡片标题 14.5-15px/700；正文 12-13px/400；日志/等宽 10.5-11.5px；pill 9.5-11px/600-700
- 主字体：`-apple-system,'PingFang SC','Microsoft YaHei','Segoe UI',sans-serif`
- 等宽（日志/计时/流水）：`ui-monospace,'SFMono-Regular',Menlo,monospace`

## 权重（总进度）
`overall = read*.12 + organize*.18 + write*.30 + image*.40`（也可按后端加权自定，前端展示层不要求与后端完全一致）
