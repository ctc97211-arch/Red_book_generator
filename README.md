# 模拟社交平台帖子「仿写生成」系统

把 **小红书 / 抖音 / B 站 / 快手 / 公众号 / 视频号** 的链接粘贴到网页 → 抓取内容 →
在左下角编辑提取信息 → 交给大模型多次裂变 → 生成多条 **风格相似但原创** 的新内容。

「抽取信息 → 生成内容」这一步由一个 **Skill（单一真源）** 规范结构，网页后端与人工调用共用同一份规范。

---

## ✨ 特性

- **整条流水线可跑通**：页面 → 抽取 → 编辑提取信息 → LLM 裂变 → Skill → 生成结果列表。
- **提取信息可编辑**：抓取到的标题、正文、标签、图片会显示在左下角，用户修改后，后续生成严格以编辑后的内容为准。
- **裂变生成**：生成按钮改为「开始裂变」，可选择 1-10 次，同一份提取信息会多次调用模型得到多个版本。
- **生成类型可选**：支持文案、小红书、视频号、公众号、抖音、B 站等类型，提示词会按类型调整结构。
- **抓取可插拔**：抖音/B 站走 **TikHub**；公众号/视频号走 **极致了/大家啦**；小红书/快手保留 TikHub 优先和本地兜底。
- **视频音频转写**：小红书等平台检测到视频并拿到可下载视频地址后，可调用通义听悟离线转写，也保留 ffmpeg + 通用 ASR 的旧模式，把口播写入 `video.transcript` 和正文。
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

### 一键启动（推荐）

双击项目根目录里的启动文件：

- Windows：`run.bat`
- macOS：`run.command`

启动程序会自动完成这些事：

1. 检查 `.venv` 虚拟环境，不存在就自动创建。
2. 检查 FastAPI / Uvicorn 依赖，不存在就按 `requirements.txt` 安装。
3. 启动后端服务器，优先使用 `http://127.0.0.1:8000/`。
4. 等健康检查通过后，自动打开网页。

如果 `8000` 端口被占用，程序会自动尝试 `8001` 到 `8050`，并打开实际可用的地址。

开发时如果需要保存代码后自动重启服务器，可以先设置 `RED_BOOK_RELOAD=1` 再运行启动文件。

### 手动启动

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

**体验路径**：点「使用样例」→ 左下角编辑提取信息 → 选择生成类型和裂变次数 → 点「开始裂变」→ 右侧出现多条结果卡片。

## 🔧 工作原理

```
链接  ──▶  scrapers（TikHub / 极致了 / 本地兜底）  ──▶  ExtractedPost
                                                         │
                                      左下角编辑区修改 ExtractedPost
                                                         │
                         skill_runtime 读取 Skill 的 prompt_template + schema + example
                                                         │
                                                所选 LLM 多次裂变
                                                         │
                                      GeneratedPost[]  ──▶  前端结果列表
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
| POST | `/api/video/analyze` | `{video_url, source_url?, platform?, mime_type?}` → `ExtractedPost`（Gemini 视频理解）|
| POST | `/api/generate` | `{extracted, options?:{tone,length}}` → `GeneratedPost`（同步，一次返回）|
| POST | `/api/run` | `{extracted, options?, provider?}` → `{jobId}`（带进度的异步生成）|
| GET | `/api/jobs/{id}` | 轮询进度：`{status, percent, stage, message, provider, fallback, result}` |
| POST | `/api/pipeline/run` | `{url?, extracted?, options?, provider?, variant_count}` → `{jobId}`（可跳过抓取，直接用编辑后的提取信息裂变）|
| GET | `/api/pipeline/jobs/{id}` | 轮询裂变进度，完成后返回 `{artifact:{variants:[...]}}` |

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

### 方案 A：TikHub 聚合 API —— 抖音 / B 站 / 小红书 / 快手

在 [`https://user.tikhub.io`](https://user.tikhub.io) 申请 Key，写入 `.env`：

```bash
TIKHUB_API_KEY=你的key
# TIKHUB_BASE_URL=https://api.tikhub.io   # 中国大陆可改 https://api.tikhub.dev
```

配好后，`scrapers/factory.py` 会让 **抖音 / B 站** 固定走 TikHub，让 **小红书 / 快手** 优先走
[`backend/scrapers/tikhub.py`](backend/scrapers/tikhub.py)（无需登录 Cookie、自带反爬适配）。
直接把分享文案/链接粘进网页即可，抓取层归一化为 `ExtractedPost`。当前用到的链路：

| 平台 | 端点 |
| --- | --- |
| 小红书 | `web/get_note_id_and_xsec_token` → `web/get_note_info_v7` |
| 抖音 | `web/fetch_one_video_by_share_url` |
| 快手 | `web/fetch_one_video_by_url` |
| B 站 | `web/fetch_one_video`（BV 号）/ `web/fetch_video_play_info`（URL 兜底） |

### 方案 B：极致了 / 大家啦 API —— 公众号 / 视频号

公众号和视频号按路由走 [`backend/scrapers/jizhile.py`](backend/scrapers/jizhile.py)。由于极致了不同套餐的
接口路径、key 字段、附加码可能不同，本项目把端点做成 `.env` 配置：

```bash
JIZHILE_API_KEY=你的key或附加码
JIZHILE_BASE_URL=https://www.dajiala.com
JIZHILE_HTTP_METHOD=POST
JIZHILE_PAYLOAD_STYLE=form
JIZHILE_API_KEY_FIELD=key
JIZHILE_VERIFYCODE=如果设置了附加码就填
JIZHILE_OFFICIAL_ACCOUNT_ENDPOINT=你的公众号接口路径或完整URL
JIZHILE_VIDEO_ACCOUNT_ENDPOINT=/fbmain/monitor/v3/wxvideo
```

视频号 D3 接口请求地址是 `POST https://www.dajiala.com/fbmain/monitor/v3/wxvideo`，参数为
`object_id`、可选 `object_nonce_id`、固定 `type=3`、`key`，如果设置了附加码还要传 `verifycode`。
普通视频号分享链接如果不包含 `object_id`，这个接口无法直接调用，需要先通过其他接口换取视频唯一 id。

未配置时，前端会在提取信息阶段明确提示需要配置极致了接口，不会伪装成抓取成功。

> 解析对字段做了多重兜底，并把完整返回存进 `ExtractedPost.raw.data`；任何失败都优雅回退到「手动补全」，流水线不中断。

### 方案 C：Gemini 视频理解 —— 视频 URL 转 base64 后分析

如果配置 `GEMINI_API_KEY`，后端会提供：

```http
POST /api/video/analyze
```

请求体：

```json
{
  "video_url": "https://example.com/demo.mp4",
  "source_url": "https://example.com/post",
  "platform": "video",
  "mime_type": "video/mp4"
}
```

Gemini 会同时理解视频音频、字幕、画面、场景和屏幕文字，后端再归一化为 `ExtractedPost`。
实现方式参考 n8n 的 `3.5flash视频逆向.json`：后端先把可下载的视频 URL 临时读取成 bytes，
再按 Gemini `generateContent` 的 `contents[0].parts = inline_data(video base64) + text(prompt)` 格式请求模型。
当用户在 `/api/extract` 粘贴 YouTube URL 或直接视频文件 URL（如 `.mp4` / `.mov` / `.webm`）时，也会自动尝试 Gemini 视频理解。

如果使用 Jarvis 网关示例：

```bash
GEMINI_API_BASE_URL=https://own-jarvis-api.com
GEMINI_API_KEY_HEADER=Authorization
GEMINI_VIDEO_MODEL=gemini-3.5-flash
```

> 普通平台分享页不一定是视频文件 URL；如果后端无法直接下载视频文件，仍需要平台解析器先拿到真实视频地址。

### 方案 D：视频音频转写 —— 视频 URL → 文字

如果小红书/TikHub 抓取结果里包含 `video.url`，后端会检测这是视频笔记。当前推荐使用通义听悟离线转写：

```
平台帖子链接 → 抓取 ExtractedPost.video.url → 通义听悟 CreateTask → GetTaskInfo 轮询 → 下载转写 JSON → 写入 video.transcript
```

通义听悟模式不需要本机 `ffmpeg`，但要求 `video.url` 是阿里云服务能访问到的公网音视频地址：

```bash
AUDIO_TRANSCRIPTION_PROVIDER=aliyun_tingwu
ALIYUN_TINGWU_ACCESS_KEY_ID=
ALIYUN_TINGWU_ACCESS_KEY_SECRET=
ALIYUN_TINGWU_APP_KEY=
ALIYUN_TINGWU_ENDPOINT=tingwu.cn-beijing.aliyuncs.com
ALIYUN_TINGWU_REGION_ID=cn-beijing
ALIYUN_TINGWU_SOURCE_LANGUAGE=cn
ALIYUN_TINGWU_OUTPUT_LEVEL=1
ALIYUN_TINGWU_TASK_TIMEOUT=120
```

如果平台返回的视频地址带登录态、临时签名过期，或者只允许浏览器带特定 header 访问，通义听悟可能无法读取 `FileUrl`。这种情况需要先把视频或提取出的音频上传到 OSS，再把 OSS 的公网/签名 URL 传给通义听悟。

也保留了旧的通用 multipart 转写模式。把 `AUDIO_TRANSCRIPTION_PROVIDER=generic` 后，流程会变成“下载视频 → `ffmpeg` 抽取 audio.mp3 → 调用你配置的转写 API”：

```bash
AUDIO_TRANSCRIPTION_API_URL=
AUDIO_TRANSCRIPTION_API_KEY=
AUDIO_TRANSCRIPTION_API_KEY_HEADER=Authorization
AUDIO_TRANSCRIPTION_MODEL=
AUDIO_TRANSCRIPTION_LANGUAGE=zh
AUDIO_TRANSCRIPTION_AUTO_EXTRACT=true
FFMPEG_BIN=
```

如果未配置转写 API，后端不会伪造结果，会在 `ExtractedPost.raw.note` 和
`video_transcription_status` 里明确标记“未配置”或具体失败原因。

### 方案 E：自建 Playwright 抓取（无聚合 API 时）

不配 TikHub 时，小红书走内置 best-effort（无登录态多半回退手动），抖音/快手为占位。要自建稳定抓取：

1. `pip install playwright && playwright install chromium`
2. 在 `backend/scrapers/xiaohongshu.py`（及 `douyin.py`/`kuaishou.py`）里用 Playwright 打开页面、注入登录
   Cookie、等待渲染后从 DOM / `__INITIAL_STATE__` 取数据，仍返回 `ExtractedPost`。
3. 可参考开源项目 **MediaCrawler**（覆盖小红书/抖音/快手，基于 Playwright + 登录态）。

接口已统一为 `Scraper.fetch(url) -> ExtractedPost`，新增平台只需实现一个类并在 `scrapers/factory.py` 注册。

## ⚖️ 合规

仅供个人 / 学习用途。请遵守各平台社区规范与服务条款、合理限速、使用你自己的登录态；生成内容刻意做到
「相似但不雷同、原创化」，请勿直接搬运、冒用他人作品。
