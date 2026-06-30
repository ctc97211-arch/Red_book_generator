# 模拟社交平台帖子「仿写生成」系统

把 **小红书 / 抖音 / 快手** 的帖子或视频链接粘贴到网页 → 抓取内容 → 交给大模型分析 →
生成一条 **风格相似但原创** 的新帖子（一个有吸引力的大标题 + 相似正文 + 话题标签 + 配图建议）。

「抽取信息 → 生成内容」这一步由一个 **Skill（单一真源）** 规范结构，网页后端与人工调用共用同一份规范。

---

## ✨ 特性

- **整条流水线可跑通**：页面 → 抽取 → LLM → Skill → 生成。
- **抓取可插拔**：配置 `TIKHUB_API_KEY` 后，小红书/抖音/快手三平台经 **TikHub 聚合 API** 稳定抓取；未配置则回退「小红书 best-effort / 手动粘贴 / 样例」。
- **LLM 可切换**：`n8n`（经工作流跑 DeepSeek，默认）/ `deepseek`（本地直连）/ `mock`（免 key 演示）/ `claude`（占位）。
- **n8n 工作流 + 进度条**：生成交给 n8n webhook 工作流执行，前端以阶段式进度条显示「当前工作内容」；n8n 不可用自动回退本地。
- **Skill 单一真源**：结构只定义一次，人和程序产出一致。

## 🗂 目录结构

```
.claude/skills/social-post-clone/   ★ Skill（单一真源）
  SKILL.md                          入口与工作流
  reference/prompt_template.md       生成规则 + 大标题评分细则 + 平台风格（后端直接复用）
  reference/extraction_schema.json   抽取信息结构
  reference/output_schema.json       生成帖子结构
  examples/xhs_example.json          few-shot 示例
backend/
  app.py            FastAPI：托管前端 + /api/extract + /api/generate + /api/run + /api/jobs
  models.py         Pydantic 契约（对齐 schema）
  skill_runtime.py  读取 Skill 规范、拼 LLM 请求、校验产出
  jobs.py           任务编排 + 进度状态（驱动前端进度条）
  config.py         读 .env
  llm/              base / deepseek / n8n_provider / mock / claude / factory
  scrapers/         base / manual / tikhub / xiaohongshu / douyin / kuaishou / factory
frontend/           index.html + style.css + app.js（仿小红书发布页）
sample_data/        样例抽取数据
```

## 🚀 快速开始

需要 **Python 3.9+**。

```bash
# 1. 安装依赖（建议用虚拟环境）
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. 配置
cp .env.example .env
#   默认 LLM_PROVIDER=n8n，已指向 n8n 工作流（开箱即用）
#   想离线零配置：把 LLM_PROVIDER 改成 mock
#   想本地直连：LLM_PROVIDER=deepseek 且填好 DEEPSEEK_API_KEY

# 3. 启动
uvicorn backend.app:app --reload
# 打开 http://localhost:8000
```

**体验路径**：点「填充样例」→ 点「✨ 生成仿写」→ 右侧出现帖子卡片（标题/正文可直接编辑后一键复制）。

## 🔧 工作原理

```
链接  ──▶  scrapers（手动/小红书/…）  ──▶  ExtractedPost
                                              │
                       skill_runtime 读取 Skill 的 prompt_template + schema + example
                                              │
                                          所选 LLM
                                              │
                                          GeneratedPost  ──▶  前端帖子卡片
```

### 「单一真源」是什么意思

`backend/skill_runtime.py` 在运行时**直接读取** `.claude/skills/social-post-clone/reference/` 下的
`prompt_template.md` 与两个 schema。这与你在 Claude Code 里手动触发 `social-post-clone` Skill 所用的是
**同一批文件**。所以：

- 想改生成规则 / 大标题策略 / 平台风格 → 只改 `reference/prompt_template.md`，网页与人工两端同时生效。
- 想改输入 / 输出字段结构 → 改对应 schema，并同步 `backend/models.py`（二者一一对应）。

## 🔄 n8n 工作流 + 进度条

「生成」这一步交给 n8n 的 webhook 工作流执行（复用你 n8n 里的 DeepSeek 凭据）：

```
前端「生成仿写」 ─▶ POST /api/run（后台任务，立即返回 jobId）
   FastAPI 从 Skill 装配 system+user ─▶ POST n8n webhook（DeepSeek 创作 → 结构化 JSON）
   前端轮询 /api/jobs/{id} ─▶ 进度条：解析输入 → 调用 n8n 工作流 → 整理结果 → 完成
```

- **工作流** `网页·帖子仿写API`：`Webhook → 规范化输入 → DeepSeek仿写(Agent+结构化输出) → 整理输出 → Respond`。
  - 编辑器：https://cctc.app.n8n.cloud/workflow/kefH5JsrTxjpUC0a
  - Production webhook：`https://cctc.app.n8n.cloud/webhook/post-rewrite`（已写入 `.env`）
- **单一真源仍成立**：提示词与 schema 仍由 FastAPI 从 Skill 读取后传给 n8n，n8n 只负责执行 DeepSeek。
- **兜底**：n8n 不可用时自动回退本地 `deepseek`（有 key）或 `mock`，结果卡片会标注回退原因。
- 进度为**阶段级**（FastAPI 编排 + 浏览器轮询）。如需**节点级**细粒度，可让 n8n 把进度写入数据表再轮询（后续可升级）。
- 进度状态存于后端内存，适用单进程开发（`uvicorn` 默认单 worker）。

## 🔌 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查，返回 `llm_provider` 与 `n8n_enabled` |
| GET | `/api/sample` | 返回样例抽取数据 |
| POST | `/api/extract` | `{url?, manual?:{title,body,tags,platform}}` → `ExtractedPost`（失败 `needs_manual=true`）|
| POST | `/api/generate` | `{extracted, options?:{tone,length}}` → `GeneratedPost`（同步，一次返回）|
| POST | `/api/run` | `{extracted, options?, provider?}` → `{jobId}`（带进度的异步生成）|
| GET | `/api/jobs/{id}` | 轮询进度：`{status, percent, stage, message, provider, fallback, result}` |

```bash
# 例：直接对一段文案生成
curl -s localhost:8000/api/generate -H 'Content-Type: application/json' -d '{
  "extracted": {"platform":"xiaohongshu","title":"出租屋改造","body":"低成本软装改氛围…","tags":["租房","好物"]}
}' | python3 -m json.tool
```

## 🧩 切换 LLM

改 `.env` 的 `LLM_PROVIDER`：
- `n8n`（默认）：经 n8n 工作流跑 DeepSeek，填 `N8N_WEBHOOK_URL`。
- `deepseek`：本地直连，填 `DEEPSEEK_API_KEY`（默认 `deepseek-chat`）。
- `mock`：免 key，按模板演示结构。
- `claude`：`pip install anthropic` 并填 `ANTHROPIC_API_KEY`。

## 🕷 真实抓取

### 方案 A（推荐）：TikHub 聚合 API —— 已接入，开箱即用

在 [`https://user.tikhub.io`](https://user.tikhub.io) 申请 Key，写入 `.env`：

```bash
TIKHUB_API_KEY=你的key
# TIKHUB_BASE_URL=https://api.tikhub.io   # 中国大陆可改 https://api.tikhub.dev
```

配好后，`scrapers/factory.py` 会让 **小红书 / 抖音 / 快手** 三平台自动改走
[`backend/scrapers/tikhub.py`](backend/scrapers/tikhub.py)（无需登录 Cookie、自带反爬适配）。
直接把分享文案/链接粘进网页即可，抓取层归一化为 `ExtractedPost`。各平台链路（均已实测）：

| 平台 | 端点 |
| --- | --- |
| 小红书 | `web/get_note_id_and_xsec_token` → `web/get_note_info_v7` |
| 抖音 | `web/fetch_one_video_by_share_url` |
| 快手 | `web/fetch_one_video_by_url` |

> 解析对字段做了多重兜底，并把完整返回存进 `ExtractedPost.raw.data`；任何失败都优雅回退到「手动粘贴」，流水线不中断。

### 方案 B：自建 Playwright 抓取（无 TikHub 时）

不配 TikHub 时，小红书走内置 best-effort（无登录态多半回退手动），抖音/快手为占位。要自建稳定抓取：

1. `pip install playwright && playwright install chromium`
2. 在 `backend/scrapers/xiaohongshu.py`（及 `douyin.py`/`kuaishou.py`）里用 Playwright 打开页面、注入登录
   Cookie、等待渲染后从 DOM / `__INITIAL_STATE__` 取数据，仍返回 `ExtractedPost`。
3. 可参考开源项目 **MediaCrawler**（覆盖小红书/抖音/快手，基于 Playwright + 登录态）。

接口已统一为 `Scraper.fetch(url) -> ExtractedPost`，新增平台只需实现一个类并在 `scrapers/factory.py` 注册。

## ⚖️ 合规

仅供个人 / 学习用途。请遵守各平台社区规范与服务条款、合理限速、使用你自己的登录态；生成内容刻意做到
「相似但不雷同、原创化」，请勿直接搬运、冒用他人作品。
