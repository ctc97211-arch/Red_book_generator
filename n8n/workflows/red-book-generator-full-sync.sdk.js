import { workflow, node, trigger } from '@n8n/workflow-sdk';

const rewriteCode = `
const req = $input.first().json.body ?? $input.first().json;
const env = globalThis.process?.env ?? {};
const baseUrl = (env.DEEPSEEK_BASE_URL || 'https://api.deepseek.com').replace(/\\/$/, '');
const apiKey = env.DEEPSEEK_API_KEY;
if (!apiKey) throw new Error('Missing DEEPSEEK_API_KEY in n8n environment variables.');
const system = req.system || 'You are a social content rewrite assistant. Return valid JSON only.';
const user = req.user || JSON.stringify({ extracted: req.extracted, options: req.options }, null, 2);
const response = await fetch(baseUrl + '/chat/completions', {
  method: 'POST',
  headers: {
    Authorization: 'Bearer ' + apiKey,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    model: env.DEEPSEEK_MODEL || 'deepseek-chat',
    messages: [
      { role: 'system', content: system },
      { role: 'user', content: user },
    ],
    temperature: 1.1,
    response_format: { type: 'json_object' },
  }),
});
const data = await response.json();
if (!response.ok) throw new Error('DeepSeek request failed: ' + JSON.stringify(data).slice(0, 500));
const text = data?.choices?.[0]?.message?.content || '';
let parsed;
try {
  parsed = JSON.parse(text);
} catch (error) {
  const match = text.match(/\\{[\\s\\S]*\\}/);
  if (!match) throw error;
  parsed = JSON.parse(match[0]);
}
const tags = Array.isArray(parsed.tags) ? parsed.tags : (parsed.tags ? [String(parsed.tags)] : []);
return [{ json: {
  platform: parsed.platform || req.target_content_type || req.platform || 'unknown',
  title: parsed.title || '',
  body: parsed.body || '',
  tags: tags.map(tag => String(tag).trim().replace(/^#/, '')).filter(Boolean),
  cover_suggestion: parsed.cover_suggestion || null,
  image_prompts: Array.isArray(parsed.image_prompts) ? parsed.image_prompts : [],
  style_notes: parsed.style_notes || null,
  alt_titles: Array.isArray(parsed.alt_titles) ? parsed.alt_titles : [],
}}];
`;

const imageCode = `
const req = $input.first().json.body ?? $input.first().json;
const env = globalThis.process?.env ?? {};
const endpoint = env.IMAGE_GENERATION_API_URL || 'https://ark.cn-beijing.volces.com/api/v3/images/generations';
const apiKey = env.IMAGE_GENERATION_API_KEY;
if (!apiKey) throw new Error('Missing IMAGE_GENERATION_API_KEY in n8n environment variables.');
const prompts = Array.isArray(req.prompts) ? req.prompts.slice(0, 4) : [];
const images = [];
for (let i = 0; i < prompts.length; i += 1) {
  const prompt = String(prompts[i]).replace(/\\s+/g, ' ').trim() + '。要求：原创画面，不使用真实人物肖像、真实品牌 logo、赛事标识或版权角色，不出现可识别文字。';
  const response = await fetch(endpoint, {
    method: 'POST',
    headers: {
      Authorization: 'Bearer ' + apiKey,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      model: env.IMAGE_GENERATION_MODEL || 'doubao-seedream-5-0-260128',
      prompt,
      sequential_image_generation: 'disabled',
      response_format: 'url',
      size: env.IMAGE_GENERATION_SIZE || '2K',
      stream: false,
      watermark: true,
    }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error('Image request failed: ' + JSON.stringify(data).slice(0, 500));
  const item = data?.data?.[0] || {};
  const url = item.url || item.image_url || item.output_url || null;
  images.push({
    id: 'img-' + (i + 1),
    status: url ? 'done' : 'pending_api',
    url,
    prompt: prompts[i],
    caption: '图 ' + (i + 1),
    meta: { provider: 'volcengine-ark-seedream', raw: item },
  });
}
return [{ json: { images, request: req } }];
`;

const videoCode = `
const req = $input.first().json.body ?? $input.first().json;
const env = globalThis.process?.env ?? {};
const apiKey = env.GEMINI_API_KEY;
if (!apiKey) throw new Error('Missing GEMINI_API_KEY in n8n environment variables.');
const model = env.GEMINI_VIDEO_MODEL || 'gemini-3.5-flash';
const baseUrl = (env.GEMINI_API_BASE_URL || 'https://generativelanguage.googleapis.com').replace(/\\/$/, '');
const videoUrl = req.video_url;
if (!videoUrl) throw new Error('Missing video_url.');
const prompt = '你是短视频分镜逆向工程师。请输出 JSON：{"title":"...","body":"...","tags":[],"transcript":"...","summary":"..."}。body 要包含画面、口播、场景顺序和可复用内容要点。';
const response = await fetch(baseUrl + '/v1beta/models/' + model + ':generateContent', {
  method: 'POST',
  headers: {
    [env.GEMINI_API_KEY_HEADER || 'x-goog-api-key']: apiKey,
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    contents: [{ role: 'user', parts: [
      { file_data: { mime_type: req.mime_type || 'video/mp4', file_uri: videoUrl } },
      { text: prompt },
    ] }],
  }),
});
const data = await response.json();
if (!response.ok) throw new Error('Gemini request failed: ' + JSON.stringify(data).slice(0, 500));
const text = data?.candidates?.[0]?.content?.parts?.map(part => part.text || '').join('\\n') || data?.output_text || '';
let parsed = {};
try { parsed = JSON.parse(text.match(/\\{[\\s\\S]*\\}/)?.[0] || text); } catch (_) { parsed = { body: text }; }
const extracted = {
  platform: req.platform || 'video',
  source_url: req.source_url || videoUrl,
  title: parsed.title || '视频内容分析',
  body: parsed.body || parsed.summary || text,
  tags: Array.isArray(parsed.tags) ? parsed.tags : [],
  author: {},
  images: [],
  video: { url: videoUrl, transcript: parsed.transcript || parsed.summary || null },
  metrics: {},
  raw: { source: 'n8n_gemini_video', model, data },
  fetched_at: new Date().toISOString(),
  needs_manual: false,
};
return [{ json: { extracted } }];
`;

const extractCode = `
const req = $input.first().json.body ?? $input.first().json;
const url = req.url || req.source_url || '';
const detect = (value) => {
  const u = String(value || '').toLowerCase();
  if (u.includes('xiaohongshu.com') || u.includes('xhslink.com')) return 'xiaohongshu';
  if (u.includes('douyin.com') || u.includes('iesdouyin')) return 'douyin';
  if (u.includes('bilibili.com') || u.includes('b23.tv')) return 'bilibili';
  if (u.includes('mp.weixin.qq.com') || u.includes('__biz=')) return 'wechat_article';
  if (u.includes('channels.weixin.qq.com') || u.includes('finder.video.qq.com')) return 'wechat_video';
  if (u.includes('kuaishou.com') || u.includes('kwai')) return 'kuaishou';
  return 'unknown';
};
const platform = req.platform || detect(url);
const extracted = {
  platform,
  source_url: url,
  title: '',
  body: '',
  tags: [],
  author: {},
  images: [],
  metrics: {},
  raw: {
    source: 'n8n_extract_contract',
    note: 'This webhook is wired for the current app. Add TikHub/Jizhile HTTP nodes here to run extraction fully inside n8n; otherwise leave N8N_EXTRACT_WEBHOOK_URL empty and FastAPI will use local extractors.',
  },
  fetched_at: new Date().toISOString(),
  needs_manual: true,
};
return [{ json: { extracted } }];
`;

const rewriteWebhook = trigger({
  type: 'n8n-nodes-base.webhook',
  version: 2.1,
  config: {
    name: 'Webhook - post-rewrite',
    parameters: { httpMethod: 'POST', path: 'post-rewrite-full-sync', responseMode: 'responseNode' },
  },
});
const rewrite = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: { name: 'Rewrite via DeepSeek', parameters: { jsCode: rewriteCode } },
});
const respondRewrite = node({
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: { name: 'Respond - post-rewrite', parameters: { respondWith: 'json', responseBody: '={{ $json }}' } },
});

const imagesWebhook = trigger({
  type: 'n8n-nodes-base.webhook',
  version: 2.1,
  config: {
    name: 'Webhook - post-images',
    parameters: { httpMethod: 'POST', path: 'post-images', responseMode: 'responseNode' },
  },
});
const images = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: { name: 'Generate Images via Seedream', parameters: { jsCode: imageCode } },
});
const respondImages = node({
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: { name: 'Respond - post-images', parameters: { respondWith: 'json', responseBody: '={{ $json }}' } },
});

const videoWebhook = trigger({
  type: 'n8n-nodes-base.webhook',
  version: 2.1,
  config: {
    name: 'Webhook - post-video-analyze',
    parameters: { httpMethod: 'POST', path: 'post-video-analyze', responseMode: 'responseNode' },
  },
});
const video = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: { name: 'Analyze Video via Gemini', parameters: { jsCode: videoCode } },
});
const respondVideo = node({
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: { name: 'Respond - post-video-analyze', parameters: { respondWith: 'json', responseBody: '={{ $json }}' } },
});

const extractWebhook = trigger({
  type: 'n8n-nodes-base.webhook',
  version: 2.1,
  config: {
    name: 'Webhook - post-extract',
    parameters: { httpMethod: 'POST', path: 'post-extract', responseMode: 'responseNode' },
  },
});
const extract = node({
  type: 'n8n-nodes-base.code',
  version: 2,
  config: { name: 'Extract Contract', parameters: { jsCode: extractCode } },
});
const respondExtract = node({
  type: 'n8n-nodes-base.respondToWebhook',
  version: 1.5,
  config: { name: 'Respond - post-extract', parameters: { respondWith: 'json', responseBody: '={{ $json }}' } },
});

export default workflow('red-book-generator-full-sync', 'Red Book Generator Full Sync')
  .add(rewriteWebhook).to(rewrite).to(respondRewrite)
  .add(imagesWebhook).to(images).to(respondImages)
  .add(videoWebhook).to(video).to(respondVideo)
  .add(extractWebhook).to(extract).to(respondExtract);
