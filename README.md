# 模拟社交平台帖子「仿写生成」系统

把 **小红书 / 抖音 / 快手** 的帖子或视频链接粘贴到网页 → 抓取内容 → 交给大模型分析 →
生成一条 **风格相似但原创** 的新帖子（一个有吸引力的大标题 + 相似正文 + 话题标签 + 配图建议）。

「抽取信息 → 生成内容」这一步由一个 **Skill（单一真源）** 规范结构，网页后端与人工调用共用同一份规范。

---

## ✨ 特性

- **整条流水线可跑通**：页面 → 抽取 → LLM → Skill → 生成。
- **抓取可插拔**：当前以「手动粘贴 / 样例」兜底，小红书内置 best-effort 解析骨架；抖音/快手预留接口。
- **LLM 可切换**：默认 **DeepSeek**，另含 `mock`（免 key 演示）与 `claude` 占位。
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
  app.py            FastAPI：托管前端 + /api/extract + /api/generate
  models.py         Pydantic 契约（对齐 schema）
  skill_runtime.py  读取 Skill 规范、拼 LLM 请求、校验产出
  config.py         读 .env
  llm/              base / deepseek / mock / claude / factory
  scrapers/         base / manual / xiaohongshu / douyin / kuaishou / factory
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

# 2. 配置（先免 key 跑通）
cp .env.example .env
#   .env 里把 LLM_PROVIDER 改成 mock 即可零配置体验
#   正式生成：LLM_PROVIDER=deepseek 且填好 DEEPSEEK_API_KEY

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

## 🔌 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查，返回当前 LLM provider |
| GET | `/api/sample` | 返回样例抽取数据 |
| POST | `/api/extract` | `{url?, manual?:{title,body,tags,platform}}` → `ExtractedPost`（失败 `needs_manual=true`）|
| POST | `/api/generate` | `{extracted, options?:{tone,length}}` → `GeneratedPost` |

```bash
# 例：直接对一段文案生成
curl -s localhost:8000/api/generate -H 'Content-Type: application/json' -d '{
  "extracted": {"platform":"xiaohongshu","title":"出租屋改造","body":"低成本软装改氛围…","tags":["租房","好物"]}
}' | python3 -m json.tool
```

## 🧩 切换 LLM

改 `.env` 的 `LLM_PROVIDER`：
- `mock`：免 key，按模板演示结构。
- `deepseek`：填 `DEEPSEEK_API_KEY`（默认 `deepseek-chat`）。
- `claude`：`pip install anthropic` 并填 `ANTHROPIC_API_KEY`。

## 🕷 扩展真实抓取（Phase B）

当前小红书抓取为 best-effort（无登录态多半会回退到手动）。要做到稳定抓取：

1. `pip install playwright && playwright install chromium`
2. 在 `backend/scrapers/xiaohongshu.py`（及 `douyin.py`/`kuaishou.py`）里用 Playwright 打开页面、注入登录
   Cookie、等待渲染后从 DOM / `__INITIAL_STATE__` 取数据，仍返回 `ExtractedPost`。
3. 可参考开源项目 **MediaCrawler**（覆盖小红书/抖音/快手，基于 Playwright + 登录态）。

接口已统一为 `Scraper.fetch(url) -> ExtractedPost`，新增平台只需实现一个类并在 `scrapers/factory.py` 注册。

## ⚖️ 合规

仅供个人 / 学习用途。请遵守各平台社区规范与服务条款、合理限速、使用你自己的登录态；生成内容刻意做到
「相似但不雷同、原创化」，请勿直接搬运、冒用他人作品。
