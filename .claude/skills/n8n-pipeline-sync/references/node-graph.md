# 端到端流水线：完整节点图 & update_workflow 组装清单

重建时按本文件逐条填 `update_workflow` 的 `operations`（一次原子提交）。参考实现见线上工作流
`网页·帖子仿写API`（id `kefH5JsrTxjpUC0a`，webhook 路径 `/webhook/post-pipeline`）。

## 目录
- [operations 组装顺序](#operations-组装顺序)
- [节点参数速查](#节点参数速查)
- [Code 节点 jsCode](#code-节点-jscode)
- [连线表](#连线表)
- [凭据对照表](#凭据对照表)

## operations 组装顺序

一次 `update_workflow` 调用，`operations` 数组顺序：

1. `setWorkflowMetadata`（name + description）
2. `removeNode` × 旧节点（先 `get_workflow_details` 拿旧节点名）
3. `addNode` × 32（见下）
4. `addConnection` × 39（见连线表）

约 79 个 operation，在 100 上限内。任一失败全批回滚。

## 节点参数速查

节点名前缀（①②…㉛）是画布可见名的一部分，**Code 节点里 `$('节点名')` 必须逐字匹配**。

| 名 | type / typeVersion | 关键参数 |
|---|---|---|
| Webhook·一键请求 | webhook 2.1 | httpMethod POST, path `post-pipeline`, responseMode `responseNode` |
| ① 规范化输入与识别平台 | code 2 | jsCode（见下） |
| ② 已有编辑信息? | if 2.2 | 条件 `={{ $json.has_extracted }}` operator boolean/true (singleValue) |
| ③ 采用编辑信息 | code 2 | jsCode |
| ④ 平台路由 | switch 3.2 | rules.values 5 条（equals `$json.platform`= xiaohongshu/douyin/kuaishou/bilibili/wechat），options.fallbackOutput `extra`, renameFallbackOutput `未支持` |
| ⑤ 小红书·取note_id与token | httpRequest 4.2 | GET `https://api.tikhub.io/api/v1/xiaohongshu/web/get_note_id_and_xsec_token`, query `share_text`=`={{ $json.url }}`, genericAuthType httpBearerAuth |
| ⑥ 小红书·取详情v7 | httpRequest 4.2 | GET `.../get_note_info_v7`, query `note_id`=`={{ $json.data.note_id }}`, `xsec_token`=`={{ $json.data.xsec_token }}` |
| ⑦ 解析小红书 | code 2 | jsCode |
| ⑧ 抖音·分享链接抓取 | httpRequest 4.2 | GET `.../douyin/web/fetch_one_video_by_share_url`, query `share_url`=`={{ $json.url }}` |
| ⑨ 解析抖音 | code 2 | jsCode |
| ⑩ 快手·链接抓取 | httpRequest 4.2 | GET `.../kuaishou/web/fetch_one_video_by_url`, query `url`=`={{ $json.url }}` |
| ⑪ 解析快手 | code 2 | jsCode |
| ⑫ B站·解析BV号 | code 2 | 正则取 BV 号 |
| ⑬ B站·视频抓取 | httpRequest 4.2 | GET `.../bilibili/web/fetch_one_video`, query `bv_id`=`={{ $json.bv_id }}` |
| ⑭ 解析B站 | code 2 | jsCode |
| ⑮ 公众号视频号·极致了抓取 | httpRequest 4.2 | POST `https://www.dajiala.com/fbmain/monitor/v3/wxvideo`, jsonBody `={{ { "url": $json.url } }}`, genericAuthType httpQueryAuth |
| ⑯ 解析极致了 | code 2 | jsCode |
| ⑰ 未支持平台转手动 | code 2 | 输出 needs_manual |
| ⑱ 汇合ExtractedPost | noOp 1 | — |
| ⑲ 视频需理解? | if 2.2 | `={{ $json.video ? $json.video.url : '' }}` operator string/notEmpty (singleValue), typeValidation loose |
| ⑳ Gemini视频理解 | httpRequest 4.2 | POST `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent`, jsonBody 见下, genericAuthType httpHeaderAuth |
| ㉑ 合并视频信息 | code 2 | jsCode |
| ㉒ 构建裂变Prompt | code 2 | jsCode |
| ㉓ DeepSeek裂变生成 | httpRequest 4.2 | POST `https://api.deepseek.com/chat/completions`, jsonBody 见下, genericAuthType httpBearerAuth |
| ㉔ 解析文案为GeneratedPost | code 2 | jsCode |
| ㉕ 构建图片Prompts与敏感词改写 | code 2 | jsCode |
| ㉖ 图片模式为复刻? | if 2.2 | `={{ $json.image_mode }}` equals `replicate` |
| ㉗ 图生图·images/edits | httpRequest 4.2 | POST `https://zexapi.com/v1/images/edits`, jsonBody 含 `image`=`$json.reference_images` |
| ㉘ 文生图·images/generations | httpRequest 4.2 | POST `https://zexapi.com/v1/images/generations` |
| ㉙ 整理图片结果 | code 2 | jsCode |
| ㉚ 整合成品artifact | code 2 | jsCode |
| ㉛ 返回成品 | respondToWebhook 1.5 | respondWith json, responseBody `={{ $json }}` |

HTTP 节点鉴权统一：`authentication: 'genericCredentialType'` + `genericAuthType`（bearer/header/query）+
`credentials: { httpBearerAuth | httpHeaderAuth | httpQueryAuth: { name: '<见凭据表>' } }`。
JSON body 节点：`sendBody:true, contentType:'json', specifyBody:'json', jsonBody:'=...'`。
GET query 节点：`sendQuery:true, specifyQuery:'keypair', queryParameters:{ parameters:[{name,value}] }`。

## Code 节点 jsCode

以下 jsCode 直接作为 `addNode` 的 `parameters.jsCode` 字符串（普通 JSON 字符串，无 SDK 沙箱限制）。
所有 `$('…')` 引用都指向「① 规范化输入与识别平台」「⑱ 汇合ExtractedPost」「㉒ 构建裂变Prompt」
「㉔ 解析文案为GeneratedPost」「㉕ 构建图片Prompts与敏感词改写」——名字要逐字一致。

**① 规范化输入与识别平台**：解析 webhook body（兼容 `$json.body` 与直接 `$json`），按域名 `detect()` 判平台，
判断 `extracted` 是否为有效编辑信息（有 title/body/images 之一），输出
`{ url, platform, source_type, image_mode(默认 high_fidelity), options, variant_count, has_extracted, extracted }`。

**③ 采用编辑信息**：把 `extracted` 摊平成顶层 ExtractedPost（platform/source_url/title/body/tags/author/images/metrics/video/raw/needs_manual:false）。

**⑦⑨⑪⑭⑯ 解析\***：把各平台 HTTP 响应归一化成顶层 ExtractedPost，`source_url` 取
`$('① 规范化输入与识别平台').item.json.url`，`raw.source` 标注来源，`needs_manual` 按有无 title/body 判定。
字段路径（如小红书 `data.note`、抖音 `aweme_detail`、B站 `data.View`）是 best-effort，真跑后按实际返回微调。

**⑰ 未支持平台转手动**：输出 needs_manual=true，raw.note 提示手动粘贴。

**㉑ 合并视频信息**：取 `$('⑱ 汇合ExtractedPost').item.json` 为 base，从 Gemini `candidates[0].content.parts`
拼文本、`JSON.parse` 提取，把视频要点并进 body、transcript 写进 video。

**㉒ 构建裂变Prompt**：读入 ExtractedPost 与 `$('①…').options`，产出 `{ system, user, platform, extracted }`。
system 要求只输出 JSON（platform/title/body/tags/cover_suggestion/image_prompts/alt_titles）。

**㉔ 解析文案为GeneratedPost**：从 DeepSeek `choices[0].message.content` 解析 JSON，容错兜底，标准化 tags。

**㉕ 构建图片Prompts与敏感词改写**：由 cover_suggestion + image_prompts + 兜底场景取前 4 条；对含
真实球员/球队/赛事词的 prompt 抽象成「虚构运动员」；按 image_mode 追加复刻/原创约束；输出
`{ prompts, image_mode, reference_images, cover_prompt }`。

**㉙ 整理图片结果**：从图片 API 响应 `data[0]` 取 url（base64 补 data: 前缀），输出 `{ images:[{id,status,url,caption}], image_raw }`。

**㉚ 整合成品artifact**：汇总 `$('㉔…')` 文案、`$('㉒…').extracted`、`$('㉕…').image_mode` 与图片，
拼 `final_text`，输出 `{ provider, extracted, copy, images, image_mode, final_text }`。

> 参考实现里每个 jsCode 的完整源码可用 `get_workflow_details kefH5JsrTxjpUC0a` 原样取出复用。

## HTTP body 模板（表达式返回对象）

- Gemini：`={{ { "contents": [ { "role": "user", "parts": [ { "file_data": { "mime_type": "video/mp4", "file_uri": $json.video.url } }, { "text": "你是短视频分镜逆向工程师。请只输出JSON：{title, body, tags, transcript}。" } ] } ] } }}`
- DeepSeek：`={{ { "model": "deepseek-chat", "messages": [ { "role": "system", "content": $json.system }, { "role": "user", "content": $json.user } ], "temperature": 1.1, "response_format": { "type": "json_object" } } }}`
- 文生图：`={{ { "model": "image2", "prompt": $json.cover_prompt, "size": "1024x1792" } }}`
- 图生图：`={{ { "model": "image2", "prompt": $json.cover_prompt, "size": "1024x1792", "image": $json.reference_images } }}`

## 连线表

39 条。IF/Switch 用 `sourceIndex` 选出口（0-based）；其余默认 0。

```
Webhook·一键请求 → ①
① → ②
②(0) → ③        ②(1) → ④
③ → ⑱
④(0) → ⑤ → ⑥ → ⑦ → ⑱
④(1) → ⑧ → ⑨ → ⑱
④(2) → ⑩ → ⑪ → ⑱
④(3) → ⑫ → ⑬ → ⑭ → ⑱
④(4) → ⑮ → ⑯ → ⑱
④(5) → ⑰ → ⑱
⑱ → ⑲
⑲(0) → ⑳ → ㉑ → ㉒
⑲(1) → ㉒
㉒ → ㉓ → ㉔ → ㉕ → ㉖
㉖(0) → ㉗ → ㉙
㉖(1) → ㉘ → ㉙
㉙ → ㉚ → ㉛
```

## 凭据对照表

10 个 HTTP 节点用 generic 凭据，导入后在 n8n 里给它们选/建一次（同名复用）：

| 凭据名 | 类型 | 节点 | key 来源 |
|---|---|---|---|
| `TikHub API` | Bearer | ⑤⑥⑧⑩⑬ | `TIKHUB_API_KEY` |
| `极致了(大家啦) API` | Query Auth（`key`） | ⑮ | `JIZHILE_API_KEY` |
| `Gemini API` | Header（`x-goog-api-key`） | ⑳ | `GEMINI_API_KEY` |
| `DeepSeek API` | Bearer | ㉓ | `DEEPSEEK_API_KEY` |
| `图片生成 API` | Bearer | ㉗㉘ | `IMAGE_GENERATION_API_KEY` |
