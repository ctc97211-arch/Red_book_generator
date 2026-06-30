"use strict";

const $ = (sel) => document.querySelector(sel);

const state = { extracted: null, generated: null };

const PLATFORM_CN = { xiaohongshu: "小红书", douyin: "抖音", kuaishou: "快手", unknown: "未识别" };

function toast(msg, type = "info") {
  const t = document.createElement("div");
  t.className = `toast toast-${type}`;
  t.textContent = msg;
  $("#toasts").appendChild(t);
  requestAnimationFrame(() => t.classList.add("show"));
  setTimeout(() => {
    t.classList.remove("show");
    setTimeout(() => t.remove(), 300);
  }, 3600);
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

function tagsFromInput(str) {
  return (str || "")
    .split(/[,，、#\n]/)
    .map((s) => s.trim().replace(/^#/, ""))
    .filter(Boolean);
}

function setBusy(sel, busy) {
  const b = $(sel);
  if (b) { b.disabled = busy; b.classList.toggle("busy", busy); }
}

function escapeHtml(s) {
  return (s || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

async function loadHealth() {
  try {
    const h = await api("/api/health");
    $("#providerBadge").textContent = "LLM: " + h.llm_provider;
  } catch (_) {
    $("#providerBadge").textContent = "LLM: ?";
  }
}

function fillFields(data) {
  $("#platform").value = data.platform || "xiaohongshu";
  $("#title").value = data.title || "";
  $("#body").value = data.body || "";
  $("#tags").value = (data.tags || []).join("、");
  renderSourceMeta(data);
}

function renderSourceMeta(data) {
  const m = data.metrics || {};
  const bits = [];
  if (m.likes != null) bits.push(`👍 ${m.likes}`);
  if (m.collects != null) bits.push(`⭐ ${m.collects}`);
  if (m.comments != null) bits.push(`💬 ${m.comments}`);
  if (data.images && data.images.length) bits.push(`🖼️ ${data.images.length} 图`);
  if (data.author && data.author.name) bits.push(`✍️ ${data.author.name}`);
  bits.push(`平台：${PLATFORM_CN[data.platform] || data.platform || "—"}`);
  $("#sourceMeta").textContent = bits.join("    ");
}

async function doExtract() {
  const url = $("#url").value.trim();
  if (!url) { toast("请先粘贴链接，或直接在下方手动填写内容", "warn"); return; }
  setBusy("#extractBtn", true);
  $("#manualHint").textContent = "";
  try {
    const data = await api("/api/extract", { method: "POST", body: JSON.stringify({ url }) });
    state.extracted = data;
    $("#platform").value = data.platform || "unknown";
    if (data.needs_manual) {
      const note = (data.raw && data.raw.note) || "该平台暂不支持自动抓取";
      $("#manualHint").textContent = "⚠️ 未能自动抓取：" + note + " 请手动粘贴正文后再生成。";
      toast("转为手动粘贴模式", "warn");
      $("#title").focus();
    } else {
      fillFields(data);
      toast("抓取成功，可微调后生成", "success");
    }
  } catch (e) {
    toast("抓取失败：" + e.message, "error");
  } finally {
    setBusy("#extractBtn", false);
  }
}

async function fillSample() {
  setBusy("#sampleBtn", true);
  try {
    const data = await api("/api/sample");
    state.extracted = data;
    $("#url").value = data.source_url || "";
    $("#manualHint").textContent = "";
    fillFields(data);
    toast("已填充样例，点「生成仿写」试试", "success");
  } catch (e) {
    toast("加载样例失败：" + e.message, "error");
  } finally {
    setBusy("#sampleBtn", false);
  }
}

function currentExtracted() {
  const base = state.extracted || {};
  return {
    ...base,
    platform: $("#platform").value,
    title: $("#title").value.trim(),
    body: $("#body").value.trim(),
    tags: tagsFromInput($("#tags").value),
    needs_manual: false,
  };
}

const PROVIDER_CN = { n8n: "n8n 工作流", deepseek: "DeepSeek", claude: "Claude", mock: "本地模板(mock)" };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function doGenerate() {
  const ex = currentExtracted();
  if (!ex.title && !ex.body) { toast("请先填写标题或正文", "warn"); return; }
  const options = { tone: $("#tone").value || null, length: $("#length").value || null };
  setBusy("#generateBtn", true);
  showProgress(true);
  try {
    const { jobId } = await api("/api/run", {
      method: "POST",
      body: JSON.stringify({ extracted: ex, options }),
    });
    await pollJob(jobId);
  } catch (e) {
    toast("生成失败：" + e.message, "error");
    showProgress(false);
  } finally {
    setBusy("#generateBtn", false);
  }
}

async function pollJob(jobId) {
  for (;;) {
    const job = await api("/api/jobs/" + jobId);
    updateProgress(job);
    if (job.status === "done") {
      state.generated = job.result;
      renderResult(job.result, job);
      showProgress(false);
      toast("生成完成 🎉", "success");
      $("#resultPanel").scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (job.status === "error") {
      showProgress(false);
      toast("生成失败：" + (job.message || "未知错误"), "error");
      return;
    }
    await sleep(700);
  }
}

function showProgress(on) {
  $("#progressPanel").hidden = !on;
  if (on) {
    $("#emptyHint").hidden = true;
    $("#resultPanel").hidden = true;
    $("#progFill").style.width = "0%";
    $("#progFill").classList.remove("done");
    $("#progPercent").textContent = "0%";
    $("#progStage").textContent = "准备中…";
    $("#progMsg").textContent = "";
    $("#progProvider").textContent = "";
  }
}

function updateProgress(job) {
  const pct = job.percent || 0;
  $("#progStage").textContent = job.stage || "处理中…";
  $("#progMsg").textContent = job.message || "";
  $("#progFill").style.width = pct + "%";
  $("#progFill").classList.toggle("done", pct >= 100);
  $("#progPercent").textContent = pct + "%";
  $("#progProvider").textContent = job.provider ? "引擎：" + (PROVIDER_CN[job.provider] || job.provider) : "";
}

function renderResult(gp, job) {
  $("#emptyHint").hidden = true;
  $("#resultPanel").hidden = false;
  const note = $("#rProvider");
  if (job && job.fallback) {
    note.textContent = "⚠️ " + job.fallback;
    note.className = "prov-note fallback";
  } else if (job && job.provider) {
    note.textContent = "本次由 " + (PROVIDER_CN[job.provider] || job.provider) + " 生成";
    note.className = "prov-note";
  } else {
    note.textContent = "";
    note.className = "prov-note";
  }
  $("#rCover").textContent = gp.cover_suggestion || "—";
  $("#rTitle").textContent = gp.title || "";
  $("#rBody").textContent = gp.body || "";
  $("#rTags").innerHTML = (gp.tags || []).map((t) => `<span class="chip">#${escapeHtml(t)}</span>`).join("");
  $("#rAlt").innerHTML = (gp.alt_titles || []).map((t) => `<li>${escapeHtml(t)}</li>`).join("") || "<li>—</li>";
  $("#rPrompts").innerHTML = (gp.image_prompts || []).map((t) => `<li>${escapeHtml(t)}</li>`).join("") || "<li>—</li>";
  $("#rNotes").textContent = gp.style_notes || "—";
}

function currentTags() {
  return (state.generated && state.generated.tags) || [];
}

function fullText() {
  const title = $("#rTitle").innerText.trim();
  const body = $("#rBody").innerText.trim();
  const tags = currentTags().map((t) => "#" + t).join(" ");
  return `${title}\n\n${body}\n\n${tags}`.trim();
}

async function copyText(text) {
  if (!text) { toast("没有可复制的内容", "warn"); return; }
  try {
    await navigator.clipboard.writeText(text);
    toast("已复制到剪贴板", "success");
  } catch (_) {
    toast("复制失败，请手动选择文本", "error");
  }
}

function bind() {
  $("#extractBtn").addEventListener("click", doExtract);
  $("#sampleBtn").addEventListener("click", fillSample);
  $("#generateBtn").addEventListener("click", doGenerate);
  $("#copyTitle").addEventListener("click", () => copyText($("#rTitle").innerText.trim()));
  $("#copyBody").addEventListener("click", () => copyText($("#rBody").innerText.trim()));
  $("#copyTags").addEventListener("click", () => copyText(currentTags().map((t) => "#" + t).join(" ")));
  $("#copyAll").addEventListener("click", () => copyText(fullText()));
  $("#url").addEventListener("keydown", (e) => { if (e.key === "Enter") doExtract(); });
}

loadHealth();
bind();
