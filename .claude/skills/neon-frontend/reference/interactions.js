/* =====================================================================
   neon-frontend · 交互引擎（零依赖，按需复制）
   每个都是独立小模块，可单独取用。搭配 style-core.css。
   核心原则：动画可以先跑，但真实完成前用 min(96,…) 封顶，别显示 100%。
   ===================================================================== */

/* ---------- 1. 背景星光：页面加载时调用一次 ---------- */
function spawnTwinkles(hostSelector = "#twinkles", count = 12) {
  const host = document.querySelector(hostSelector);
  if (!host) return;
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i++) {
    const el = document.createElement("span");
    el.className = "twinkle";
    el.style.left = (Math.random() * 100).toFixed(1) + "%";
    el.style.top = (Math.random() * 100).toFixed(1) + "%";
    el.style.setProperty("--dur", (2 + Math.random() * 3).toFixed(1) + "s");
    el.style.animationDelay = (Math.random() * 3).toFixed(1) + "s";
    const c = Math.random() > 0.5 ? "#38e0ff" : "#ff8a3d";
    el.style.background = c;
    el.style.boxShadow = "0 0 6px " + c;
    frag.appendChild(el);
  }
  host.appendChild(frag);
}

/* ---------- 2. 打字机：逐字弹入 + 光标；封顶逻辑防止假 100% ---------- */
class Typewriter {
  constructor(boxSelector, { speed = 34, onProgress } = {}) {
    this.box = document.querySelector(boxSelector);
    this.speed = speed; this.onProgress = onProgress;
    this.target = ""; this.i = 0; this.timer = null; this.backendDone = false;
  }
  start(text, backendDone = false) {
    this.stop(); this.target = text || ""; this.i = 0; this.backendDone = backendDone;
    this.timer = setInterval(() => this._tick(), this.speed);
    this._render();
  }
  setBackendDone(v) { this.backendDone = v; }
  _tick() {
    if (this.i >= this.target.length) {
      // 到末尾：后端已完成→定格 100%；否则停在末尾等真实文本再 start()
      if (this.onProgress) this.onProgress(this.backendDone ? 100 : 96, true);
      this.stop(); return;
    }
    this.i += 1 + Math.floor(Math.random() * 2);
    const prog = Math.round(Math.min(this.i, this.target.length) / this.target.length * 100);
    if (this.onProgress) this.onProgress(this.backendDone ? prog : Math.min(96, prog), false);
    this._render();
  }
  _render() {
    if (!this.box) return;
    const typed = this.target.slice(0, Math.min(this.i, this.target.length));
    const head = esc(typed.slice(0, -1)), last = esc(typed.slice(-1));
    this.box.innerHTML = `${head}<span class="type-last">${last}</span><span class="caret"></span>`;
  }
  finish() { this.stop(); this.i = this.target.length; this._render(); if (this.onProgress) this.onProgress(100, true); }
  stop() { if (this.timer) clearInterval(this.timer); this.timer = null; }
}

/* ---------- 3. 跳动百分比：缓动逼近目标，不生硬跳变 ---------- */
class BouncingPercent {
  constructor(onRender) { this.cur = 0; this.target = 0; this.onRender = onRender; this.timer = null; }
  setTarget(t) { this.target = Math.max(0, Math.min(100, t)); }
  start(intervalMs = 60) {
    this.stop();
    this.timer = setInterval(() => {
      if (this.cur < this.target) {
        const gap = this.target - this.cur;
        this.cur = Math.min(this.target, this.cur + Math.max(1, Math.round(gap * 0.28) + 1 + Math.floor(Math.random() * 3)));
      } else if (this.cur > this.target) { this.cur = this.target; }
      if (this.onRender) this.onRender(Math.round(this.cur));
    }, intervalMs);
  }
  set(v) { this.cur = v; }
  stop() { if (this.timer) clearInterval(this.timer); this.timer = null; }
}

/* ---------- 4. AI 图片去噪引擎：4 块各自独立推进（模拟扩散 28 步） ---------- */
class ImageTileEngine {
  constructor({ tiles = 4, steps = 28, onTick } = {}) {
    this.n = tiles; this.steps = steps; this.onTick = onTick;
    this.tiles = []; this.feed = []; this.timer = null; this.start0 = 0;
    this.backendDone = false; this.realUrls = [];
    this.feedPalette = ["#c9b8ff", "#7fe3ff", "#ffd166", "#ff9ac6"];
  }
  start() {
    this.stop(); this.start0 = performance.now();
    this.tiles = Array.from({ length: this.n }, () => ({ s: 0, seed: 10000000 + Math.floor(Math.random() * 89999999), spd: 0.30 + Math.random() * 0.28 }));
    this.feed = [{ t: fmtClock(0), text: "▸ 文本编码完成 · 并行去噪启动", c: "#7fe3ff" }];
    this.timer = setInterval(() => this._tick(), 120);
  }
  setBackendDone(v) { this.backendDone = v; }
  setRealUrls(urls) { this.realUrls = urls || []; }
  _tick() {
    const el = (performance.now() - this.start0) / 1000, ts = fmtClock(el);
    const push = (text, c) => { this.feed.push({ t: ts, text, c }); if (this.feed.length > 5) this.feed.shift(); };
    const cap = this.backendDone ? this.steps : this.steps - 1;  // 未完成封顶在 steps-1
    this.tiles.forEach((tile, i) => {
      if (tile.s >= this.steps) return;
      const prev = tile.s;
      if (tile.s < cap && Math.random() < tile.spd) tile.s = Math.min(cap, tile.s + 1);
      if (prev < 1 && tile.s >= 1) push(`[图${i + 1}] 开始扩散 · seed ${tile.seed}`, this.feedPalette[i % 4]);
      else if (prev < 14 && tile.s >= 14) push(`[图${i + 1}] 去噪 14/${this.steps} · 语义对齐 ${(0.62 + Math.random() * 0.14).toFixed(2)}`, this.feedPalette[i % 4]);
      if (prev < this.steps && tile.s >= this.steps) push(`[图${i + 1}] ✓ 出图 · ${el.toFixed(1)}s`, "#7be8bf");
    });
    const total = this.tiles.reduce((a, t) => a + t.s, 0);
    const prog = Math.round(total / (this.n * this.steps) * 100);
    if (this.onTick) this.onTick({ tiles: this.tiles, feed: this.feed, pct: this.backendDone ? prog : Math.min(96, prog), realUrls: this.realUrls });
    if (this.tiles.every((t) => t.s >= this.steps)) this.stop();
  }
  finish() { if (!this.tiles.length) this.start(); this.tiles.forEach((t) => { t.s = this.steps; }); this.stop(); if (this.onTick) this.onTick({ tiles: this.tiles, feed: this.feed, pct: 100, realUrls: this.realUrls }); }
  stop() { if (this.timer) clearInterval(this.timer); this.timer = null; }
}
// 渲染一格图块的 HTML（真图就绪→用真图，否则噪点+扫光+步数）
function renderTileHTML(tile, i, tileBg, realUrl, steps = 28) {
  const dn = tile.s >= steps;
  if (realUrl && dn) return `<div class="tile"><img src="${escAttr(realUrl)}" alt="配图${i + 1}"/><div class="tile-label">✓</div></div>`;
  const noiseOp = dn ? 0 : (1 - tile.s / steps).toFixed(2);
  const sweep = dn ? "" : `<div class="tile-sweep"></div>`;
  return `<div class="tile" style="background:${tileBg}"><div class="tile-noise" style="opacity:${noiseOp}"></div>${sweep}<div class="tile-label">${dn ? "✓" : tile.s + "/" + steps}</div></div>`;
}

/* ---------- 5. LIVE 计时（从点击起算，每 100ms 刷新，精确 0.1s） ---------- */
class ElapsedClock {
  constructor(outSelector) { this.out = document.querySelector(outSelector); this.timer = null; this.t0 = 0; }
  start() { this.stop(); this.t0 = performance.now(); if (this.out) this.out.textContent = "0.0"; this.timer = setInterval(() => { if (this.out) this.out.textContent = ((performance.now() - this.t0) / 1000).toFixed(1); }, 100); }
  stop() { if (this.timer) clearInterval(this.timer); this.timer = null; }
}

/* ---------- 6. 圆环/渐变数字：给元素叠加 class 即可，无需 JS ---------- */
// <div class="ring">…</div> + <span class="ring-num grad-num">{pct}</span>
// 更新只需改文本 + .overall-fill 宽度。

/* ---------- 7. macro 阶段状态机骨架（单一真源渲染） ---------- */
/*
  const flow = {
    phase: "idle",   // idle | running | done
    macro: "idle",   // idle | read | organize | gen | done（按需增减）
    pct: { read:0, organize:0, write:0, image:0 },
  };
  function renderStages() {
    // 所有阶段区都在 DOM 里，用 hidden 切换：只显示当前 macro 对应的区
    document.querySelectorAll("[data-macro]").forEach(el => {
      el.hidden = !(flow.phase === "running" && el.dataset.macro === flow.macro);
    });
    // 各区自己的 render（打字机/图块/关键词云…）
  }
  // 每 60ms 的主 ticker：平滑推进 pct、判断 macro 切换、renderStages()
*/

/* ---------- 工具 ---------- */
function esc(v) { return String(v || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }
function escAttr(v) { return esc(v).replace(/"/g, "&quot;"); }
function fmtClock(sec) { const m = Math.floor(sec / 60), ss = sec % 60; return `${String(m).padStart(2, "0")}:${ss.toFixed(1).padStart(4, "0")}`; }

/* ---------- 用法示例 ----------
spawnTwinkles();
const clock = new ElapsedClock("#elapsed");
const writePct = new BouncingPercent(p => { document.querySelector("#writeNum").textContent = p + "%"; });
const typer = new Typewriter("#writeText", { onProgress: (p) => writePct.setTarget(p) });
const imgEngine = new ImageTileEngine({ onTick: ({tiles, pct, realUrls}) => {
  document.querySelector("#imgTiles").innerHTML = tiles.map((t,i) => renderTileHTML(t, i, TILE_BG[i], realUrls[i])).join("");
}});
// 点击开始：clock.start(); writePct.start(); typer.start(sourceText); imgEngine.start();
// 拿到真实结果：typer.setBackendDone(true); typer.start(realText); imgEngine.setBackendDone(true); imgEngine.setRealUrls(urls);
// 全部完成：typer.finish(); imgEngine.finish(); clock.stop();
------------------------------------- */
