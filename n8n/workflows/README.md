# Red Book Generator n8n 同步包

本目录用于把当前 FastAPI 项目的外部工作同步到 n8n。

## 端到端一键流水线（2026-07 新增，主力 debug 工作流）

云端工作流 **「网页·帖子仿写API」**（id `kefH5JsrTxjpUC0a`，webhook 路径 `/webhook/post-pipeline`）
已从原来的「Webhook→DeepSeek→Respond」三节点，覆盖重建为**完整端到端流水线**，把整个程序流程按环节铺开，
每个外部接口 = 画布上一个独立节点，方便一眼看出「哪个环节红了」。

请求体：`{ url | extracted, options, image_mode, variant_count, source_type }`，返回整合后的 artifact。

节点顺序（编号即画布上的节点名前缀）：

1. `①` 规范化输入与识别平台（按域名判平台，判断是否已有编辑信息）
2. `②` IF 已有编辑信息？→ 有则 `③` 直接采用、跳过抓取
3. `④` Switch 平台路由 → 六个出口：
   - 小红书：`⑤` TikHub 取 `note_id/xsec_token` → `⑥` 取详情 v7 → `⑦` 解析
   - 抖音：`⑧` `fetch_one_video_by_share_url` → `⑨` 解析
   - 快手：`⑩` `fetch_one_video_by_url` → `⑪` 解析
   - B 站：`⑫` 解析 BV 号 → `⑬` `fetch_one_video` → `⑭` 解析
   - 公众号/视频号：`⑮` 极致了(大家啦) → `⑯` 解析
   - 未支持：`⑰` 转 needs_manual
4. `⑱` 汇合 ExtractedPost（六路 + 编辑路在此 fan-in）
5. `⑲` IF 是视频且有可下载地址？→ 是则 `⑳` Gemini `:generateContent` → `㉑` 合并视频信息
6. `㉒` 构建裂变 Prompt → `㉓` DeepSeek `/chat/completions` → `㉔` 解析文案为 GeneratedPost
7. `㉕` 构建图片 Prompts + 敏感词改写 → `㉖` IF 复刻？
   - 复刻 → `㉗` `/v1/images/edits`（带原图）
   - 高仿 → `㉘` `/v1/images/generations`
8. `㉙` 整理图片结果 → `㉚` 整合成品 artifact → `㉛` Respond 返回

### 需要在 n8n 里手动挂的凭据（generic credential）

10 个 HTTP 节点用 generic 凭据鉴权，导入后到节点里选/建一次即可（同名可复用）：

| 凭据名 | 类型 | 用途 | 密钥来源 |
|---|---|---|---|
| `TikHub API` | Bearer | ⑤⑥⑧⑩⑬ 小红书/抖音/快手/B站抓取 | `TIKHUB_API_KEY` |
| `极致了(大家啦) API` | Query Auth（`key`） | ⑮ 公众号/视频号抓取 | `JIZHILE_API_KEY` |
| `Gemini API` | Header（`x-goog-api-key`） | ⑳ 视频理解 | `GEMINI_API_KEY` |
| `DeepSeek API` | Bearer | ㉓ 文案裂变 | `DEEPSEEK_API_KEY` |
| `图片生成 API` | Bearer | ㉗㉘ 文生图/图生图 | `IMAGE_GENERATION_API_KEY` |

### 与本地 App 的关系

当前 `.env` 是 `LLM_PROVIDER=deepseek`，App 的裂变直接调 DeepSeek，本地 FastAPI 自己编排抓取/图片，
**不依赖** 这个 webhook——所以这次覆盖不影响正在运行的网页。此流水线是一份**可独立运行、可视化 debug**
的整程镜像；若日后想让 App 走它，可在后端加一个指向 `/webhook/post-pipeline` 的调用（当前后端没有单 webhook 编排入口）。

> 说明：各 `解析*` Code 节点里的响应字段路径（如 TikHub 的 `data.note`、抖音 `aweme_detail`）是**按公开文档的best-effort**，
> 真跑一次看到实际返回后，可能需要按真实字段名微调——这也正是把每个接口拆成独立节点的意义：在 n8n 里点开就能对字段。

---

## 文件

- `red-book-generator-full-sync.json`：n8n 可导入 workflow 模板，包含 4 个 webhook。

## Webhook 对照

导入并启用 workflow 后，把 n8n Production webhook URL 写回 `.env`：

```env
N8N_REWRITE_WEBHOOK_URL=https://<your-n8n-domain>/webhook/post-rewrite-full-sync
N8N_IMAGE_WEBHOOK_URL=https://<your-n8n-domain>/webhook/post-images
N8N_VIDEO_WEBHOOK_URL=https://<your-n8n-domain>/webhook/post-video-analyze

# 可选：如果要把抓取也完全放进 n8n，再打开这一项。
# 当前模板里的 post-extract 是契约入口，默认返回 needs_manual；
# 要完全替代本地抓取，需要继续接 TikHub / 极致了 HTTP 节点。
N8N_EXTRACT_WEBHOOK_URL=https://<your-n8n-domain>/webhook/post-extract
```

## n8n 环境变量

不要把密钥写进 workflow 节点，统一放在 n8n 环境变量或凭据里：

```env
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

IMAGE_GENERATION_API_URL=https://ark.cn-beijing.volces.com/api/v3/images/generations
IMAGE_GENERATION_API_KEY=
IMAGE_GENERATION_MODEL=doubao-seedream-5-0-260128
IMAGE_GENERATION_SIZE=2K

GEMINI_API_KEY=
GEMINI_API_BASE_URL=https://generativelanguage.googleapis.com
GEMINI_API_KEY_HEADER=x-goog-api-key
GEMINI_VIDEO_MODEL=gemini-3.5-flash
```

## 当前同步状态

已同步到 workflow 模板：

- `post-rewrite`：接收 FastAPI 传来的 `system/user/extracted/options/target_content_type`，调用 DeepSeek，返回 `GeneratedPost`。
- `post-images`：接收图片提示词，调用 Seedream/Volcengine Ark，返回 `{images:[...]}`。
- `post-video-analyze`：接收 `{video_url, source_url?, platform?, mime_type?}`，调用 Gemini 视频理解，返回 `{extracted:{...}}`。
- `post-extract`：已建立入口契约和平台识别，但尚未在模板中完全实现 TikHub / 极致了抓取解析。

## 为什么 post-extract 还不是完整实现

本地后端的抓取层包含较多平台字段兜底和异常降级逻辑：

- 小红书：TikHub 两步换取 `note_id/xsec_token` 后抓详情。
- 抖音 / B站 / 快手：TikHub 不同端点和不同返回壳层。
- 公众号 / 视频号：极致了接口字段、套餐端点、附加码和返回结构可能不同。
- 视频号还可能先拿到下载链接，再交给 Gemini 视频理解。

因此模板先同步 webhook 契约，避免伪装成“已经完整云端抓取”。如果要完全迁到 n8n，需要继续在 `post-extract` 后接 TikHub / 极致了 HTTP Request 节点，并把本地 `backend/scrapers/*.py` 的解析逻辑迁移到 n8n Code 节点。

## 云端同步脚本

项目提供 `scripts/sync_n8n_workflow.py`：

```powershell
$env:N8N_API_URL="https://<your-n8n-domain>"
$env:N8N_API_KEY="<your-api-key>"

# 创建新 workflow
.\.venv\Scripts\python.exe scripts\sync_n8n_workflow.py n8n\workflows\red-book-generator-full-sync.json

# 更新已有 workflow
$env:N8N_WORKFLOW_ID="<workflow-id>"
.\.venv\Scripts\python.exe scripts\sync_n8n_workflow.py n8n\workflows\red-book-generator-full-sync.json
```

同步成功后，到 n8n 后台启用 workflow，并复制 Production webhook URL 写回 `.env`。
