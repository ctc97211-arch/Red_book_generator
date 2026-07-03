# design-sync 笔记 —— @lingan/ui（灵感改编 · 启发创作）

这套设计系统是为「一键内容生成」产品**新建**的前端组件库（原项目是纯原生
HTML/CSS/JS，没有组件库）。品牌红线：面向用户的界面不出现「仿写/裂变/抓取/提取」。

## 构建/同步怎么跑（可复现）

```sh
cd D:/Red_book_generator/design-system
npm install            # 首次
npm run build          # 产出 dist/（tsup ESM+.d.ts + styles.css）
# 转换器（已 staged 到 .ds-sync/）：
node .ds-sync/resync.mjs --config .design-sync/config.json \
  --node-modules ./node_modules --entry ./dist/index.js --out ./ds-bundle \
  [--remote .design-sync/.cache/remote-sync.json]   # 首次同步省略 --remote
```

- `shape=package`，`cssEntry=dist/styles.css`（令牌 + 组件类的单一真源）。
- 组件 15 个，全部**自己编写了预览**（`.design-sync/previews/*.tsx`），absolute
  rubric 全 `good`。预览导出名用 ASCII（避免 capture/grade 键值问题），JSX 文案用中文。

## Known render warns（已判定合理，勿当新问题）

- `[FONT_MISSING] Microsoft YaHei / PingFang SC` —— 这是**系统字体**，设计系统
  刻意走原生字体栈；已用 `cfg.runtimeFontPrefixes` 抑制，不需要 ship woff2。
- `[GRID_OVERFLOW]` Field/Input/TagList/Textarea —— 输入类固定宽度，已用
  `cfg.overrides.<Name>.cardMode="column"` 解决（每个 story 占整行）。

## Re-sync risks（下次同步要留意）

- 预览里的文案是手写示例，不绑定上游代码；改组件 API 时记得同步更新对应 `previews/*.tsx`。
- Chromium/playwright 装在 `.ds-sync/`（gitignored）+ `~/AppData/Local/ms-playwright`；
  新机器要重装：`cd .ds-sync && npm i && npx playwright install chromium`。
- `.ds-sync/` 与 `ds-bundle/` 都 gitignored，克隆后需 `cp -r` 重新 staging 脚本 + 装依赖。

## 上传状态（重要）

- 本地 `ds-bundle/` 已完整构建 + 校验 + 打分，README 已带 conventions header，**upload-ready**。
- **claude.ai/design 上传被授权卡住**：`DesignSync` 需要 design-system 授权，而
  `/design-login` 只能在交互式终端里跑，本会话不支持。用户在交互式 Claude Code 终端
  跑 `/design-login` 授权后，重跑 resync（带 `--remote`）即可 finalize_plan + 上传。
- 项目尚未创建，`config.json` 里还没有 `projectId`。授权后先 `create_project` 再记 `projectId`。
