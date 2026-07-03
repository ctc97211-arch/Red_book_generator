# Red Book Generator n8n 同步包

本目录用于把当前 FastAPI 项目的外部工作同步到 n8n。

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
