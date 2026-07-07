"use strict";

const $ = (sel) => document.querySelector(sel);

const state = {
  jobId: null,
  artifact: null,
  liveArtifact: null,           // 打开历史前，先把当前的生成结果快照下来，便于返回
  viewingHistory: false,        // 当前结果面板展示的是历史记录，而非本次生成
  extracted: null,
  phase: "idle",                 // idle | running | done
  macro: "idle",                 // idle | read | organize | gen | done
  serverStages: [],
  serverPercent: 0,
  pct: { read: 0, organize: 0, write: 0, image: 0 },      // 视觉平滑值
  targets: { read: 0, organize: 0, write: 0, image: 0 },  // 后端目标
  overallShown: 0,
  // 计时
  t0: 0, elapsedTimer: null,
  progressTimer: null,
  // 打字机
  typeTarget: "", typeIndex: 0, typeTimer: null, typeSource: "",
  writeBackendDone: false,
  // 图片引擎
  img: null, imgStart: 0, imgTimer: null,
  imgBackendDone: false, realImageUrls: [],
  genStarted: false,
  previewVariantIdx: null, previewImageIdx: null,
  // 提取进度（保留）
  extractProgress: 0, extractProgressTimer: null, extractProgressStep: 0,
  videoPollTimer: null, videoPollTaskId: null, videoPollAttempts: 0,
};

const VIDEO_HINT_PLATFORMS = new Set(["xiaohongshu", "douyin", "kuaishou", "bilibili", "wechat_video"]);
const EXTRACT_STEPS = {
  normal: [
    { at: 0, title: "正在提取信息", text: "正在连接内容源，准备读取链接。" },
    { at: 24, title: "正在读取页面", text: "正在抓取标题、正文、图片和作者信息。" },
    { at: 52, title: "正在整理内容", text: "正在把原帖信息整理成可编辑字段。" },
    { at: 76, title: "即将完成", text: "还差一点，完成后会自动写入下方编辑区。" },
  ],
  video: [
    { at: 0, title: "正在提取视频信息", text: "视频解析会比图文更久，请保持页面打开。" },
    { at: 20, title: "正在读取视频链接", text: "正在获取视频地址、封面和基础描述。" },
    { at: 44, title: "正在解析视频内容", text: "正在识别画面、字幕或口播信息。" },
    { at: 68, title: "正在整理视频要点", text: "正在把视频内容整理成标题、正文和标签。" },
    { at: 86, title: "仍在处理中", text: "视频分析还在继续，完成后会自动更新编辑区。" },
  ],
};
const PROVIDER_CN = { n8n: "n8n 工作流", deepseek: "DeepSeek", claude: "Claude", mock: "本地模板(mock)" };
const PLATFORM_CN = {
  unknown: "未知", xiaohongshu: "小红书", douyin: "抖音", kuaishou: "快手",
  bilibili: "B站", wechat_article: "公众号", wechat_video: "视频号",
};
const TILE_BG = [
  "linear-gradient(135deg,#1c3a6e,#38e0ff)",
  "linear-gradient(135deg,#3d2f6e,#ff5da2)",
  "linear-gradient(135deg,#1c3a6e,#5b7bff)",
  "linear-gradient(135deg,#2f3a6e,#38e0ff)",
];
const COVER_BG = [
  "linear-gradient(135deg,#3d5edb,#38e0ff)",
  "linear-gradient(135deg,#ff5da2,#ff9a3d)",
  "linear-gradient(135deg,#7b5dff,#38e0ff)",
  "linear-gradient(135deg,#35e6a0,#38b6ff)",
  "linear-gradient(135deg,#ffb35c,#ff5da2)",
  "linear-gradient(135deg,#38e0ff,#5b7bff)",
  "linear-gradient(135deg,#ff8a3d,#ffd166)",
  "linear-gradient(135deg,#5b7bff,#7b5dff)",
];
const LOG_DEFS = [
  { t: "00:00.1", text: "▸ 连接内容源 …", c: "#7fe3ff" },
  { t: "00:00.4", text: "✓ 响应 200 OK · 386ms", c: "#7be8bf" },
  { t: "00:00.7", text: "▸ 解析正文结构 · 提取正文", c: "#7fe3ff" },
  { t: "00:01.1", text: "▸ 识别配图 · 主图已定位", c: "#c9b8ff" },
  { t: "00:01.5", text: "✓ 内容读取完成", c: "#7be8bf" },
];
const CHIP_DEFS = ["出租屋改造", "低成本", "软装", "氛围感", "暖光小物", "香薰", "出片", "租房好物", "松弛感", "性价比"];
const CHIP_PALETTE = [
  { color: "#7fe3ff", bg: "rgba(56,224,255,.1)", border: "rgba(56,224,255,.4)", glow: "rgba(56,224,255,.22)" },
  { color: "#ff9ac6", bg: "rgba(255,93,162,.1)", border: "rgba(255,93,162,.4)", glow: "rgba(255,93,162,.22)" },
  { color: "#ffd166", bg: "rgba(255,209,102,.08)", border: "rgba(255,209,102,.38)", glow: "rgba(255,209,102,.2)" },
  { color: "#7be8bf", bg: "rgba(53,230,160,.09)", border: "rgba(53,230,160,.38)", glow: "rgba(53,230,160,.2)" },
];
const FEED_PALETTE = ["#c9b8ff", "#7fe3ff", "#ffd166", "#ff9ac6"];
const OUTLINE_DEFS = [
  { label: "标题", at: 8 }, { label: "开头", at: 26 }, { label: "卖点·1", at: 46 },
  { label: "卖点·2", at: 62 }, { label: "卖点·3", at: 78 }, { label: "结尾", at: 92 },
];
const MASCOT_ACCENT = { idle: "#7fc8ff", read: "#38e0ff", organize: "#c9b8ff", gen: "#ff9ac6", done: "#7be8bf" };
const HEADLINES = {
  idle: ["准备好了吗", "贴上链接，点一下开始，全程都看得见"],
  read: ["正在读取你的链接", "抓取页面、解析文字和配图，右侧同步扫描原文"],
  organize: ["正在帮你抓重点", "关键词一个个亮起来，就是它抓到的卖点"],
  gen: ["文案和配图，正在同时进行", "左边逐字写文案，右边四张图并行出图，互不等待"],
  done: ["全部搞定，来看看效果", "挑一张喜欢的卡片，点开看看完整效果"],
};
const STREAM_TEXT = ("▸ fetch 200 OK ▸ tokens 1.2k ▸ 并行去噪 ×4 ▸ sampler DPM++ ▸ steps 28 ▸ cfg 6.5 ▸ vae decode ▸ 语义对齐 0.93 ▸ 重写文案 ▸ 情绪 温和松弛 ").repeat(4);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------- 背景星光 ---------- */
function spawnTwinkles() {
  const host = $("#twinkles");
  if (!host) return;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < 12; i++) {
    const el = document.createElement("span");
    el.className = "twinkle";
    el.style.left = (Math.random() * 100).toFixed(1) + "%";
    el.style.top = (Math.random() * 100).toFixed(1) + "%";
    el.style.setProperty("--dur", (2 + Math.random() * 3).toFixed(1) + "s");
    el.style.animationDelay = (Math.random() * 3).toFixed(1) + "s";
    el.style.background = Math.random() > 0.5 ? "#38e0ff" : "#ff8a3d";
    el.style.boxShadow = "0 0 6px " + el.style.background;
    frag.appendChild(el);
  }
  host.appendChild(frag);
}

/* ---------- 通用工具 ---------- */
function toast(msg, type = "info") {
  const t = document.createElement("div");
  t.className = `toast toast-${type}`;
  t.textContent = msg;
  $("#toasts").appendChild(t);
  requestAnimationFrame(() => t.classList.add("show"));
  setTimeout(() => { t.classList.remove("show"); setTimeout(() => t.remove(), 300); }, 3600);
}
async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch (_) {}
    throw new Error(detail);
  }
  return res.json();
}
function escapeHtml(v) { return String(v || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }
function escapeAttr(v) { return escapeHtml(v).replace(/"/g, "&quot;"); }
function clamp(n, min, max) { const v = Number.isFinite(n) ? n : min; return Math.max(min, Math.min(max, v)); }
function fmtClock(sec) { const m = Math.floor(sec / 60), ss = sec % 60; return `${String(m).padStart(2, "0")}:${ss.toFixed(1).padStart(4, "0")}`; }

/* ---------- 初始化 ---------- */
async function fillSample() {
  resetExtractProgress();
  setBusy("#sampleBtn", true);
  try {
    const data = await api("/api/sample");
    $("#url").value = data.source_url || "";
    $("#sourcePlatform").value = data.platform || "auto";
    $("#sourceType").value = "note";
    populateEditor(data, "样例信息已填入，可展开「提取信息」编辑后再出稿");
    openEditorFold();
    toast("已填入样例信息", "success");
  } catch (e) {
    toast("加载样例失败：" + e.message, "error");
  } finally {
    setBusy("#sampleBtn", false);
  }
}

async function extractInfo() {
  const url = $("#url").value.trim();
  if (!url) {
    const manual = readEditedExtracted(false);
    if (manual) {
      state.extracted = manual;
      populateEditor(manual, "已使用你手动填写的信息");
      toast("已读取手动填写的信息", "success");
      return;
    }
    toast("请先粘贴链接，或展开「提取信息」手动填写标题/正文", "warn");
    openEditorFold();
    return;
  }
  setBusy("#extractBtn", true);
  $("#extractBtn").textContent = "提取中...";
  stopVideoTranscriptionPolling();
  startExtractProgress();
  try {
    const data = await api("/api/extract", { method: "POST", body: JSON.stringify({ url, ...readSourceHints() }) });
    populateEditor(data, data.needs_manual ? "接口没有抓到完整内容，请手动补全后出稿" : "信息已提取，可编辑后出稿");
    openEditorFold();
    const note = data.raw && data.raw.note ? "：" + data.raw.note : "";
    const videoWarning = videoExtractWarning(data);
    const videoPending = maybeStartVideoTranscriptionPolling(data);
    completeExtractProgress(data.needs_manual);
    if (videoPending) {
      toast("视频口播仍在转写，完成后会自动写入编辑区。", "warn");
    } else if (videoWarning) {
      toast(videoWarning, "warn");
    } else {
      toast(data.needs_manual ? "需要手动补全" + note : "提取完成", data.needs_manual ? "warn" : "success");
    }
  } catch (e) {
    failExtractProgress(e.message);
    toast("提取失败：" + e.message, "error");
  } finally {
    $("#extractBtn").textContent = "提取信息";
    setBusy("#extractBtn", false);
  }
}

function openEditorFold() { const fold = document.querySelector(".editor-fold"); if (fold) fold.open = true; }

function populateEditor(extracted, statusText) {
  state.extracted = extracted || null;
  const d = extracted || {};
  $("#editPlatform").value = d.platform || "unknown";
  $("#editAuthor").value = (d.author && d.author.name) || "";
  $("#editTitle").value = d.title || "";
  $("#editBody").value = d.body || "";
  $("#editTags").value = (d.tags || []).map((t) => "#" + t).join(" ");
  $("#imageMode").value = (d.raw && d.raw.image_generation_mode) || "high_fidelity";
  const sourceImageCount = (d.images || []).length;
  const defaultImageCount = clamp(sourceImageCount || 4, 1, 10);
  $("#imageCount").value = String(defaultImageCount);
  $("#imageCountHint").textContent = sourceImageCount
    ? `默认与原链接图片数量一致（${sourceImageCount} 张），可调整`
    : "原链接未含图片，默认生成 4 张，可调整";
  $("#editorStatus").textContent = [statusText || "信息已更新，可继续编辑。", videoExtractStatus(d)].filter(Boolean).join(" · ");
}

function videoExtractStatus(extracted) {
  if (!extracted || !extracted.video) return "";
  if (extracted.video.transcript) return "已检测到视频，并写入口播转写";
  const raw = extracted.raw || {};
  if (raw.video_transcription_status === "done") return "视频音频转写已完成";
  if (raw.video_transcription_status === "pending") return "视频音频转写处理中，完成后会自动写入";
  if (raw.video_transcription_status === "failed") return "检测到视频，但音频转写失败";
  if (raw.video_transcription_status === "disabled") return "检测到视频，但未配置音频转写 API";
  if (raw.video_analysis_status === "failed") return "检测到视频，但视频理解失败";
  if (raw.video_analysis_status === "disabled") return "检测到视频，但未配置视频理解 API";
  if (raw.video_analysis_status === "missing_video_url") return "检测到视频，但平台没有返回可下载地址";
  return "已检测到视频";
}

function videoExtractWarning(extracted) {
  if (!extracted || !extracted.video) return "";
  const raw = extracted.raw || {};
  // 只要拿到了口播转写（或任一来源成功），就算提取成功，
  // 不因为另一路（如视觉理解）失败而弹失败警告，避免同一帖子结果忽好忽坏的观感。
  if (extracted.video.transcript || raw.video_transcription_status === "done") return "";
  if (raw.video_transcription_status !== "failed" && raw.video_analysis_status !== "failed") return "";
  const note = String(raw.note || "").trim();
  if (!note) return videoExtractStatus(extracted);
  return note.length > 260 ? note.slice(0, 260) + "..." : note;
}

function maybeStartVideoTranscriptionPolling(extracted) {
  const raw = (extracted && extracted.raw) || {};
  const taskId = raw.video_transcription_task_id;
  if (raw.video_transcription_status !== "pending" || !taskId) return false;

  stopVideoTranscriptionPolling();
  state.videoPollTaskId = taskId;
  state.videoPollAttempts = 0;

  const poll = async () => {
    state.videoPollAttempts += 1;
    try {
      const qs = new URLSearchParams({
        source_url: extracted.source_url || "",
        platform: extracted.platform || "video",
      });
      const result = await api(`/api/video/transcription/${encodeURIComponent(taskId)}?${qs.toString()}`);
      if (result.status === "done") {
        stopVideoTranscriptionPolling();
        const merged = mergeVideoTranscriptionResult(readEditedExtracted(false) || state.extracted || extracted, result);
        populateEditor(merged, "视频口播转写已完成，已自动写入。");
        toast("视频口播转写完成，已写入编辑区", "success");
        return;
      }
      if (result.status === "failed") {
        stopVideoTranscriptionPolling();
        toast(result.error || "视频口播转写失败", "error");
        return;
      }
      updateEditorStatusSuffix(`视频音频转写处理中（${result.task_status || "ONGOING"}）`);
      if (state.videoPollAttempts >= 60) {
        stopVideoTranscriptionPolling();
        toast("视频口播转写长时间未完成，请稍后重新提取或检查视频地址。", "warn");
      }
    } catch (e) {
      if (state.videoPollAttempts >= 3) {
        stopVideoTranscriptionPolling();
        toast("视频转写状态查询失败：" + e.message, "warn");
      }
    }
  };

  state.videoPollTimer = setInterval(poll, 10000);
  setTimeout(poll, 1500);
  return true;
}

function stopVideoTranscriptionPolling() {
  if (state.videoPollTimer) clearInterval(state.videoPollTimer);
  state.videoPollTimer = null;
  state.videoPollTaskId = null;
  state.videoPollAttempts = 0;
}

function mergeVideoTranscriptionResult(current, result) {
  const transcript = String(result.transcript || (result.extracted && result.extracted.video && result.extracted.video.transcript) || "").trim();
  if (!transcript) return current;
  const next = JSON.parse(JSON.stringify(current || {}));
  next.video = { ...(next.video || {}), transcript };
  const body = String(next.body || "").trim();
  if (!body.includes(transcript)) {
    next.body = [body, "【视频音频转写】\n" + transcript].filter(Boolean).join("\n\n");
  }
  next.raw = {
    ...(next.raw || {}),
    video_transcription_status: "done",
    video_transcription_task_id: result.task_id,
    video_transcription_task_status: result.task_status,
    video_transcription_result: result.extracted && result.extracted.raw,
  };
  next.needs_manual = false;
  state.extracted = next;
  return next;
}

function updateEditorStatusSuffix(suffix) {
  const el = $("#editorStatus");
  if (!el) return;
  const base = (el.textContent || "信息已更新，可继续编辑。").split(" · ")[0];
  el.textContent = [base, suffix].filter(Boolean).join(" · ");
}

function readSourceHints() {
  const platform = $("#sourcePlatform").value || "auto";
  const sourceType = $("#sourceType").value || "auto";
  return {
    platform: platform === "auto" ? null : platform,
    source_type: sourceType === "auto" ? null : sourceType,
  };
}

function setBusy(sel, busy) { const b = $(sel); if (b) { b.disabled = busy; b.classList.toggle("busy", busy); } }

/* ---------- 提取进度动画（保留原有功能） ---------- */
function isVideoExtractLikely() {
  const sourceType = $("#sourceType") && $("#sourceType").value;
  const platform = $("#sourcePlatform") && $("#sourcePlatform").value;
  const url = ($("#url") && $("#url").value || "").toLowerCase();
  return sourceType === "video"
    || VIDEO_HINT_PLATFORMS.has(platform)
    || url.includes("xiaohongshu.com")
    || url.includes("xhslink.com")
    || /\.(mp4|mov|m4v|webm|m3u8)(\?|#|$)/.test(url);
}
function currentExtractSteps() { return isVideoExtractLikely() ? EXTRACT_STEPS.video : EXTRACT_STEPS.normal; }
function startExtractProgress() {
  stopExtractProgressTimer();
  state.extractProgress = 6;
  state.extractProgressStep = 0;
  renderExtractProgress("running");
  state.extractProgressTimer = setInterval(() => {
    const maxBeforeDone = 92;
    const current = state.extractProgress;
    const speed = current < 35 ? 3.8 : current < 70 ? 2.4 : 0.9;
    state.extractProgress = Math.min(maxBeforeDone, current + speed + Math.random() * 1.6);
    renderExtractProgress("running");
  }, 420);
}
function completeExtractProgress(needsManual) {
  stopExtractProgressTimer();
  state.extractProgress = 100;
  renderExtractProgress("done", {
    title: needsManual ? "已提取到部分信息" : "信息提取完成",
    text: needsManual ? "已写入编辑区，缺失的内容可以手动补全。" : "已写入编辑区，可以检查后继续出稿。",
  });
}
function failExtractProgress(message) {
  stopExtractProgressTimer();
  state.extractProgress = Math.max(8, state.extractProgress || 8);
  renderExtractProgress("error", { title: "提取失败", text: message || "接口没有返回可用内容，请检查链接后重试。" });
}
function resetExtractProgress() {
  stopExtractProgressTimer();
  state.extractProgress = 0;
  state.extractProgressStep = 0;
  const host = $("#extractProgress");
  if (host) host.hidden = true;
}
function stopExtractProgressTimer() { if (state.extractProgressTimer) clearInterval(state.extractProgressTimer); state.extractProgressTimer = null; }
function renderExtractProgress(status, override = null) {
  const host = $("#extractProgress");
  if (!host) return;
  const steps = currentExtractSteps();
  const pct = Math.round(clamp(state.extractProgress, 0, 100));
  const nextStep = steps.reduce((picked, item, index) => (pct >= item.at ? index : picked), 0);
  state.extractProgressStep = nextStep;
  const step = override || steps[nextStep] || steps[0];
  host.hidden = false;
  host.classList.toggle("running", status === "running");
  host.classList.toggle("done", status === "done");
  host.classList.toggle("error", status === "error");
  $("#extractProgressTitle").textContent = step.title;
  $("#extractProgressText").textContent = step.text;
  $("#extractProgressPercent").textContent = pct + "%";
  $("#extractProgressFill").style.width = pct + "%";
  const track = host.querySelector(".extract-progress-track");
  if (track) track.setAttribute("aria-valuenow", String(pct));
}

/* ---------- 头部 / 吉祥物 ---------- */
function overallPercent() {
  if (state.phase === "done") return 100;
  const p = state.pct;
  return Math.round(p.read * 0.12 + p.organize * 0.18 + p.write * 0.30 + p.image * 0.40);
}
function updateHeader() {
  const [h, s] = HEADLINES[state.macro] || HEADLINES.idle;
  $("#headline").textContent = h;
  $("#subline").textContent = s;
  $("#liveBadge").hidden = state.phase !== "running";
  const pct = overallPercent();
  state.overallShown = pct;
  $("#overallPercent").textContent = String(pct);
  $("#overallFill").style.width = pct + "%";
  const m = $("#mascot");
  if (m) m.style.setProperty("--accent", MASCOT_ACCENT[state.macro] || MASCOT_ACCENT.idle);
}
function startElapsedClock() {
  stopElapsedClock();
  state.t0 = performance.now();
  $("#elapsed").textContent = "0.0";
  state.elapsedTimer = setInterval(() => {
    $("#elapsed").textContent = ((performance.now() - state.t0) / 1000).toFixed(1);
  }, 100);
}
function stopElapsedClock() { if (state.elapsedTimer) clearInterval(state.elapsedTimer); state.elapsedTimer = null; }

/* ---------- 出稿主流程 ---------- */
async function doFission() {
  if (state.phase === "running") return;
  const extracted = readEditedExtracted(true);
  if (!extracted) { openEditorFold(); return; }

  const variantCount = clamp(parseInt($("#variantCount").value, 10), 1, 10);
  $("#variantCount").value = String(variantCount);
  const imageCount = clamp(parseInt($("#imageCount").value, 10), 1, 10);
  $("#imageCount").value = String(imageCount);
  const extraPromptOptions = readExtraPromptOptions();
  if (!extraPromptOptions) return;
  const options = {
    tone: $("#tone").value || null,
    length: $("#length").value || null,
    content_type: $("#contentType").value || "copy",
    image_mode: $("#imageMode").value || "high_fidelity",
    image_count: imageCount,
    ...extraPromptOptions,
  };

  state.typeSource = (extracted.title ? extracted.title + "\n" : "") + (extracted.body || "");

  startRun();
  $("#fissionBtn").textContent = "生成中…";
  setBusy("#fissionBtn", true);
  try {
    const { jobId } = await api("/api/pipeline/run", {
      method: "POST",
      body: JSON.stringify({
        url: $("#url").value.trim() || extracted.source_url || null,
        ...readSourceHints(),
        extracted, options, variant_count: variantCount,
      }),
    });
    state.jobId = jobId;
    await pollPipeline(jobId);
  } catch (e) {
    stopAllTimers();
    state.phase = "idle"; state.macro = "idle";
    renderStages(); updateHeader();
    toast("裂变失败：" + e.message, "error");
  } finally {
    $("#fissionBtn").textContent = state.phase === "done" ? "再做一份" : "一键出稿";
    setBusy("#fissionBtn", false);
  }
}

function startRun() {
  stopAllTimers();
  state.phase = "running";
  state.macro = "read";
  state.artifact = null;
  state.serverStages = [];
  state.serverPercent = 0;
  state.pct = { read: 0, organize: 0, write: 0, image: 0 };
  state.targets = { read: 0, organize: 0, write: 0, image: 0 };
  state.typeTarget = ""; state.typeIndex = 0;
  state.writeBackendDone = false;
  state.img = null; state.imgBackendDone = false; state.realImageUrls = [];
  state.genStarted = false;

  $("#resultPanel").hidden = true;
  $("#streamText").textContent = STREAM_TEXT;

  startElapsedClock();
  state.progressTimer = setInterval(ticker, 60);
  renderStages();
  updateHeader();
}

function readEditedExtracted(showToast = true) {
  const base = state.extracted || {};
  const title = $("#editTitle").value.trim();
  const body = $("#editBody").value.trim();
  if (!title && !body) {
    if (showToast) toast("请先提取信息，或展开「提取信息」填写标题/正文", "warn");
    return null;
  }
  const authorName = $("#editAuthor").value.trim();
  const sourceHints = readSourceHints();
  const editorPlatform = $("#editPlatform").value || "unknown";
  const platform = editorPlatform !== "unknown" ? editorPlatform : (sourceHints.platform || base.platform || "unknown");
  const imageMode = $("#imageMode").value || "high_fidelity";
  return {
    platform,
    source_url: $("#url").value.trim() || base.source_url || null,
    title, body,
    tags: parseTags($("#editTags").value),
    author: { ...(base.author || {}), name: authorName || null },
    images: base.images || [],
    video: base.video || null,
    metrics: base.metrics || {},
    raw: { ...(base.raw || {}), edited_by_user: true, user_source_type: sourceHints.source_type || "auto", image_generation_mode: imageMode },
    fetched_at: base.fetched_at || null,
    needs_manual: false,
  };
}

function readExtraPromptOptions() {
  const mode = $("#extraPromptMode").value || "none";
  if (mode === "none") return { extra_prompt_mode: "none", style_preset: null, custom_extra_prompt: null };
  if (mode === "custom") {
    const custom = $("#customExtraPrompt").value.trim();
    if (!custom) { toast("请先填写自定义提示词，或选择一个生成风格", "warn"); return null; }
    return { extra_prompt_mode: "custom", style_preset: null, custom_extra_prompt: custom };
  }
  return { extra_prompt_mode: "style", style_preset: mode, custom_extra_prompt: null };
}

function parseTags(text) {
  const out = [];
  String(text || "").split(/[\s,，#]+/).forEach((part) => {
    const item = part.trim().replace(/^#/, "");
    if (item && !out.includes(item)) out.push(item);
  });
  return out;
}
function parseLines(text) { return String(text || "").split(/\n+/).map((l) => l.trim()).filter(Boolean); }

/* ---------- 轮询 ---------- */
async function pollPipeline(jobId) {
  for (;;) {
    const job = await api("/api/pipeline/jobs/" + jobId);
    ingestJob(job);
    if (job.status === "done") {
      state.artifact = job.artifact;
      collectRealImages(job.artifact);
      state.writeBackendDone = true;
      state.imgBackendDone = true;
      await finishRun();
      toast("裂变结果已生成", "success");
      return;
    }
    if (job.status === "error") {
      stopAllTimers();
      state.phase = "idle"; state.macro = "idle";
      renderStages(); updateHeader();
      toast("裂变失败：" + (job.message || "未知错误"), "error");
      return;
    }
    await sleep(850);
  }
}

function ingestJob(job) {
  state.serverStages = job.stages || [];
  state.serverPercent = job.percent || 0;
  const stage = (id) => state.serverStages.find((s) => s.id === id) || {};
  const pctOf = (s) => (s.status === "done" ? 100 : (s.percent || 0));

  const ex = stage("extract"), rw = stage("rewrite"), im = stage("images");
  const exPct = pctOf(ex), rwPct = pctOf(rw), imPct = pctOf(im);

  state.targets.read = clamp((exPct / 70) * 100, 0, 100);
  state.targets.organize = clamp(((exPct - 70) / 30) * 100, 0, 100);
  state.targets.write = rwPct;
  state.targets.image = imPct;

  if (rw.status === "done") {
    state.writeBackendDone = true;
    if (job.artifact && job.artifact.variants && job.artifact.variants[0]) {
      const copy = job.artifact.variants[0].copy || {};
      const real = (copy.title ? copy.title + "\n" : "") + (copy.body || "");
      if (real.trim() && state.typeTarget !== real) startTypewriter(real);
    }
  }
  if (im.status === "done") state.imgBackendDone = true;
  if (job.artifact) collectRealImages(job.artifact);
}

function collectRealImages(artifact) {
  if (!artifact || !artifact.variants) return;
  const urls = [];
  artifact.variants.forEach((v) => (v.images || []).forEach((img) => { if (img.url) urls.push(img.url); }));
  state.realImageUrls = urls.slice(0, 4);
}

/* ---------- 主 ticker：驱动 macro 切换 + 平滑百分比 ---------- */
function ticker() {
  // 平滑 read/organize 朝目标推进
  ["read", "organize"].forEach((k) => {
    const cur = state.pct[k], tgt = state.targets[k];
    if (cur < tgt) {
      const gap = tgt - cur;
      state.pct[k] = Math.min(tgt, cur + Math.max(1, Math.round(gap * 0.28) + 1 + Math.floor(Math.random() * 3)));
    } else if (cur > tgt) { state.pct[k] = tgt; }
  });

  // macro 切换
  if (state.macro === "read" && state.pct.read >= 100) state.macro = "organize";
  if (state.macro === "organize" && state.pct.organize >= 100 && state.targets.organize >= 100) {
    state.macro = "gen";
  }
  if (state.macro === "gen" && !state.genStarted) startGen();

  renderStages();
  updateHeader();
}

/* ---------- 阶段渲染 ---------- */
function renderStages() {
  const running = state.phase === "running";
  const done = state.phase === "done";
  $("#stageRead").hidden = !(running && state.macro === "read");
  $("#stageOrg").hidden = !(running && state.macro === "organize");
  $("#stageGen").hidden = !(running && state.macro === "gen");
  $("#streamBar").hidden = !(running && state.macro === "gen");
  $("#resultPanel").hidden = !done;

  if (running && state.macro === "read") renderReadLogs();
  if (running && state.macro === "organize") renderChips();
  if (running && state.macro === "gen") renderGen();
}

function renderReadLogs() {
  const host = $("#readLog");
  if (!host) return;
  const n = Math.max(1, Math.ceil(state.pct.read / 100 * LOG_DEFS.length));
  let html = "";
  LOG_DEFS.slice(0, n).forEach((lg) => {
    html += `<div class="term-row"><span class="t-time">${escapeHtml(lg.t)}</span><span class="t-text" style="color:${lg.c}">${escapeHtml(lg.text)}</span></div>`;
  });
  html += `<div class="term-caret">▸ <i></i></div>`;
  host.innerHTML = html;
}

function chipSource() {
  const art = state.artifact;
  if (art && art.variants && art.variants[0] && art.variants[0].copy && (art.variants[0].copy.tags || []).length) {
    return art.variants[0].copy.tags.slice(0, 10);
  }
  const editTags = parseTags($("#editTags").value);
  if (editTags.length >= 4) return editTags.slice(0, 10);
  return CHIP_DEFS;
}
function renderChips() {
  const defs = chipSource();
  const p = state.pct.organize;
  const n = p >= 100 ? defs.length : Math.max(1, Math.floor(p / 100 * defs.length));
  $("#chipCount").textContent = `已提取 ${n} 个关键词`;
  const host = $("#chipCloud");
  let html = "";
  defs.slice(0, n).forEach((label, i) => {
    const c = CHIP_PALETTE[i % 4];
    const w = (0.99 - i * 0.05).toFixed(2);
    html += `<span class="kw" style="color:${c.color};background:${c.bg};border:1px solid ${c.border};box-shadow:0 0 16px ${c.glow}"><span>${escapeHtml(label)}</span><span class="kw-w">${w}</span></span>`;
  });
  host.innerHTML = html;
}

function renderGen() {
  const writeDone = state.writeBackendDone && state.pct.write >= 100;
  const imgAllDone = state.imgBackendDone && state.img && state.img.tiles.every((t) => t.s >= 28);

  // 编写文案
  renderTyped();
  const wp = Math.round(state.pct.write);
  $("#writeFill").style.width = wp + "%";
  $("#writeFill").classList.toggle("done", writeDone);
  $("#writeNum").innerHTML = `${wp}<small>%</small>`;
  $("#writeNum").classList.toggle("done", writeDone);
  const writePill = $("#writePill");
  writePill.textContent = writeDone ? "已完成" : "进行中";
  writePill.className = "pill " + (writeDone ? "pill-done" : "pill-run");
  $("#writeCard").classList.toggle("card-pulse", !writeDone);
  $("#typedCount").textContent = `${state.typeTarget.slice(0, state.typeIndex).length} 字`;
  $("#tokps").textContent = (writeDone ? "—" : String(30 + Math.floor(Math.random() * 26))) + " tok/s";
  $("#writeStatus").textContent = writeDone ? "✓ 定稿完成" : "语气校准中…";
  let ol = "";
  OUTLINE_DEFS.forEach((o) => {
    const on = state.pct.write >= o.at;
    ol += `<span class="ol ${on ? "on" : ""}">${on ? "✓" : "○"} ${o.label}</span>`;
  });
  $("#writeOutline").innerHTML = ol;

  // 生成配图
  const img = state.img;
  const doneN = img ? img.tiles.filter((t) => t.s >= 28).length : 0;
  const its = img ? (img.its || 0).toFixed(1) : "0.0";
  const total = img ? img.tiles.reduce((a, t) => a + t.s, 0) : 0;
  const eta = Math.max(0, Math.round((112 - total) / 8));
  $("#imgStage").textContent = "⟳ " + (imgAllDone ? "全部完成" : "并行去噪 ×4");
  $("#imgIts").textContent = its + " it/s";
  $("#imgEta").textContent = "剩余~" + eta + "s";
  $("#imgDone").textContent = `完成 ${doneN}/4`;
  renderTiles();
  renderFeed();
  const ip = Math.round(state.pct.image);
  $("#imgFill").style.width = ip + "%";
  $("#imgFill").classList.toggle("done", imgAllDone);
  $("#imgNum").innerHTML = `${ip}<small>%</small>`;
  $("#imgNum").classList.toggle("done", imgAllDone);
  const imgPill = $("#imgPill");
  imgPill.textContent = imgAllDone ? "已完成" : "进行中";
  imgPill.className = "pill " + (imgAllDone ? "pill-done" : "pill-run");
  $("#imageCard").classList.toggle("card-pulse", !imgAllDone);
}

function renderTiles() {
  const host = $("#imgTiles");
  if (!host) return;
  const img = state.img;
  let html = "";
  for (let i = 0; i < 4; i++) {
    const url = state.realImageUrls[i];
    const tile = img ? img.tiles[i] : { s: 0 };
    const dn = tile.s >= 28;
    if (url && dn) {
      html += `<div class="tile"><img src="${escapeAttr(url)}" alt="配图 ${i + 1}" /><div class="tile-label">✓</div></div>`;
    } else {
      const noiseOp = dn ? 0 : (1 - tile.s / 28).toFixed(2);
      const sweep = dn ? "" : `<div class="tile-sweep"></div>`;
      const label = dn ? "✓" : `${tile.s}/28`;
      html += `<div class="tile" style="background:${TILE_BG[i]}"><div class="tile-noise" style="opacity:${noiseOp}"></div>${sweep}<div class="tile-label">${label}</div></div>`;
    }
  }
  host.innerHTML = html;
}

function renderFeed() {
  const host = $("#imgFeed");
  if (!host || !state.img) return;
  let html = "";
  state.img.feed.forEach((f) => {
    html += `<div class="term-row"><span class="t-time">${escapeHtml(f.t)}</span><span class="t-text" style="color:${f.c}">${escapeHtml(f.text)}</span></div>`;
  });
  host.innerHTML = html;
}

/* ---------- gen：打字机 + 图片引擎 ---------- */
function startGen() {
  if (state.genStarted) return;
  state.genStarted = true;
  startTypewriter(state.typeSource || "正在把要点重新组织成更顺口的文案…");
  startImageEngine();
}

function startTypewriter(text) {
  stopTypewriter();
  state.typeTarget = text || "";
  state.typeIndex = 0;
  state.typeTimer = setInterval(() => {
    if (state.typeIndex >= state.typeTarget.length) {
      if (state.writeBackendDone) {
        state.pct.write = 100;
        stopTypewriter();
        checkDone();
        return;
      }
      // 后端还没给出真实文案：停在末尾、不清屏，等真实文本到来再重打
      state.pct.write = Math.min(96, state.pct.write);
      stopTypewriter();
      return;
    }
    state.typeIndex += 1 + Math.floor(Math.random() * 2);
    const prog = Math.round(Math.min(state.typeIndex, state.typeTarget.length) / state.typeTarget.length * 100);
    state.pct.write = state.writeBackendDone ? prog : Math.min(96, prog);
    if (state.macro === "gen") renderGen();
  }, 34);
}
function renderTyped() {
  const box = $("#writeText");
  if (!box) return;
  const typed = state.typeTarget.slice(0, Math.min(state.typeIndex, state.typeTarget.length));
  const head = escapeHtml(typed.slice(0, -1));
  const last = escapeHtml(typed.slice(-1));
  box.innerHTML = `${head}<span class="type-last">${last}</span><span class="caret"></span>`;
}
function stopTypewriter() { if (state.typeTimer) clearInterval(state.typeTimer); state.typeTimer = null; }

function startImageEngine() {
  stopImageEngine();
  const seed = () => 10000000 + Math.floor(Math.random() * 89999999);
  state.imgStart = performance.now();
  state.img = {
    tiles: [0, 1, 2, 3].map(() => ({ s: 0, seed: seed(), spd: 0.30 + Math.random() * 0.28 })),
    its: 6.5,
    feed: [{ t: fmtClock(0), text: "▸ 文本编码完成 · 4 张并行去噪启动", c: "#7fe3ff" }],
  };
  state.imgTimer = setInterval(imgTick, 120);
}
function imgTick() {
  const img = state.img;
  if (!img) return;
  const el = (performance.now() - state.imgStart) / 1000, ts = fmtClock(el);
  const push = (text, c) => { img.feed.push({ t: ts, text, c }); if (img.feed.length > 5) img.feed.shift(); };
  // 后端未完成时封顶在 27 步，避免视觉先于后端「完成」
  const cap = state.imgBackendDone ? 28 : 27;
  img.tiles.forEach((tile, i) => {
    if (tile.s >= 28) return;
    const prev = tile.s;
    if (tile.s < cap && Math.random() < tile.spd) tile.s = Math.min(cap, tile.s + 1);
    if (prev < 1 && tile.s >= 1) push(`[图${i + 1}] 开始扩散 · seed ${tile.seed}`, FEED_PALETTE[i]);
    else if (prev < 14 && tile.s >= 14) push(`[图${i + 1}] 去噪 14/28 · 语义对齐 ${(0.62 + Math.random() * 0.14).toFixed(2)}`, FEED_PALETTE[i]);
    if (prev < 28 && tile.s >= 28) push(`[图${i + 1}] ✓ 出图 1024×1365 · ${el.toFixed(1)}s`, "#7be8bf");
  });
  const act = img.tiles.filter((t) => t.s < 28).length;
  img.its = +(act * (1.2 + Math.random() * 0.7)).toFixed(1);
  const total = img.tiles.reduce((a, t) => a + t.s, 0);
  const prog = Math.round(total / 112 * 100);
  state.pct.image = state.imgBackendDone ? prog : Math.min(96, prog);
  if (img.tiles.every((t) => t.s >= 28)) { stopImageEngine(); checkDone(); }
  if (state.macro === "gen") renderGen();
}
function stopImageEngine() { if (state.imgTimer) clearInterval(state.imgTimer); state.imgTimer = null; }

function checkDone() {
  if (state.writeBackendDone && state.pct.write >= 100 && state.imgBackendDone && state.img && state.img.tiles.every((t) => t.s >= 28)) {
    // 由 pollPipeline 的 done 分支统一收尾；此处仅确保收敛
  }
}

async function finishRun() {
  // 收尾：文案打满，图块补齐到 28
  if (state.genStarted) {
    stopTypewriter();
    if (state.typeTarget) state.typeIndex = state.typeTarget.length;
    state.pct.write = 100;
    if (!state.img) startImageEngine();
    state.img.tiles.forEach((t) => { t.s = 28; });
    stopImageEngine();
    state.pct.image = 100;
    state.macro = "gen";
    renderGen();
    await sleep(700);
  }
  stopAllTimers();
  state.phase = "done";
  state.macro = "done";
  state.pct = { read: 100, organize: 100, write: 100, image: 100 };
  renderStages();
  updateHeader();
  // 本次生成完成，这就是「当前结果」，退出历史查看状态。
  state.viewingHistory = false;
  state.liveArtifact = state.artifact;
  $("#historyBackBtn").hidden = true;
  renderFinal(state.artifact);
}

function stopAllTimers() {
  if (state.progressTimer) clearInterval(state.progressTimer); state.progressTimer = null;
  stopVideoTranscriptionPolling();
  stopTypewriter();
  stopImageEngine();
  stopElapsedClock();
}

/* ---------- 结果卡片墙 ---------- */
function normalizedVariants(artifact) {
  if (artifact && artifact.variants && artifact.variants.length) return artifact.variants;
  return [{
    index: 1, provider: artifact && artifact.provider, fallback: artifact && artifact.fallback,
    copy: (artifact && artifact.copy) || {}, images: (artifact && artifact.images) || [],
    image_request: artifact && artifact.image_request,
    image_mode: artifact && artifact.image_mode,
    image_api_ready: artifact && artifact.image_api_ready,
    image_error: artifact && artifact.image_error,
    final_text: (artifact && artifact.final_text) || "",
  }];
}

function imageStatusMessage(variant) {
  if (!variant) return "";
  if (variant.image_error) return `图片生成失败：${variant.image_error}`;
  const images = variant.images || [];
  const hasImageUrl = images.some((img) => img && img.url);
  if (!images.length || hasImageUrl) return "";
  if (variant.image_mode === "pending_api") return "图片 API 尚未接入，已保留图片提示词。";
  return "图片接口没有返回可用图片 URL，已保留图片提示词。";
}

function imageCardBadge(variant) {
  if (!imageStatusMessage(variant)) return "";
  if (variant && variant.image_error) return "图片生成失败";
  if (variant && variant.image_mode === "pending_api") return "待接入图片 API";
  return "无图片 URL";
}

function firstImageNotice(variants) {
  const withError = variants.find((v) => v && v.image_error);
  if (withError) return imageStatusMessage(withError);
  const withStatus = variants.find((v) => imageStatusMessage(v));
  return withStatus ? imageStatusMessage(withStatus) : "";
}

function renderFinal(artifact) {
  if (!artifact) return;
  $("#resultPanel").hidden = false;
  $("#resetBtn").hidden = false;

  const variants = normalizedVariants(artifact);
  const providers = [...new Set(variants.map((v) => PROVIDER_CN[v.provider] || v.provider).filter(Boolean))];
  const fallback = variants.find((v) => v.fallback);
  const note = $("#rProvider");
  note.textContent = fallback ? fallback.fallback : `${variants.length} 条裂变结果${providers.length ? " · " + providers.join(" / ") : ""}`;
  note.className = fallback ? "prov-note fallback" : "prov-note";

  const imageNotice = firstImageNotice(variants);
  const imageNoticeEl = $("#imageNotice");
  imageNoticeEl.textContent = imageNotice;
  imageNoticeEl.hidden = !imageNotice;

  renderDiagnostics(artifact.diagnostics);
  $("#variantList").innerHTML = variants.map(renderResultCard).join("");
  $("#imageRequest").textContent = JSON.stringify(variants.map((v) => ({ index: v.index, image_request: v.image_request || null })), null, 2);
}

const DIAG_ICON = { ok: "✅", warn: "⚠️", error: "❌", skip: "⏸️" };
const DIAG_OVERALL_TEXT = { ok: "全部顺利", warn: "部分有问题", error: "生成失败" };
function renderDiagnostics(diag) {
  const el = $("#diagnostics");
  if (!diag || !Array.isArray(diag.steps)) { el.hidden = true; el.innerHTML = ""; return; }
  el.hidden = false;
  el.className = "diagnostics diag-" + (diag.overall || "ok");
  const rows = diag.steps.map((s) => {
    const errs = (s.errors || []).filter(Boolean);
    const errHtml = errs.length
      ? `<div class="diag-errors">${errs.map((e) => `<div class="diag-err">${escapeHtml(e)}</div>`).join("")}</div>`
      : "";
    return `
      <div class="diag-row diag-${s.status}">
        <span class="diag-icon">${DIAG_ICON[s.status] || "•"}</span>
        <span class="diag-name">${escapeHtml(s.name)}</span>
        <span class="diag-detail">${escapeHtml(s.detail || "")}</span>
        ${errHtml}
      </div>`;
  }).join("");
  el.innerHTML = `
    <div class="diag-head">运行诊断 · ${DIAG_OVERALL_TEXT[diag.overall] || ""}</div>
    ${rows}`;
}
function renderResultCard(variant, idx) {
  const copy = variant.copy || {};
  const styleTag = (copy.tags && copy.tags[0]) || copy.cover_suggestion || "新版本";
  const coverImg = (variant.images || []).find((i) => i.url);
  const imageBadge = coverImg ? "" : imageCardBadge(variant);
  const coverInner = coverImg ? `<img src="${escapeAttr(coverImg.url)}" alt="封面" />` : "";
  const coverStyle = coverImg ? "background:#04101f" : "background:" + COVER_BG[idx % COVER_BG.length];
  return `
    <article class="rcard" data-index="${idx}" style="animation-delay:${(idx * 0.05).toFixed(2)}s">
      <div class="rcard-cover" style="${coverStyle}">
        ${coverInner}
        ${imageBadge ? `<span class="rcard-image-state">${escapeHtml(imageBadge)}</span>` : ""}
        <span class="rcard-tag">${escapeHtml(styleTag)}</span>
      </div>
      <div class="rcard-body">
        <div class="rcard-title">${escapeHtml(copy.title || "未命名标题")}</div>
        <div class="rcard-more">点击查看详情 →</div>
      </div>
    </article>`;
}

/* ---------- 模态框 ---------- */
function currentVariants() { return state.artifact ? normalizedVariants(state.artifact) : []; }
function openModal(idx) {
  const v = currentVariants()[idx];
  if (!v) return;
  const copy = v.copy || {};
  const imgs = variantImages(v);
  const coverImg = imgs[0];
  const styleTag = (copy.tags && copy.tags[0]) || copy.cover_suggestion || "新版本";
  $("#modalCover").style.cssText = coverImg ? "background:#04101f" : "background:" + COVER_BG[idx % COVER_BG.length];
  $("#modalCover").innerHTML = coverImg
    ? `<button class="phone-cover-button" data-index="${idx}" data-preview-image="0" aria-label="放大预览图 1"><img src="${escapeAttr(coverImg.url)}" alt="封面" /></button>`
    : "";
  const imageStatus = imageStatusMessage(v);
  $("#modalImages").innerHTML = imgs.length
    ? imgs.map((i, imageIdx) => `
      <button class="phone-image-btn" data-index="${idx}" data-preview-image="${imageIdx}" aria-label="放大预览图 ${imageIdx + 1}">
        <img src="${escapeAttr(i.url)}" alt="配图 ${imageIdx + 1}" />
      </button>
    `).join("")
    : (imageStatus ? `<div class="phone-image-empty">${escapeHtml(imageStatus)}</div>` : "");
  $("#modalTitle").textContent = copy.title || "未命名标题";
  $("#modalBody").textContent = copy.body || "";
  $("#modalTags").innerHTML = (copy.tags || []).map((t) => `<span>#${escapeHtml(t)}</span>`).join("");
  $("#modalStyleTag").textContent = styleTag;
  const imageButtons = imgs.map((_, imageIdx) =>
    `<button class="mbtn" data-index="${idx}" data-copy-image="${imageIdx}">复制图 ${imageIdx + 1}</button>` +
    `<button class="mbtn" data-index="${idx}" data-download-image="${imageIdx}">下载图 ${imageIdx + 1}</button>`
  ).join("");
  $("#modalCopybar").innerHTML = `
    <button class="mbtn" data-index="${idx}" data-copy="title">复制标题</button>
    <button class="mbtn" data-index="${idx}" data-copy="body">复制正文</button>
    <button class="mbtn" data-index="${idx}" data-copy="tags">复制标签</button>
    <button class="mbtn solid" data-index="${idx}" data-copy="all">复制全部</button>
    <button class="mbtn" data-index="${idx}" data-copy="prompts">复制图片提示词</button>
    ${imageButtons}`;
  $("#modal").hidden = false;
}
function closeModal() {
  closeImagePreview();
  $("#modal").hidden = true;
}

function openImagePreview(variantIdx, imageIdx) {
  const v = currentVariants()[variantIdx];
  const imgs = variantImages(v);
  if (!imgs.length) return;
  state.previewVariantIdx = variantIdx;
  state.previewImageIdx = clamp(imageIdx, 0, imgs.length - 1);
  updateImagePreview();
  $("#imagePreview").hidden = false;
}

function updateImagePreview() {
  const v = currentVariants()[state.previewVariantIdx];
  const imgs = variantImages(v);
  const imageIdx = clamp(state.previewImageIdx, 0, imgs.length - 1);
  const img = imgs[imageIdx];
  if (!img) return;
  state.previewImageIdx = imageIdx;
  $("#imagePreviewImg").src = img.url;
  $("#imagePreviewImg").alt = `配图 ${imageIdx + 1} 放大预览`;
  $("#imagePreviewCaption").textContent = `图 ${imageIdx + 1} / ${imgs.length}`;
  $("#imagePreviewPrev").disabled = imgs.length <= 1;
  $("#imagePreviewNext").disabled = imgs.length <= 1;
}

function moveImagePreview(delta) {
  if ($("#imagePreview").hidden) return;
  const v = currentVariants()[state.previewVariantIdx];
  const imgs = variantImages(v);
  if (imgs.length <= 1) return;
  const current = clamp(state.previewImageIdx, 0, imgs.length - 1);
  state.previewImageIdx = (current + delta + imgs.length) % imgs.length;
  updateImagePreview();
}

function closeImagePreview() {
  const preview = $("#imagePreview");
  if (!preview || preview.hidden) return;
  preview.hidden = true;
  state.previewVariantIdx = null;
  state.previewImageIdx = null;
  $("#imagePreviewImg").removeAttribute("src");
}

/* ---------- 复制 ---------- */
function imagePromptsText(variant) {
  const images = (variant && variant.images) || [];
  return images.map((img, i) => `图 ${i + 1}\n${img.prompt || ""}`).join("\n\n");
}

function variantText(variant) {
  const copy = (variant && variant.copy) || {};
  const tags = (copy.tags || []).map((t) => "#" + t).join(" ");
  return variant.final_text || `${copy.title || ""}\n\n${copy.body || ""}\n\n${tags}`.trim();
}

function variantImages(variant) {
  return ((variant && variant.images) || []).filter((img) => img && img.url);
}

function clipboardImageUrl(url) {
  const cleanUrl = String(url || "").trim();
  // data: 与同源本地图片可直接被浏览器读取，无需走代理。
  if (!cleanUrl || cleanUrl.startsWith("data:") || cleanUrl.startsWith("/")) return cleanUrl;
  return `/api/images/proxy?url=${encodeURIComponent(cleanUrl)}`;
}

async function writePlainText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (_) {
    const helper = document.createElement("textarea");
    helper.value = text; helper.setAttribute("readonly", "");
    helper.style.position = "fixed"; helper.style.left = "-9999px";
    document.body.appendChild(helper); helper.select();
    const ok = document.execCommand("copy"); helper.remove();
    return ok;
  }
}

async function copyText(text) {
  if (!text) { toast("没有可复制的内容", "warn"); return false; }
  const ok = await writePlainText(text);
  toast(ok ? "已复制到剪贴板" : "复制失败，请手动选择文本", ok ? "success" : "error");
  return ok;
}

async function responseErrorText(res) {
  try {
    const data = await res.json();
    return data.detail || res.statusText;
  } catch (_) {
    return res.statusText;
  }
}

function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("图片读取失败"));
    reader.readAsDataURL(blob);
  });
}

function canvasToPngBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error("图片格式转换失败")), "image/png");
  });
}

async function imageBlobToPng(blob) {
  if (blob.type === "image/png") return blob;

  if (typeof createImageBitmap === "function") {
    try {
      const bitmap = await createImageBitmap(blob);
      const canvas = document.createElement("canvas");
      canvas.width = bitmap.width;
      canvas.height = bitmap.height;
      canvas.getContext("2d").drawImage(bitmap, 0, 0);
      if (bitmap.close) bitmap.close();
      return await canvasToPngBlob(canvas);
    } catch (_) {}
  }

  const objectUrl = URL.createObjectURL(blob);
  try {
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("图片加载失败"));
      el.src = objectUrl;
    });
    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    canvas.getContext("2d").drawImage(img, 0, 0);
    return await canvasToPngBlob(canvas);
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

async function fetchClipboardImage(url) {
  const res = await fetch(clipboardImageUrl(url));
  if (!res.ok) throw new Error(await responseErrorText(res));
  const blob = await res.blob();
  if (!blob.type.startsWith("image/")) throw new Error("返回内容不是图片");
  const pngBlob = await imageBlobToPng(blob);
  return {
    pngBlob,
    dataUrl: await blobToDataUrl(pngBlob),
  };
}

function buildClipboardHtml(text, preparedImages) {
  const textHtml = escapeHtml(text).replace(/\n/g, "<br>");
  const imagesHtml = preparedImages.map((item, i) =>
    `<p><img src="${escapeAttr(item.dataUrl)}" alt="配图 ${i + 1}" style="max-width:100%;height:auto;" /></p>`
  ).join("");
  return `<div><div>${textHtml}</div>${imagesHtml}</div>`;
}

function copyRichHtmlFallback(html) {
  const helper = document.createElement("div");
  helper.contentEditable = "true";
  helper.style.position = "fixed";
  helper.style.left = "-9999px";
  helper.style.top = "0";
  helper.innerHTML = html;
  document.body.appendChild(helper);

  const range = document.createRange();
  range.selectNodeContents(helper);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
  const ok = document.execCommand("copy");
  selection.removeAllRanges();
  helper.remove();
  return ok;
}

async function copyAllVariant(variant) {
  const text = variantText(variant);
  const images = variantImages(variant);
  if (!text && !images.length) {
    toast("没有可复制的内容", "warn");
    return;
  }
  if (!images.length) {
    await copyText(text);
    return;
  }

  let preparedImages = [];
  try {
    preparedImages = await Promise.all(images.map((img) => fetchClipboardImage(img.url)));
  } catch (e) {
    const ok = text ? await writePlainText(text) : false;
    toast(ok ? `图片复制失败：${e.message}；已先复制文案` : `图片复制失败：${e.message}`, ok ? "warn" : "error");
    return;
  }

  const html = buildClipboardHtml(text, preparedImages);
  if (navigator.clipboard && window.ClipboardItem) {
    const itemData = {
      "text/plain": new Blob([text], { type: "text/plain" }),
      "text/html": new Blob([html], { type: "text/html" }),
    };
    if (!ClipboardItem.supports || ClipboardItem.supports("image/png")) {
      itemData["image/png"] = preparedImages[0].pngBlob;
    }

    try {
      await navigator.clipboard.write([new ClipboardItem(itemData)]);
      toast(`已复制文案和 ${preparedImages.length} 张图片`, "success");
      return;
    } catch (e) {
      const ok = copyRichHtmlFallback(html);
      if (ok) {
        toast("已复制文案和图片富文本", "success");
        return;
      }
      const textOk = text ? await writePlainText(text) : false;
      toast(textOk ? `图片复制失败：${e.message}；已先复制文案` : `复制失败：${e.message}`, textOk ? "warn" : "error");
      return;
    }
  }

  const ok = copyRichHtmlFallback(html);
  if (ok) {
    toast("已复制文案和图片富文本", "success");
    return;
  }
  const textOk = text ? await writePlainText(text) : false;
  toast(textOk ? "浏览器不支持直接复制图片，已先复制文案" : "复制失败，请手动选择内容", textOk ? "warn" : "error");
}

async function copyVariantImage(button) {
  const v = currentVariants()[Number(button.dataset.index)];
  if (!v) return;
  const imageIndex = Number(button.dataset.copyImage);
  const img = variantImages(v)[imageIndex];
  if (!img) {
    toast("没有可复制的图片", "warn");
    return;
  }
  if (!navigator.clipboard || !window.ClipboardItem) {
    const ok = await writePlainText(img.url);
    toast(ok ? "浏览器不支持直接复制图片，已复制图片链接" : "浏览器不支持直接复制图片", ok ? "warn" : "error");
    return;
  }

  try {
    const prepared = await fetchClipboardImage(img.url);
    await navigator.clipboard.write([new ClipboardItem({ "image/png": prepared.pngBlob })]);
    toast(`已复制图 ${imageIndex + 1}`, "success");
  } catch (e) {
    const ok = await writePlainText(img.url);
    toast(ok ? `图片复制失败：${e.message}；已复制图片链接` : `图片复制失败：${e.message}`, ok ? "warn" : "error");
  }
}

function downloadVariantImage(button) {
  const v = currentVariants()[Number(button.dataset.index)];
  if (!v) return;
  const imageIndex = Number(button.dataset.downloadImage);
  const img = variantImages(v)[imageIndex];
  if (!img || !img.url) {
    toast("没有可下载的图片", "warn");
    return;
  }
  // data: 直接下载；同源本地图片（/history-media/…）直接下载；远程链接走代理加附件头。
  const href = (img.url.startsWith("data:") || img.url.startsWith("/"))
    ? img.url
    : `/api/images/proxy?url=${encodeURIComponent(img.url)}&download=1`;
  const a = document.createElement("a");
  a.href = href;
  a.download = `post-image-${imageIndex + 1}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  toast(`开始下载图 ${imageIndex + 1}`, "success");
}

async function copyVariant(button) {
  const v = currentVariants()[Number(button.dataset.index)];
  if (!v) return;
  const copy = v.copy || {};
  const tags = (copy.tags || []).map((t) => "#" + t).join(" ");
  if (button.dataset.copy === "all") {
    await copyAllVariant(v);
    return;
  }
  const map = {
    title: copy.title || "",
    body: copy.body || "",
    tags,
    prompts: imagePromptsText(v),
  };
  await copyText(map[button.dataset.copy] || "");
}

/* ---------- 清空重来 ---------- */
function resetAll() {
  stopAllTimers();
  state.phase = "idle"; state.macro = "idle";
  state.artifact = null; state.jobId = null;
  state.liveArtifact = null; state.viewingHistory = false;
  $("#historyBackBtn").hidden = true;
  state.pct = { read: 0, organize: 0, write: 0, image: 0 };
  state.targets = { read: 0, organize: 0, write: 0, image: 0 };
  state.typeTarget = ""; state.typeIndex = 0;
  state.writeBackendDone = false; state.imgBackendDone = false;
  state.img = null; state.realImageUrls = []; state.genStarted = false;

  $("#resultPanel").hidden = true;
  $("#resetBtn").hidden = true;
  $("#fissionBtn").textContent = "一键出稿";
  renderStages();
  updateHeader();
}

/* ---------- 案例演示：用一条已生成好的记录，重放整个流程 ---------- */
function demoStages(extractPct, rewritePct, imagePct) {
  const mk = (id, pct) => ({
    id,
    status: pct >= 100 ? "done" : (pct > 0 ? "running" : "pending"),
    percent: Math.min(100, pct),
  });
  return [mk("extract", extractPct), mk("rewrite", rewritePct), mk("images", imagePct)];
}

// 把合成好的阶段进度喂给 ingestJob，复用真实流水线那一整套动画。
function feedDemoJob(extractPct, rewritePct, imagePct, artifact = null) {
  ingestJob({ status: "running", percent: 0, stages: demoStages(extractPct, rewritePct, imagePct), artifact });
}

async function playDemo() {
  if (state.phase === "running") { toast("正在生成中，等这次跑完再看演示", "warn"); return; }
  const btn = $("#demoBtn");
  const label = btn ? btn.querySelector(".demo-btn-text").textContent : "";
  setBusy("#demoBtn", true);
  if (btn) btn.querySelector(".demo-btn-text").textContent = "演示加载中…";

  let demo;
  try {
    demo = await api("/api/pipeline/demo");
  } catch (e) {
    if (btn) btn.querySelector(".demo-btn-text").textContent = label;
    setBusy("#demoBtn", false);
    toast("演示数据加载失败：" + e.message, "error");
    return;
  }

  const artifact = demo.artifact || {};
  const ex = artifact.extracted || {};

  // 把示例的「原帖信息」填进左侧，让来源看起来和真实一次生成一样。
  $("#url").value = ex.source_url || "";
  $("#sourcePlatform").value = ex.platform || "auto";
  $("#variantCount").value = String(artifact.variant_count || (artifact.variants || []).length || 1);
  populateEditor(ex, "案例演示：这是一条已生成好的记录，正在为你重放整个流程");

  state.typeSource = (ex.title ? ex.title + "\n" : "") + (ex.body || "");
  startRun();
  state.jobId = "demo";
  if (btn) btn.querySelector(".demo-btn-text").textContent = "演示进行中…";

  try {
    // 阶段一：信息抓取（读取内容 → 整理要点）
    feedDemoJob(8, 0, 0);   await sleep(520);
    feedDemoJob(34, 0, 0);  await sleep(480);
    feedDemoJob(58, 0, 0);  await sleep(440);
    feedDemoJob(74, 0, 0);  await sleep(460);   // 读取满，进入整理要点
    feedDemoJob(92, 0, 0);  await sleep(440);
    feedDemoJob(100, 0, 0); await sleep(600);   // 抓取完成，关键词整理满，切到写文案+配图

    // 阶段二/三：裂变文案 + 配图并行接力（带上真实成品，让文案/配图变成真的）
    feedDemoJob(100, 22, 6, artifact);   await sleep(520);
    feedDemoJob(100, 52, 22, artifact);  await sleep(520);
    feedDemoJob(100, 80, 44, artifact);  await sleep(520);
    feedDemoJob(100, 100, 66, artifact); await sleep(520);
    feedDemoJob(100, 100, 86, artifact); await sleep(480);
    feedDemoJob(100, 100, 100, artifact); await sleep(360);

    // 收尾：与真实流水线的 done 分支保持一致。
    state.artifact = artifact;
    collectRealImages(artifact);
    state.writeBackendDone = true;
    state.imgBackendDone = true;
    await finishRun();
    toast("案例演示完成，这就是一条龙的成品 🎉", "success");
  } catch (e) {
    stopAllTimers();
    state.phase = "idle"; state.macro = "idle";
    renderStages(); updateHeader();
    toast("演示中断：" + e.message, "error");
  } finally {
    setBusy("#demoBtn", false);
    if (btn) btn.querySelector(".demo-btn-text").textContent = label || "案例演示 · 一条龙看完整流程";
    $("#fissionBtn").textContent = state.phase === "done" ? "再做一份" : "一键出稿";
  }
}

/* ---------- 历史记录 ---------- */
function formatHistoryTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function openHistory() {
  $("#historyDrawer").hidden = false;
  $("#historyList").innerHTML = `<p class="history-empty">正在加载…</p>`;
  try {
    const data = await api("/api/pipeline/history");
    renderHistoryList(data.items || []);
  } catch (e) {
    $("#historyList").innerHTML = `<p class="history-empty">加载失败：${escapeHtml(e.message)}</p>`;
  }
}
function closeHistory() { $("#historyDrawer").hidden = true; }

function renderHistoryList(items) {
  if (!items.length) {
    $("#historyList").innerHTML = `<p class="history-empty">还没有历史记录。生成一次后会自动保存在这里。</p>`;
    return;
  }
  $("#historyList").innerHTML = items.map((it) => {
    const cover = it.cover_url
      ? `<img src="${escapeAttr(it.cover_url)}" alt="封面" loading="lazy" />`
      : `<span class="hcard-noimg">无图</span>`;
    const platform = PLATFORM_CN[it.platform] || it.platform || "未知";
    const dot = it.status === "error" ? `<span class="hcard-status err" title="生成失败">●</span>`
      : it.status === "warn" ? `<span class="hcard-status warn" title="部分成功">●</span>`
      : "";
    return `
      <article class="hcard" data-id="${escapeAttr(it.id)}">
        <div class="hcard-cover">${cover}</div>
        <div class="hcard-info">
          <div class="hcard-title">${dot}${escapeHtml(it.title || "未命名")}</div>
          <div class="hcard-meta">${escapeHtml(platform)} · ${it.variant_count || 1} 条 · ${formatHistoryTime(it.created_at)}</div>
        </div>
        <button class="hcard-del" data-del="${escapeAttr(it.id)}" title="删除这条记录" aria-label="删除">🗑</button>
      </article>`;
  }).join("");
}

async function viewHistory(id) {
  if (state.phase === "running") {
    toast("正在生成中，等这次跑完再看历史哦", "warn");
    return;
  }
  try {
    const record = await api("/api/pipeline/history/" + encodeURIComponent(id));
    if (!record.artifact) { toast("该记录没有可展示的成品", "warn"); return; }
    // 第一次进入历史时，先记住当前工作台的结果，便于「返回」。
    if (!state.viewingHistory) state.liveArtifact = state.artifact;
    state.viewingHistory = true;
    stopAllTimers();
    state.phase = "done"; state.macro = "done";
    state.artifact = record.artifact;
    closeHistory();
    renderFinal(state.artifact);
    updateHistoryBackBtn();
    $("#resultPanel").scrollIntoView({ behavior: "smooth", block: "start" });
    toast("已载入历史记录", "success");
  } catch (e) {
    toast("载入失败：" + e.message, "error");
  }
}

function updateHistoryBackBtn() {
  const btn = $("#historyBackBtn");
  if (!btn) return;
  if (!state.viewingHistory) { btn.hidden = true; return; }
  btn.hidden = false;
  btn.textContent = state.liveArtifact ? "← 返回我的生成结果" : "← 返回工作台";
}

function exitHistoryView() {
  state.viewingHistory = false;
  $("#historyBackBtn").hidden = true;
  if (state.liveArtifact) {
    state.artifact = state.liveArtifact;
    state.phase = "done"; state.macro = "done";
    renderFinal(state.artifact);
    $("#resultPanel").scrollIntoView({ behavior: "smooth", block: "start" });
  } else {
    // 之前没有任何生成结果 → 回到干净的工作台。
    state.artifact = null;
    $("#resultPanel").hidden = true;
    $("#resetBtn").hidden = true;
    updateHeader();
  }
}

async function deleteHistory(id) {
  if (!confirm("确定删除这条历史记录吗？（只删除本机文本记录，不影响已下载的图片）")) return;
  try {
    await api("/api/pipeline/history/" + encodeURIComponent(id), { method: "DELETE" });
    toast("已删除", "success");
    openHistory();
  } catch (e) {
    toast("删除失败：" + e.message, "error");
  }
}

/* ---------- 事件绑定 ---------- */
function bind() {
  $("#historyBtn").addEventListener("click", openHistory);
  $("#historyBackBtn").addEventListener("click", exitHistoryView);
  $("#historyClose").addEventListener("click", closeHistory);
  $("#historyDrawer").querySelector(".history-mask").addEventListener("click", closeHistory);
  $("#historyList").addEventListener("click", (e) => {
    const del = e.target.closest("[data-del]");
    if (del) { e.stopPropagation(); deleteHistory(del.dataset.del); return; }
    const card = e.target.closest(".hcard");
    if (card) viewHistory(card.dataset.id);
  });
  $("#sampleBtn").addEventListener("click", fillSample);
  $("#demoBtn").addEventListener("click", playDemo);
  $("#extractBtn").addEventListener("click", extractInfo);
  $("#fissionBtn").addEventListener("click", doFission);
  $("#resetBtn").addEventListener("click", resetAll);
  $("#extraPromptMode").addEventListener("change", syncPromptMode);
  $("#url").addEventListener("keydown", (e) => { if (e.key === "Enter") extractInfo(); });
  $("#variantList").addEventListener("click", (e) => {
    const card = e.target.closest(".rcard");
    if (card) openModal(Number(card.dataset.index));
  });
  $("#modalClose").addEventListener("click", closeModal);
  $("#modal").querySelector(".modal-mask").addEventListener("click", closeModal);
  $("#modal").addEventListener("click", (e) => {
    const previewBtn = e.target.closest("[data-preview-image]");
    if (!previewBtn) return;
    e.preventDefault();
    e.stopPropagation();
    openImagePreview(Number(previewBtn.dataset.index), Number(previewBtn.dataset.previewImage));
  });
  $("#modalCopybar").addEventListener("click", (e) => {
    const dlBtn = e.target.closest("[data-download-image]");
    if (dlBtn) {
      downloadVariantImage(dlBtn);
      return;
    }
    const imgBtn = e.target.closest("[data-copy-image]");
    if (imgBtn) {
      copyVariantImage(imgBtn);
      return;
    }
    const b = e.target.closest("[data-copy]");
    if (b) copyVariant(b);
  });
  $("#imagePreviewClose").addEventListener("click", closeImagePreview);
  $("#imagePreview").querySelector(".image-preview-mask").addEventListener("click", closeImagePreview);
  $("#imagePreviewPrev").addEventListener("click", () => moveImagePreview(-1));
  $("#imagePreviewNext").addEventListener("click", () => moveImagePreview(1));
  document.addEventListener("keydown", (e) => {
    if (!$("#imagePreview").hidden) {
      if (["Escape", "ArrowLeft", "ArrowRight"].includes(e.key)) e.preventDefault();
      if (e.key === "Escape") closeImagePreview();
      if (e.key === "ArrowLeft") moveImagePreview(-1);
      if (e.key === "ArrowRight") moveImagePreview(1);
      return;
    }
    if (e.key === "Escape" && !$("#modal").hidden) closeModal();
  });
}

function syncPromptMode() {
  const custom = $("#extraPromptMode").value === "custom";
  $("#customPromptWrap").hidden = !custom;
  if (!custom) $("#customExtraPrompt").value = "";
}

spawnTwinkles();
bind();
syncPromptMode();
updateHeader();
