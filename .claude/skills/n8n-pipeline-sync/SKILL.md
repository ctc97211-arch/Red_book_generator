---
name: n8n-pipeline-sync
description: >-
  把本项目（社交平台帖子仿写生成 App）的整条后端流程同步/重建成一个 n8n 端到端可视化工作流，
  让每个外部接口都是画布上一个独立节点，方便逐环节 debug。当用户说「把流程同步到 n8n」「把整个程序流程搭进 n8n」
  「重建/覆盖那个 n8n 工作流」「n8n 里做个能看出哪步坏了的流程图」「把抓取/裂变/图片都接进 n8n」
  「sync the pipeline to n8n」时，一定要用这个 skill。即使用户没说「工作流」两个字，只要是想把
  抽取→裂变→图片 这条链路铺进 n8n、或想在 n8n 里排查是哪个接口出问题，也用它。
  它约定了节点图结构、必须用 update_workflow 原子操作（而不是 SDK）、改完要 publish、以及凭据与 .env 的处理方式。
---

# n8n 端到端流水线同步

## 这个 skill 解决什么

本项目的后端（FastAPI）把「抓取 → 裂变 → 图片」编排在 Python 里，外部接口散落在多个文件。
当用户想在 **n8n** 里看清整条链路、或排查「到底哪个接口/哪一步坏了」，就把整条流程**按环节铺成一个
端到端 n8n 工作流**：一个 Webhook 进，每个外部接口一个独立节点，最后 Respond 出。
这样在 n8n 画布上「红了哪个节点就是哪步坏了」，比翻 Python 代码猜快得多。

目标产物是**一个可独立运行、可视化 debug 的工作流**，镜像整程；不是把 App 拆成多个零散 webhook。

## 触发时的第一步：确认三件事

在动手前，先和用户确认（这些决定改动内容，且是「覆盖线上工作流」这种不可逆操作）：

1. **结构**：一条端到端主流程（推荐，最适合 debug），还是保留多个独立 webhook。本 skill 针对**端到端**。
2. **写到哪个工作流**：覆盖某个已有工作流（记下它的 workflow id），还是新建。覆盖前先 `get_workflow_details`
   看清旧结构，确认用户真的要覆盖。
3. **抓取深度**：用真实 HTTP 节点（可跑通，需要在 n8n 配好各平台 key），还是占位契约（抓取仍留在本地 FastAPI）。

如果用户已经在对话里表达清楚，就别重复问，直接干。

## 关键技术约定（踩过的坑，务必遵守）

- **用 `update_workflow` 的原子操作数组，不要用 SDK 代码。** n8n Workflow SDK 的校验器是沙箱，
  禁用 `.join()`、`.map()` 等原生方法和自定义 helper 函数——用它拼 Code 节点的 jsCode 会直接被拦。
  `update_workflow` 的 `operations` 里 `parameters.jsCode` 只是普通字符串数据，绕开沙箱，jsCode 里怎么写 JS 都行。
- **原子性是你的安全网。** 一次 `update_workflow` 里所有 operation「全成或全不动」。所以把
  `removeNode`（旧节点）+ `setWorkflowMetadata` + `addNode`（新节点）+ `addConnection` 放进**同一次调用**：
  任何一处写错，整批回滚，线上旧工作流原封不动。ops 上限 100，本流程约 79 个，够用。
- **改完必须 `publish_workflow`。** `update_workflow` 只更新「当前草稿版」，线上跑的还是旧 `activeVersion`。
  发布前 `get_workflow_details` 会看到 `versionId`（新）≠ `activeVersionId`（旧）——这时务必调 `publish_workflow`
  让新版本上线，否则线上 webhook 行为不变。
- **别默默改坏 App 的 `.env`。** 先看 `.env` 的 `LLM_PROVIDER` 和 `N8N_*`：若 App 没在用被覆盖的 webhook 路径
  （例如 `LLM_PROVIDER=deepseek` 且 `N8N_REWRITE_WEBHOOK_URL` 为空），覆盖就不影响运行中的网页，明确告诉用户「无需改 .env」。
  若 App 确实依赖那个路径，先说明影响再动。
- **凭据用 generic credential（`newCredential` / `credentials:{httpBearerAuth:{name}}`），不要把 key 写进节点参数。**
  同名凭据可在多个节点复用。导入后用户需在 n8n 里给这些 HTTP 节点选/建一次凭据。
- **解析节点的字段路径是 best-effort，要如实说明。** 第三方（TikHub/极致了）真实返回壳层可能和文档不同；
  把每个接口拆成独立节点的意义正在于此——真跑一次点开节点就能对字段、按需微调。别假装「已经云端完整抓取」。

## 标准节点图（端到端流水线）

Webhook 收 `{ url | extracted, options, image_mode, variant_count, source_type }`，Respond 返回整合 artifact。
完整节点清单、每个 Code 节点的 jsCode、连线索引、凭据对照表见
[references/node-graph.md](references/node-graph.md) —— 重建时按它逐条填 `update_workflow` 的 operations。

链路骨架（编号=画布节点名前缀）：

```
Webhook → ①规范化&识别平台 → ②IF 有编辑信息?
  ├─是→ ③采用编辑信息 ───────────────────────────────┐
  └─否→ ④Switch 平台路由                              │
        ├ 小红书: ⑤取note_id/token → ⑥取详情v7 → ⑦解析 ┤
        ├ 抖音:   ⑧分享链接抓取 → ⑨解析 ──────────────┤
        ├ 快手:   ⑩链接抓取 → ⑪解析 ──────────────────┤→ ⑱汇合(NoOp, fan-in)
        ├ B站:    ⑫解析BV → ⑬视频抓取 → ⑭解析 ─────────┤
        ├ 公众号/视频号: ⑮极致了抓取 → ⑯解析 ──────────┤
        └ 未支持: ⑰转needs_manual ────────────────────┘
⑱汇合 → ⑲IF 是视频且有可下载地址?
  ├─是→ ⑳Gemini理解 → ㉑合并视频信息 ─┐
  └─否────────────────────────────────┴→ ㉒构建裂变Prompt → ㉓DeepSeek裂变 → ㉔解析文案
       → ㉕构建图片Prompt+敏感词改写 → ㉖IF 复刻?
          ├─是→ ㉗图生图 /v1/images/edits ─┐
          └─否→ ㉘文生图 /v1/images/generations ┴→ ㉙整理图片 → ㉚整合artifact → ㉛Respond
```

设计要点：
- **fan-in 汇合**：六条抓取分支 + 编辑路都连到同一个 `⑱汇合` NoOp。因为每次执行只有一条分支会跑，合流是安全的。
- **跨节点取值**：抓取的 HTTP 节点会用响应覆盖 `$json`，所以后面的解析/构建节点用
  `$('① 规范化输入与识别平台').item.json.url` 这种**按节点名回溯**取上游值。节点名必须和引用字符串**逐字一致**。
- **IF 出口**：`onTrue`=输出 0、`onFalse`=输出 1；Switch 用 `fallbackOutput:'extra'` 得到第 N 个「未支持」出口。
- **敏感词改写**：`㉕` 里对真实球员/球队/赛事词做抽象化（换成「虚构运动员」），规避图片 API 的版权 400。

## 执行步骤

1. **读 n8n MCP 规范**：先 `get_sdk_reference` 与相关 `get_workflow_best_practices`（本流程用到
   `scraping_and_research`、`content_generation`），再 `search_nodes` / `get_node_types` 拿到
   webhook(2.1)/code(2)/set(3.4)/if(2.2)/switch(3.2 rules)/httpRequest(4.2)/noOp(1)/respondToWebhook(1.5) 的准确参数。
2. **定位目标工作流**：`search_workflows` 找到要覆盖的 id，`get_workflow_details` 记下旧节点名（用于 `removeNode`）。
3. **一次性 `update_workflow`**：按 references/node-graph.md 组装 operations（metadata + 删旧 + 加新节点 + 加连线），
   一次提交。返回 `appliedOperations` 和 `validationWarnings` 要核对。
4. **`get_workflow_details` 复核连线**：确认 Switch 出口数、IF 分流、图片两支汇回、fan-in 都对。
5. **`publish_workflow`** 让新版本上线，确认返回的 `activeVersionId` = 新 `versionId`。
6. **同步文档与告知**：更新 `n8n/workflows/README.md`（新 webhook 路径、凭据对照表、与 App/.env 的关系），
   并按项目规则给出面向初学者的学习总结；如实说明未覆盖项（见下）。

## 已知不搬进 n8n 的部分（如实告知用户）

- **音频转写（ffmpeg + 通义听悟/ASR）**：n8n Code 节点跑不了 ffmpeg，视频环节只放 Gemini 画面理解。
- **多条并行裂变 / 每条 4 张图**：骨架版按单条裂变 + 单张封面代表接口；要还原可加 Split In Batches 循环。
- **各解析节点的真实字段**：best-effort，需真跑一次按实际返回校准。
