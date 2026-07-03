---
name: neon-frontend
description: 把任意网页/前端做成「炫彩科技 · 并行生成 + 吉祥物」深色霓虹风格——深蓝黑循环动态背景、发光渐变+呼吸缩放的标题、旋转圆环总进度、LIVE 计时、逐字打字机文案、AI 图片加工/去噪动画、跳动百分比、随阶段换灯光的吉祥物、终端日志、关键词云、结果卡片墙+详情弹窗。当用户说「用这个前端风格 / 霓虹科技风 / 并行生成风格 / neon UI / 发光渐变界面 / 要动态感的前端 / 打字机+图片加工动画 / 跳动百分比进度」时使用；也用于给带「处理进度/生成过程」的界面做有陪伴感、动态感的可视化。
---

# neon-frontend：炫彩科技 · 动态进度前端风格

## 用途
一套可直接复用的**纯 HTML/CSS/JS（零依赖）** 深色霓虹前端视觉与交互语言。把它套到任意页面上，就能得到用户反复要求的那几个"动态感"效果：

1. **循环变化的动态背景**（色斑漂浮 + 网格平移 + 星光闪烁 + 色相呼吸），空闲时也一直在动。
2. **发光渐变文字**：标题/大数字用渐变流动 + 轻微呼吸缩放（"文字渐变色 + 大小随颜色微微变化"）。
3. **跳动百分比**：数字缓动逼近目标，不生硬跳变；等待灰 / 进行中橙 / 完成金三态发光。
4. **逐字打字机文案**：字符弹入回弹 + 闪烁光标。
5. **AI 图片加工动画**：噪点 + 斜向扫光 + `步数/28` 去噪计数，就绪后淡入真图。
6. **陪伴元素**：随阶段换灯光颜色的 CSS 吉祥物、LIVE 计时徽标、旋转圆环总进度、终端滚动日志、关键词云、技术流水条。

这是**单一真源**：所有令牌、动画、结构都在本目录 `reference/` 下定义一次，套用时从这里复制，改风格只改这里。

## 何时用 / 不用
- **用**：需要"看起来在真实运转、有动态陪伴感"的界面——生成器、处理流水线、Dashboard、Loading/进度页、AI 工具前端。
- **不用**：需要浅色/极简/品牌固定色的界面；或纯静态内容页（这套的价值在动效）。

## 如何套用（给 coding agent 的步骤）
1. **读令牌**：先读 [reference/design-tokens.md](reference/design-tokens.md)，把 `:root` 变量放进目标 CSS 顶部。
2. **贴核心样式**：把 [reference/style-core.css](reference/style-core.css) 整体并入项目 CSS（含全部 `@keyframes` 与可复用组件类：背景层、渐变文字、圆环、卡片、pill、关键词云、图块、吉祥物、终端、流水条、模态框、toast）。
3. **搭结构**：参照 [reference/html-skeleton.html](reference/html-skeleton.html) 的骨架——固定背景层 `.bg` + 主体（左输入面板 / 右阶段区）+ 模态框。按需增删阶段区。
4. **接交互**：把 [reference/interactions.js](reference/interactions.js) 里需要的函数复制进去——`spawnTwinkles`（背景星光）、`Typewriter`（打字机）、`BouncingPercent`（跳动数字）、`ImageTileEngine`（图片去噪动画）、`ElapsedClock`（LIVE 计时）、`macro` 状态机骨架。它们不依赖框架，可单独取用。
5. **对接数据**：把真实进度/文本/图片 URL 喂给这些引擎；**动画封顶 96%，只有真实完成信号才补到 100%**，避免"进度条骗人"。
6. **验证**：用浏览器预览逐个阶段截图确认（背景在动、标题渐变呼吸、百分比跳动、打字机、图块加工、结果墙、弹窗）。

## 关键设计约束（务必遵守）
- **动效在空闲态也要播**：页面一打开背景、吉祥物、呼吸文字就要有生命感，别等用户点击才开始。
- **别撒谎的进度**：视觉可以先跑，但真实完成前不要显示 100%（用 `min(96, …)` 封顶，完成由真实信号触发）。
- **无障碍**：加 `@media (prefers-reduced-motion: reduce){ *{animation:none!important} }`。
- **`[hidden]` 陷阱**：给了 `display:flex/grid` 的元素，`hidden` 会失效，必须补 `.x[hidden]{display:none}`。
- **性能**：动画走 `transform`/`opacity`/`background-position`；大色斑用 `filter:blur` + `radial-gradient`，别用 JS 每帧重排。

## 设计令牌速查（完整见 reference/design-tokens.md）
- 背景：`linear-gradient(160deg,#050a18,#070f24 42%,#03060f)`；色斑 青`rgba(56,224,255,.24)`/粉`rgba(255,79,163,.16)`/蓝`rgba(96,140,255,.2)`；网格 `rgba(120,170,255,.06)` 64px。
- 文字：主 `#eaf2ff` / 次 `#8fa3c8` / 三级 `#6d81a8`；标题渐变 `linear-gradient(90deg,#8fe9ff,#c9b8ff,#8fe9ff)`；数字渐变 `linear-gradient(90deg,#38e0ff,#7ee8c8,#38e0ff)`。
- 状态：进行中 青`#7fe3ff`/橙`#ff9a3d`；完成 绿`#7be8bf`/金`#ffd166`；激活呼吸边框 粉`#ff4fa3`；LIVE 粉`#ff5da2`。
- 圆角 16-18px（卡片）/ 999px（pill）/ 24px（模态框）；等宽字体用于日志/计时/技术流水。

## 参考文件
- `reference/design-tokens.md` —— 全部颜色/字号/圆角/间距令牌 + `:root` 变量。
- `reference/style-core.css` —— 可直接并入的核心样式与全部关键帧。
- `reference/interactions.js` —— 零依赖的动画引擎函数（打字机/跳动数字/图片去噪/星光/计时/状态机）。
- `reference/html-skeleton.html` —— 页面结构骨架。
- 本项目里的成品实现（可作完整范例参考）：`frontend/index.html` / `frontend/style.css` / `frontend/app.js`。
