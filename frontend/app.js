"use strict";

const $ = (sel) => document.querySelector(sel);

const state = {
  jobId: null,
  artifact: null,
  visualPercents: { extract: 0, rewrite: 0, images: 0 },
  serverStages: [],
  progressTimer: null,
};

const STAGE_IDS = ["extract", "rewrite", "images"];
const PROVIDER_CN = { n8n: "n8n 工作流", deepseek: "DeepSeek", claude: "Claude", mock: "本地模板(mock)" };
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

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

function escapeHtml(s) {
  return (s || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

function escapeAttr(s) {
  return escapeHtml(s).replace(/"/g, "&quot;");
}

async function loadHealth() {
  try {
    const h = await api("/api/health");
    const pipeline = h.pipeline || {};
    const img = pipeline.image_workflow ? "图片API: 已接入" : "图片API: 待接入";
    $("#providerBadge").textContent = `LLM: ${h.llm_provider} · TikHub: ${pipeline.tikhub_enabled ? "on" : "off"} · ${img}`;
  } catch (_) {
    $("#providerBadge").textContent = "LLM: ?";
  }
}

async function fillSample() {
  setBusy("#sampleBtn", true);
  try {
    const data = await api("/api/sample");
    $("#url").value = data.source_url || "";
    toast("已填入样例链接，可以直接开始生成", "success");
  } catch (e) {
    toast("加载样例失败：" + e.message, "error");
  } finally {
    setBusy("#sampleBtn", false);
  }
}

function setBusy(sel, busy) {
  const b = $(sel);
  if (b) { b.disabled = busy; b.classList.toggle("busy", busy); }
}

function resetWorkflow() {
  state.artifact = null;
  state.visualPercents = { extract: 0, rewrite: 0, images: 0 };
  state.serverStages = [];
  $("#resultPanel").hidden = true;
  $("#emptyHint").hidden = true;
  $("#workflowMessage").textContent = "流水线启动中…";
  $("#overallPercent").textContent = "0%";
  STAGE_IDS.forEach((id) => {
    const card = stageCard(id);
    card.className = "workflow-card";
    card.querySelector(".workflow-pct").textContent = "0%";
    card.querySelector(".prog-fill").style.width = "0%";
    card.querySelector(".workflow-msg").textContent = card.dataset.stage === "extract"
      ? "等待链接进入抓取工作流"
      : card.dataset.stage === "rewrite"
        ? "等待 DeepSeek 文案工作流"
        : "等待图片生成接口";
    card.querySelector(".workflow-output").textContent = "待开始";
  });
}

async function doGenerate() {
  const url = $("#url").value.trim();
  if (!url) { toast("请先粘贴链接", "warn"); return; }
  const options = { tone: $("#tone").value || null, length: $("#length").value || null };
  resetWorkflow();
  setBusy("#generateBtn", true);
  startProgressTicker();
  try {
    const { jobId } = await api("/api/pipeline/run", {
      method: "POST",
      body: JSON.stringify({ url, options }),
    });
    state.jobId = jobId;
    await pollPipeline(jobId);
  } catch (e) {
    stopProgressTicker();
    toast("生成失败：" + e.message, "error");
    $("#workflowMessage").textContent = e.message;
  } finally {
    setBusy("#generateBtn", false);
  }
}

async function pollPipeline(jobId) {
  for (;;) {
    const job = await api("/api/pipeline/jobs/" + jobId);
    renderJob(job);
    if (job.status === "done") {
      stopProgressTicker();
      state.artifact = job.artifact;
      renderFinal(job.artifact);
      toast("图文成品已生成", "success");
      $("#resultPanel").scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    if (job.status === "error") {
      stopProgressTicker();
      toast("生成失败：" + (job.message || "未知错误"), "error");
      return;
    }
    await sleep(850);
  }
}

function startProgressTicker() {
  stopProgressTicker();
  state.progressTimer = setInterval(() => {
    state.serverStages.forEach((stage) => {
      if (stage.status !== "running") return;
      const current = state.visualPercents[stage.id] || 0;
      const serverPct = stage.percent || 0;
      const ceiling = Math.min(96, Math.max(serverPct + 8, current + 1));
      state.visualPercents[stage.id] = Math.min(ceiling, current + 1 + Math.floor(Math.random() * 3));
    });
    state.serverStages.forEach(renderStage);
  }, 520);
}

function stopProgressTicker() {
  if (state.progressTimer) clearInterval(state.progressTimer);
  state.progressTimer = null;
}

function renderJob(job) {
  state.serverStages = job.stages || [];
  $("#workflowMessage").textContent = job.message || "处理中…";
  $("#overallPercent").textContent = `${job.percent || 0}%`;
  state.serverStages.forEach((stage) => {
    const serverPct = stage.status === "done" ? 100 : (stage.percent || 0);
    state.visualPercents[stage.id] = Math.max(state.visualPercents[stage.id] || 0, serverPct);
    renderStage(stage);
  });
}

function renderStage(stage) {
  const card = stageCard(stage.id);
  if (!card) return;
  const pct = Math.min(100, state.visualPercents[stage.id] || stage.percent || 0);
  card.className = `workflow-card ${stage.status}`;
  card.querySelector(".workflow-pct").textContent = `${pct}%`;
  card.querySelector(".prog-fill").style.width = `${pct}%`;
  card.querySelector(".prog-fill").classList.toggle("done", stage.status === "done");
  card.querySelector(".workflow-msg").textContent = stage.message || "";
  card.querySelector(".workflow-output").innerHTML = renderStageOutput(stage);
}

function renderStageOutput(stage) {
  const output = stage.output || {};
  if (!stage.output) return stage.status === "pending" ? "待开始" : "工作流运行中…";
  if (stage.id === "extract") {
    return `
      <strong>${escapeHtml(output.title || "已抓取原帖")}</strong>
      <span>${escapeHtml(output.platform || "unknown")} · ${output.images_count || 0} 图 · ${escapeHtml(output.author || "未知作者")}</span>
      <span>${escapeHtml((output.tags || []).map((t) => "#" + t).join(" "))}</span>
    `;
  }
  if (stage.id === "rewrite") {
    return `
      <strong>${escapeHtml(output.title || "文案已生成")}</strong>
      <span>${escapeHtml((output.body || "").slice(0, 68))}</span>
      <span>${escapeHtml((output.tags || []).map((t) => "#" + t).join(" "))}</span>
    `;
  }
  return `
    <strong>${output.count || 0} 张图片位</strong>
    <span>${output.api_ready ? "图片 API 已接入" : "图片 API 待接入"}</span>
    ${output.error ? `<span class="warn-text">${escapeHtml(output.error)}</span>` : ""}
  `;
}

function renderFinal(artifact) {
  if (!artifact) return;
  $("#emptyHint").hidden = true;
  $("#resultPanel").hidden = false;

  const copy = artifact.copy || {};
  const provider = artifact.provider ? (PROVIDER_CN[artifact.provider] || artifact.provider) : "";
  $("#rProvider").textContent = artifact.fallback || (provider ? `文案由 ${provider} 生成` : "");
  $("#rProvider").className = artifact.fallback ? "prov-note fallback" : "prov-note";
  $("#rTitle").textContent = copy.title || "";
  $("#rBody").textContent = copy.body || "";
  $("#rTags").innerHTML = (copy.tags || []).map((t) => `<span class="chip">#${escapeHtml(t)}</span>`).join("");
  $("#imageCarousel").innerHTML = renderImages(artifact.images || []);
  $("#imageRequest").textContent = JSON.stringify(artifact.image_request || {}, null, 2);
}

function renderImages(images) {
  return (images || []).map((img, idx) => {
    const hasUrl = Boolean(img.url);
    return `
      <article class="image-slide">
        <div class="generated-image ${hasUrl ? "" : "pending"}">
          ${hasUrl ? `<img src="${escapeAttr(img.url)}" alt="${escapeAttr(img.caption || "生成图片")}" />` : `<div class="pending-image-label">等待图片API</div>`}
        </div>
        <div class="image-meta">
          <strong>${escapeHtml(img.caption || `图 ${idx + 1}`)}</strong>
          <p>${escapeHtml(img.prompt || "")}</p>
        </div>
      </article>
    `;
  }).join("");
}

function stageCard(id) {
  return document.querySelector(`[data-stage="${id}"]`);
}

function currentCopy() {
  return (state.artifact && state.artifact.copy) || {};
}

function currentTags() {
  return currentCopy().tags || [];
}

function fullText() {
  return state.artifact ? state.artifact.final_text : "";
}

function imagePromptsText() {
  const images = (state.artifact && state.artifact.images) || [];
  return images.map((img, i) => `图 ${i + 1}\n${img.prompt || ""}`).join("\n\n");
}

async function copyText(text) {
  if (!text) { toast("没有可复制的内容", "warn"); return; }
  try {
    await navigator.clipboard.writeText(text);
    toast("已复制到剪贴板", "success");
  } catch (_) {
    const helper = document.createElement("textarea");
    helper.value = text;
    helper.setAttribute("readonly", "");
    helper.style.position = "fixed";
    helper.style.left = "-9999px";
    document.body.appendChild(helper);
    helper.select();
    const ok = document.execCommand("copy");
    helper.remove();
    toast(ok ? "已复制到剪贴板" : "复制失败，请手动选择文本", ok ? "success" : "error");
  }
}

function bind() {
  $("#sampleBtn").addEventListener("click", fillSample);
  $("#generateBtn").addEventListener("click", doGenerate);
  $("#copyTitle").addEventListener("click", () => copyText(currentCopy().title || ""));
  $("#copyBody").addEventListener("click", () => copyText(currentCopy().body || ""));
  $("#copyTags").addEventListener("click", () => copyText(currentTags().map((t) => "#" + t).join(" ")));
  $("#copyAll").addEventListener("click", () => copyText(fullText()));
  $("#copyPrompts").addEventListener("click", () => copyText(imagePromptsText()));
  $("#url").addEventListener("keydown", (e) => { if (e.key === "Enter") doGenerate(); });
}

loadHealth();
bind();
