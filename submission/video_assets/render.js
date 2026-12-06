// Frame-accurate recorder for the VeriForge walkthrough video.
//
//   node render.js [<shot> ...]                 render shots (default: all) to shots/<shot>.mp4
//   node render.js --still <shot> <t> [<dir>]   write one JPEG frame, for checking
//
// Stage shots (title cards, terminal replays) load stage/stage.html and call render(t).
// Dashboard shots drive the REAL VeriForge dashboard at http://127.0.0.1:8000/harbor with real
// clicks and scrolling; a drawn cursor and a caption bar are overlaid because headless Chrome
// screenshots have no pointer. Page transitions are stepped on a virtual clock so every frame
// is deterministic. Needs playwright-core (resolvable via NODE_PATH) and Google Chrome.
//
// Optional retiming (to fit a recorded narration): VF_TIMING=<json file> mapping
// shot -> new duration in seconds; the shot's content is time-scaled uniformly to fill it.
// VF_OUT=<dir> changes the output directory.
const { chromium } = require("playwright-core");
const { spawn } = require("child_process");
const path = require("path");
const fs = require("fs");

const FPS = 30, TAIL = 0.5; // TAIL: extra seconds rendered for the cross-dissolve into the next shot
const HERE = __dirname;
const OUT = process.env.VF_OUT ? path.resolve(process.env.VF_OUT) : path.join(HERE, "shots");
const TIMING = process.env.VF_TIMING ? JSON.parse(fs.readFileSync(process.env.VF_TIMING, "utf8")) : {};
const DASH = "http://127.0.0.1:8000/harbor";

// nominal durations (seconds) - assemble.py uses the same numbers
const SHOTS = {
  intro: { kind: "stage", dur: 15 },
  problem: { kind: "stage", dur: 15 },
  term_baseline: { kind: "stage", dur: 13 },
  dash_baseline: { kind: "dash", dur: 7 },
  term_propose: { kind: "stage", dur: 10 },
  funnel: { kind: "stage", dur: 10 },
  dash_packages: { kind: "dash", dur: 25 },
  nop: { kind: "stage", dur: 20 },
  oracle: { kind: "stage", dur: 12 },
  compare: { kind: "stage", dur: 8 },
  term_rewards: { kind: "stage", dur: 6 },
  dash_evidence: { kind: "dash", dur: 6 },
  metrics: { kind: "stage", dur: 10 },
  outro: { kind: "stage", dur: 18, last: true },
};

/* ------------------------------------------------------------------ dashboard overlay */
const OVERLAY = `
(() => {
  const st = document.createElement('style');
  st.textContent = \`
    #vfCursor{position:fixed;left:0;top:0;width:26px;height:26px;z-index:9999;pointer-events:none;
      transform-origin:0 0;filter:drop-shadow(0 2px 3px #0009)}
    #vfRipple{position:fixed;z-index:9998;pointer-events:none;width:44px;height:44px;margin:-22px 0 0 -22px;
      border-radius:50%;border:3px solid #DC8335;opacity:0}
    #vfCap{position:fixed;left:24px;right:24px;bottom:18px;z-index:9997;pointer-events:none;background:#0F1016EE;
      border-radius:10px;border-left:6px solid #DC8335;padding:10px 18px;color:#fff;font:400 15px Roboto,Helvetica,sans-serif;
      box-shadow:0 8px 30px #0008;opacity:0}
    #vfCap b{display:block;font:700 11px Roboto,Helvetica,sans-serif;letter-spacing:.14em;color:#7FB8EA;margin-bottom:3px;text-transform:uppercase}
    .vfHi{position:fixed;z-index:9996;pointer-events:none;border:3px solid #DC8335;border-radius:8px;opacity:0}
    html{scroll-behavior:auto!important}
  \`;
  document.head.appendChild(st);
  const c = document.createElement('div'); c.id='vfCursor';
  c.innerHTML='<svg viewBox="0 0 24 24" width="26" height="26"><path d="M3 2l7.5 19 2.6-7.9L21 10.6z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  document.body.appendChild(c);
  const r = document.createElement('div'); r.id='vfRipple'; document.body.appendChild(r);
  const cap = document.createElement('div'); cap.id='vfCap'; cap.innerHTML='<b></b><span></span>'; document.body.appendChild(cap);
  const seen = new Map();
  window.__vt = (ms) => {
    for (const a of document.getAnimations()) {
      if (!seen.has(a)) seen.set(a, ms);
      a.pause(); a.currentTime = ms - seen.get(a);
    }
  };
})();`;

const rect = (sel) => `(() => { const e = document.querySelector(${JSON.stringify(sel)}); const r = e.getBoundingClientRect(); return {x:r.left, y:r.top, w:r.width, h:r.height, top:r.top + scrollY}; })()`;

/* Dashboard timelines. Times are seconds of shot content. */
const DASH_SHOTS = {
  dash_baseline: [
    { at: 0, cursor: [900, 520] },
    { at: 0.2, caption: ["VeriForge dashboard · approved baseline", "pallets/click · Click 8.5.1 · base commit 57d9ac6c2cf793217c7d7b5386281539f17d701c · upstream suite 2434 passed, 0 failed"] },
    { at: 0.6, moveTo: "#targetBody a", dur: 1.2 },
    { at: 2.2, hi: "#targetBody tr:nth-child(1)", until: 3.6 },
    { at: 3.4, moveTo: "#targetBody tr:nth-child(3) td:nth-child(2)", dur: 0.9, dx: -0.3 },
    { at: 3.6, hi: "#targetBody tr:nth-child(2), #targetBody tr:nth-child(3)", until: 5.4 },
    { at: 5.2, moveTo: "#targetBody tr:nth-child(6) td:nth-child(2)", dur: 0.8, dx: -0.35 },
    { at: 5.4, hi: "#targetBody tr:nth-child(6)", until: 99 },
  ],
  dash_packages: [
    { at: 0, cursor: [700, 400] },
    { at: 0.2, caption: ["Generated Harbor task packages", "five tasks built from the baseline — click a row to open its Harbor 0.25.0 package"] },
    { at: 0.3, scrollTo: "#tasksBody", offset: -110, dur: 1.8 },
    { at: 2.3, moveTo: "#tasksBody tr.click td:first-child", dur: 1.0, dx: -0.25 },
    { at: 3.5, click: true },
    { at: 3.7, caption: ["Package layout · Harbor 0.25.0", "scaffolded with  harbor task init  — the agent sees only instruction.md and the environment image"] },
    { at: 6.4, tab: "instruction.md", caption: ["instruction.md", "the task statement the coding agent receives"] },
    { at: 7.6, scrollEl: "#dBody", by: 260, dur: 1.6 },
    { at: 9.8, tab: "task.toml", caption: ["task.toml", "Harbor task config — verifier and agent timeouts, 2 CPUs / 4 GB, network_mode = no-network"] },
    { at: 12.6, tab: "environment/Dockerfile", caption: ["environment/Dockerfile", "digest-pinned python:3.12-slim; Click fetched at 57d9ac6c and HEAD asserted during the build"] },
    { at: 15.4, tab: "solution/reference.patch", caption: ["solution/reference.patch", "the reference implementation — hidden from the agent, used only by the oracle"] },
    { at: 16.8, scrollEl: "#dBody", by: 320, dur: 1.6 },
    { at: 19.0, tab: "tests/fail_to_pass.json", caption: ["tests/fail_to_pass.json", "20 feature tests that must fail before and pass after"] },
    { at: 21.9, tab: "tests/pass_to_pass.json", caption: ["tests/pass_to_pass.json", "1,655 upstream regression tests that must keep passing"] },
  ],
  dash_evidence: [
    { at: 0, cursor: [1000, 420] },
    { at: 0, scrollTo: ".tiles", offset: -150, dur: 0 },
    { at: 0.2, caption: ["Run evidence · dashboard", "15 Harbor runs executed · nop 0.0 and oracle 1.0 on 5/5 tasks · harbor lint clean"] },
    { at: 0.3, hi: "#tiles", until: 2.6 },
    { at: 2.7, scrollTo: "#replayBody", offset: -260, dur: 1.3 },
    { at: 3.4, caption: ["Reproducibility", "every package regenerated byte-identically; Harbor nop / oracle reproduced"] },
    { at: 4.1, hi: "#replayBody table", until: 99 },
  ],
};

const easeIO = (p) => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);

async function runDash(page, name, nFrames, emit, warp = 1) {
  await page.goto(DASH, { waitUntil: "networkidle" });
  await page.waitForSelector("#tasksBody tr.click");
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(OVERLAY);
  const acts = DASH_SHOTS[name].map((a) => ({ ...a, done: false }));
  let cur = { x: 640, y: 360 }, move = null, scroll = null, scrollEl = null, ripple = -9, capT = -9;
  const his = [];
  for (let f = 0; f < nFrames; f++) {
    const t = f / FPS / warp;
    for (const a of acts) {
      if (a.done || t + 1e-6 < a.at) continue;
      a.done = true;
      if (a.cursor) cur = { x: a.cursor[0] / 1.5, y: a.cursor[1] / 1.5 };
      if (a.caption) {
        await page.evaluate(([k, s]) => { const c = document.getElementById("vfCap"); c.querySelector("b").textContent = k; c.querySelector("span").textContent = s; c.dataset.at = "1"; }, a.caption);
        capT = t;
      }
      if (a.moveTo) {
        const r = await page.evaluate(rect(a.moveTo));
        move = { t0: t, dur: a.dur, from: { ...cur }, to: { x: r.x + r.w * (0.5 + (a.dx || 0)), y: r.y + r.h / 2 } };
      }
      if (a.click) { await page.mouse.click(cur.x, cur.y); ripple = t; }
      if (a.tab) {
        // the tab strip scrolls horizontally: bring the tab into view, then click it for real
        const sel = `#dTabs button[data-f="${a.tab}"]`;
        await page.evaluate((s) => { const b = document.querySelector(s); const strip = b.parentElement; strip.scrollLeft = Math.max(0, b.offsetLeft - strip.clientWidth / 2 + b.offsetWidth / 2); }, sel);
        const r = await page.evaluate(rect(sel));
        move = { t0: t, dur: 0.6, from: { ...cur }, to: { x: r.x + r.w / 2, y: r.y + r.h / 2 }, clickAfter: true };
      }
      if (a.scrollTo !== undefined) {
        const r = await page.evaluate(rect(a.scrollTo));
        const y0 = await page.evaluate(() => scrollY);
        scroll = { t0: t, dur: a.dur, from: y0, to: Math.max(0, r.top + (a.offset || 0)) };
      }
      if (a.scrollEl) {
        const y0 = await page.evaluate((s) => document.querySelector(s).scrollTop, a.scrollEl);
        scrollEl = { t0: t, dur: a.dur, sel: a.scrollEl, from: y0, to: y0 + a.by };
      }
      if (a.hi) his.push({ sel: a.hi, from: t, until: a.until });
    }
    if (move) {
      const p = move.dur ? Math.min(1, (t - move.t0) / move.dur) : 1, e = easeIO(p);
      cur = { x: move.from.x + (move.to.x - move.from.x) * e, y: move.from.y + (move.to.y - move.from.y) * e };
      if (p >= 1) {
        if (move.clickAfter) { await page.mouse.click(cur.x, cur.y); ripple = t; }
        move = null;
      }
    }
    if (scroll) {
      const p = scroll.dur ? Math.min(1, (t - scroll.t0) / scroll.dur) : 1;
      await page.evaluate((y) => window.scrollTo(0, y), scroll.from + (scroll.to - scroll.from) * easeIO(p));
      if (p >= 1) scroll = null;
    }
    if (scrollEl) {
      const p = Math.min(1, (t - scrollEl.t0) / scrollEl.dur);
      await page.evaluate(([s, y]) => { document.querySelector(s).scrollTop = y; }, [scrollEl.sel, scrollEl.from + (scrollEl.to - scrollEl.from) * easeIO(p)]);
      if (p >= 1) scrollEl = null;
    }
    await page.mouse.move(cur.x, cur.y);
    await page.evaluate(({ x, y, t, ripple, his, capT, ms }) => {
      document.getElementById("vfCursor").style.transform = `translate(${x}px,${y}px)`;
      const r = document.getElementById("vfRipple"), rp = (t - ripple) / 0.5;
      r.style.left = x + "px"; r.style.top = y + "px";
      r.style.opacity = rp >= 0 && rp < 1 ? String(1 - rp) : "0"; r.style.transform = `scale(${0.4 + rp})`;
      const cap = document.getElementById("vfCap"), cp = Math.min(1, (t - capT) / 0.35);
      cap.style.opacity = cap.dataset.at ? String(0.25 + 0.75 * cp) : "0";
      cap.style.transform = `translateY(${(1 - cp) * 8}px)`;
      document.querySelectorAll(".vfHi").forEach((e) => e.remove());
      for (const h of his) {
        if (t < h.from || t > h.until) continue;
        const rs = [...document.querySelectorAll(h.sel)].map((e) => e.getBoundingClientRect());
        if (!rs.length) continue;
        const l = Math.min(...rs.map((q) => q.left)) - 6, tp = Math.min(...rs.map((q) => q.top)) - 4;
        const rt = Math.max(...rs.map((q) => q.right)) + 6, bt = Math.max(...rs.map((q) => q.bottom)) + 4;
        const d = document.createElement("div"); d.className = "vfHi";
        Object.assign(d.style, { left: l + "px", top: tp + "px", width: rt - l + "px", height: bt - tp + "px",
          opacity: String(Math.min(1, (t - h.from) / 0.3, (h.until - t) / 0.3)) });
        document.body.appendChild(d);
      }
      window.__vt(ms);
    }, { x: cur.x, y: cur.y, t, ripple, his, capT, ms: t * 1000 });
    await emit(await page.screenshot({ type: "jpeg", quality: 95 }));
  }
}

async function runStage(page, name, nFrames, emit, warp = 1) {
  await page.goto("file://" + path.join(HERE, "stage", "stage.html") + "?shot=" + name);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(200);
  for (let f = 0; f < nFrames; f++) {
    await page.evaluate((t) => window.render(t), f / FPS / warp);
    await emit(await page.screenshot({ type: "jpeg", quality: 95 }));
  }
}

const newPage = (browser, kind) => kind === "dash"
  ? browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1.5 })
  : browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });

async function renderShot(browser, name) {
  const s = SHOTS[name];
  const dur = TIMING[name] || s.dur, warp = dur / s.dur;
  const n = Math.round((dur + (s.last ? 0 : TAIL)) * FPS);
  fs.mkdirSync(OUT, { recursive: true });
  const out = path.join(OUT, name + ".mp4");
  const ff = spawn("ffmpeg", ["-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "mjpeg", "-i", "-",
    "-vf", "scale=1920:1080:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-r", String(FPS), out],
    { stdio: ["pipe", "inherit", "inherit"] });
  const emit = (buf) => new Promise((res) => (ff.stdin.write(buf) ? res() : ff.stdin.once("drain", res)));
  const page = await newPage(browser, s.kind);
  const t0 = Date.now();
  if (s.kind === "dash") await runDash(page, name, n, emit, warp); else await runStage(page, name, n, emit, warp);
  ff.stdin.end();
  await new Promise((res) => ff.on("close", res));
  await page.close();
  console.log(`${name}: warp ${warp.toFixed(2)}, ${n} frames in ${((Date.now() - t0) / 1000).toFixed(0)} s -> ${out}`);
}

(async () => {
  const args = process.argv.slice(2);
  const browser = await chromium.launch({ channel: "chrome" });
  if (args[0] === "--still") {
    const [name, t] = [args[1], +args[2]];
    const s = SHOTS[name];
    const page = await newPage(browser, s.kind);
    let last;
    if (s.kind === "dash") await runDash(page, name, Math.round(t * FPS) + 1, async (b) => (last = b));
    else {
      await page.goto("file://" + path.join(HERE, "stage", "stage.html") + "?shot=" + name);
      await page.evaluate(() => document.fonts.ready);
      await page.evaluate((x) => window.render(x), t);
      last = await page.screenshot({ type: "jpeg", quality: 90 });
    }
    const p = path.join(args[3] || OUT, `still_${name}_${t}.jpg`);
    fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, last); console.log(p);
  } else {
    for (const name of args.length ? args : Object.keys(SHOTS)) await renderShot(browser, name);
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
