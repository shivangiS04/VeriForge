/* VeriForge dashboard */
const $ = (s) => document.querySelector(s);
const el = (t, c, h) => { const n = document.createElement(t); if (c) n.className = c; if (h !== undefined) n.innerHTML = h; return n; };
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (url, opts) => {
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error((await r.text()).slice(0, 400));
  return r.headers.get("content-type")?.includes("json") ? r.json() : r.text();
};
const post = (url, body) => api(url, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });

const STAGE_LABELS = {
  ingest: "Repository ingestion", analyze: "Codebase understanding",
  generate_tasks: "Task generation", reference_solutions: "Reference solutions",
  acceptance_tests: "Independent tests", validate: "Automated validation",
  score: "Quality scoring", variation: "Variation analysis", package: "Challenge packaging",
};
const SEQ = ["#cce3fd", "#9dc8f7", "#84b9f3", "#519ced", "#338ced", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"];
const CAT_HUES = ["--s1", "--s2", "--s3", "--s4", "--s5", "--s6", "--s7", "--s8"];

const S = { status: null, run: null, challenges: {}, selected: null, stages: {} };

/* ---------- pipeline rail ---------- */
function renderRail() {
  const rail = $("#rail"); rail.innerHTML = "";
  (S.status?.pipeline_stages || Object.keys(STAGE_LABELS)).forEach((id, i) => {
    const st = S.stages[id] || "";
    const li = el("li", st === "done" ? "done" : (st === "running" || st === "progress" ? "active" : ""));
    li.innerHTML = `<span class="st">${String(i + 1).padStart(2, "0")}</span>
      <span>${STAGE_LABELS[id] || id}<br><span class="st">${esc(st || "idle")}</span></span>`;
    rail.appendChild(li);
  });
}

/* ---------- boot ---------- */
async function boot() {
  S.status = await api("/api/status");
  $("#versionBadge").textContent = "v" + S.status.veriforge_version;
  $("#source").value = S.status.default_source;
  const ps = S.status.providers;
  const sel = $("#provider"); sel.innerHTML = "";
  sel.appendChild(el("option", null, "deterministic analyzer (offline)")).value = "deterministic";
  const opt = el("option", null, ps.anthropic.available ? "anthropic (live prose)" : "anthropic (key not set)");
  opt.value = "anthropic"; opt.disabled = !ps.anthropic.available; sel.appendChild(opt);
  const badge = $("#providerBadge");
  badge.className = "badge " + (ps.anthropic.available ? "ok" : "warn");
  badge.innerHTML = `<span class="dot"></span>${ps.anthropic.available
    ? "live LLM provider available" : "offline mode - no LLM key set"}`;
  if (S.status.public_demo) {
    // Public deployment is read-only: anything that would execute code is switched off.
    const src = $("#source");
    src.readOnly = true;
    ["#btnGenerate", "#btnEvaluate", "#btnReplay"].forEach((id) => {
      const b = $(id);
      if (b) { b.disabled = true; b.title = "Disabled on the read-only public demo: this runs code."; }
    });
    const note = el("p", "note", "Read-only public demo: this page shows stored, already-executed runs. " +
      "Generate, Evaluate and Replay execute code, so they only run when VeriForge is installed locally.");
    note.style.margin = "8px 0 0";
    src.closest("label").after(note);
    $("#versionBadge").before(el("span", "badge", "read-only demo"));
  }
  renderRail();
  await loadRuns();
  $("#btnIngest").click();          // show repository intelligence immediately
}

async function loadRuns() {
  const { runs } = await api("/api/runs");
  const sel = $("#runSelect"); sel.innerHTML = "";
  if (!runs.length) { sel.appendChild(el("option", null, "no runs yet")); return; }
  runs.forEach((r) => {
    const o = el("option", null, `${r.run_id}  (${r.totals.tasks_validated}/${r.totals.tasks_generated} validated)`);
    o.value = r.run_id; sel.appendChild(o);
  });
  sel.onchange = () => loadRun(sel.value);
  await loadRun(runs[0].run_id);
}

/* ---------- repo analysis ---------- */
$("#btnIngest").onclick = async () => {
  const btn = $("#btnIngest"); btn.disabled = true; btn.textContent = "Analysing...";
  try {
    const d = await post("/api/ingest", { source: $("#source").value });
    S.stages = { ingest: "done", analyze: "done" }; renderRail();
    renderRepo(d);
  } catch (e) { $("#repoBody").innerHTML = `<div class="empty" style="color:var(--critical)">${esc(e.message)}</div>`; }
  btn.disabled = false; btn.textContent = "Analyse";
};

function renderRepo(d) {
  const s = d.summary;
  const body = $("#repoBody"); body.className = ""; body.innerHTML = "";
  const tiles = el("div", "tiles");
  [["files", s.file_count], ["LOC", s.total_loc], ["modules", s.module_count],
   ["symbols", s.symbol_count], ["HTTP routes", s.route_count],
   ["recipes matched", d.applicable_recipes.filter((r) => r.applicable).length + "/" + d.applicable_recipes.length]]
    .forEach(([k, v]) => tiles.appendChild(el("div", "tile", `<div class="v">${v}</div><div class="k">${k}</div>`)));
  body.appendChild(tiles);

  const grid = el("div", "grid cols-2"); grid.style.marginTop = "14px";
  grid.appendChild(el("div", null, `<h2 class="sec">Detected</h2><dl class="kv">
    <dt>languages</dt><dd>${Object.entries(s.languages).map(([k, v]) => `${k} (${v} LOC)`).join(", ") || "-"}</dd>
    <dt>frameworks</dt><dd>${s.frameworks.join(", ") || "-"}</dd>
    <dt>entrypoints</dt><dd>${s.entrypoints.join(", ") || "-"}</dd>
    <dt>test framework</dt><dd>${s.test_framework || "-"}</dd>
    <dt>test command</dt><dd>${s.test_command.join(" ") || "-"}</dd>
    <dt>content hash</dt><dd>${s.content_hash.slice(0, 24)}...</dd>
    <dt>git commit</dt><dd>${s.git_commit ? s.git_commit.slice(0, 12) : "not a git repository"}</dd>
    <dt>conventions</dt><dd>${s.conventions.join("; ") || "-"}</dd>
    <dt>excluded</dt><dd>${Object.entries(d.skipped).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"}</dd></dl>`));

  const nbound = d.applicable_recipes.filter((r) => r.applicable).length;
  const recipes = el("div", null,
    `<h2 class="sec">Recipe applicability &mdash; ${nbound}/${d.applicable_recipes.length} bind</h2>`);
  const tb = el("table", "data", `<thead><tr><th>recipe</th><th>category</th><th>diff.</th><th>bound</th></tr></thead>`);
  const tbody = el("tbody");
  d.applicable_recipes.forEach((r) => {
    tbody.appendChild(el("tr", null,
      `<td class="mono" style="font-size:11.5px">${esc(r.id)}</td><td>${esc(r.category)}</td>
       <td>${esc(r.difficulty)}</td><td class="${r.applicable ? "st-passed" : "st-failed"}">${r.applicable ? "yes" : "no"}</td>`));
    (r.missing_requirements || []).forEach((m) => tbody.appendChild(el("tr", null,
      `<td colspan="4" class="note" style="padding-left:18px">&#8627; ${esc(m)}</td>`)));
  });
  tb.appendChild(tbody); recipes.appendChild(tb); grid.appendChild(recipes);
  body.appendChild(grid);

  if (d.routes.length) {
    const routes = el("div", null, `<h2 class="sec" style="margin-top:14px">HTTP surface (${d.routes.length})</h2>`);
    const t = el("table", "data", `<thead><tr><th>method</th><th>path</th><th>handler</th></tr></thead>`);
    const tb2 = el("tbody");
    d.routes.forEach((r) => tb2.appendChild(el("tr", null,
      `<td class="mono">${esc(r.method)}</td><td class="mono">${esc(r.path)}</td><td class="mono" style="color:var(--text-2)">${esc(r.handler)}</td>`)));
    t.appendChild(tb2); routes.appendChild(t); body.appendChild(routes);
  }
}

/* ---------- generation ---------- */
$("#btnGenerate").onclick = async () => {
  const btn = $("#btnGenerate"); btn.disabled = true; btn.textContent = "Generating...";
  S.stages = {}; renderRail();
  $("#jobPanel").style.display = ""; $("#jobLog").innerHTML = "";
  try {
    const { job_id } = await post("/api/generate", {
      source: $("#source").value, provider: $("#provider").value,
      repeats: parseInt($("#repeats").value, 10),
    });
    let seen = 0;
    while (true) {
      const job = await api("/api/jobs/" + job_id);
      job.events.slice(seen).forEach((e) => {
        S.stages[e.stage] = e.status;
        const extra = Object.entries(e).filter(([k]) => !["stage", "status", "at", "summary"].includes(k))
          .map(([k, v]) => `${k}=${typeof v === "object" ? JSON.stringify(v) : v}`).join("  ");
        $("#jobLog").appendChild(el("div", null, `<b>${esc(e.stage)}</b> ${esc(e.status)} ${esc(extra.slice(0, 260))}`));
      });
      if (job.events.length > seen) { seen = job.events.length; renderRail(); $("#jobLog").scrollTop = 1e6; }
      if (job.status === "done") { await loadRuns(); break; }
      if (job.status === "error") {
        $("#jobLog").appendChild(el("div", null, `<b style="color:var(--critical)">error</b> ${esc(job.error)}`));
        break;
      }
      await new Promise((r) => setTimeout(r, 450));
    }
  } catch (e) { $("#jobLog").appendChild(el("div", null, `<b style="color:var(--critical)">error</b> ${esc(e.message)}`)); }
  btn.disabled = false; btn.textContent = "Generate";
};

/* ---------- run rendering ---------- */
async function loadRun(runId) {
  const d = await api("/api/runs/" + runId);
  S.run = d; S.challenges = {};
  Object.keys(STAGE_LABELS).forEach((k) => (S.stages[k] = "done")); renderRail();
  renderEvidence(d.manifest);
  renderCards(d.manifest);
  renderVariation(d.variation, d.manifest);
  renderEvalPanel(d.manifest);
  const want = new URLSearchParams(location.hash.slice(1)).get("task");
  if (want && d.manifest.challenges.some((c) => c.task_id === want)) openDrawer(runId, want);
}

function renderEvidence(m) {
  $("#evidencePanel").style.display = "";
  $("#runBadge").textContent = m.run_id;
  const t = m.totals;
  const tiles = $("#tiles"); tiles.innerHTML = "";
  [["tasks generated", t.tasks_generated, ""],
   ["validated by execution", t.tasks_validated, "good"],
   ["rejected / unbound", t.tasks_rejected, t.tasks_rejected ? "crit" : ""],
   ["acceptance test cases", t.acceptance_test_cases, ""],
   ["tests failing on baseline", t.baseline_failures_confirmed, ""],
   ["pre-existing tests re-run", t.regression_tests_rerun, ""],
   ["deterministic repeats", `${t.deterministic_repeats_matching}/${t.tasks_generated}`, ""],
   ["run duration", m.duration_s + "s", ""]]
    .forEach(([k, v, c]) => tiles.appendChild(el("div", "tile " + c, `<div class="v">${v}</div><div class="k">${k}</div>`)));
  $("#evidenceNote").innerHTML =
    `Source <code>${esc(m.source.name)}</code> at content hash <code>${esc(m.source.content_hash.slice(0, 16))}</code>,
     provider <code>${esc(JSON.stringify(m.configuration.provider))}</code>,
     template <code>${esc(m.environment.prompt_template_version)}</code>,
     ${esc(m.environment.pytest)} on Python ${esc(m.environment.python)}.
     Every figure above was measured by executing the artefacts during this run.`;
}

function renderCards(m) {
  $("#challengeSection").style.display = "";
  const cards = $("#cards"); cards.innerHTML = "";
  m.challenges.forEach((c) => {
    const card = el("div", "card");
    card.dataset.task = c.task_id;
    const total = c.acceptance_total || 1;
    card.innerHTML = `
      <div class="chips">
        <span class="verdict ${esc(c.verdict)}">${esc(c.verdict)}</span>
        <span class="chip cat">${esc(c.category)}</span>
        <span class="chip ${esc(c.difficulty)}">${esc(c.difficulty)}</span>
        <span class="chip">q ${c.quality_score}</span>
      </div>
      <h4>${esc(c.title)}</h4>
      <div class="id">${esc(c.task_id)}</div>
      <div class="meter" title="baseline failures vs reference passes">
        <i style="width:${(c.baseline_failures / total) * 100}%;background:var(--critical)"></i>
        <i style="width:${((total - c.baseline_failures) / total) * 100}%;background:var(--good)"></i>
      </div>
      <div class="evidence">
        <span><b>${c.test_count}</b> test fns, ${c.acceptance_total} cases</span>
        <span><b>${c.baseline_failures}</b>/${c.acceptance_total} fail on baseline</span>
        <span><b>${c.acceptance_passed}</b>/${c.acceptance_total} pass on reference</span>
        <span><b>${c.regression_passed}</b> regression ok</span>
        <span>repeat ${c.deterministic === true ? "match" : c.deterministic === false ? "MISMATCH" : "n/a"}</span>
      </div>
      <div class="evidence"><span>${esc(c.modules.join(", "))}</span></div>
      <div class="evidence"><span>patch ${c.patch.files} file(s), +${c.patch.lines_added}/-${c.patch.lines_removed}</span></div>`;
    card.onclick = () => openDrawer(m.run_id, c.task_id);
    cards.appendChild(card);
  });
}

/* ---------- variation ---------- */
function renderVariation(v, m) {
  $("#analysisSection").style.display = "";
  const body = $("#variationBody");
  const bars = (title, dist, hueByIndex) => {
    const max = Math.max(...Object.values(dist), 1);
    let h = `<h2 class="sec" style="margin-top:4px">${title}</h2>`;
    Object.entries(dist).sort((a, b) => b[1] - a[1]).forEach(([k, n], i) => {
      const hue = hueByIndex ? `var(${CAT_HUES[i % 8]})` : "var(--seq-400)";
      h += `<div class="barrow"><span class="lbl" title="${esc(k)}">${esc(k)}</span>
        <span class="track"><i style="width:${(n / max) * 100}%;background:${hue}"></i></span>
        <span class="num">${n}</span></div>`;
    });
    return h;
  };
  body.innerHTML = `<dl class="kv" style="margin-bottom:14px">
      <dt>challenges compared</dt><dd>${v.challenge_count} (${v.pair_count} pairs)</dd>
      <dt>mean similarity</dt><dd>${v.mean_similarity}  (max ${v.max_similarity}, min ${v.min_similarity})</dd>
      <dt>near-duplicates</dt><dd>${v.near_duplicate_pairs.length} above threshold ${v.near_duplicate_threshold}</dd>
      <dt>distinct categories</dt><dd>${v.distinct_categories} (entropy ${v.category_entropy})</dd>
      <dt>difficulty entropy</dt><dd>${v.difficulty_entropy}</dd>
      <dt>files touched</dt><dd>${v.modules_touched}</dd>
      <dt>scenario classes</dt><dd>${v.distinct_scenario_kinds}</dd>
      <dt>verdict</dt><dd>${esc(v.verdict)}</dd></dl>`
    + bars("Engineering category", v.category_distribution, true)
    + bars("Declared difficulty", v.difficulty_distribution, true)
    + bars("Repository files touched", v.module_distribution, false);

  const ids = m.challenges.map((c) => c.task_id);
  const short = (id) => id.replace(/^VF-/, "").replace(/-[0-9a-f]{8}$/, "");
  const abbr = (id) => short(id).split("-").map((w) => w.slice(0, 4)).join("\u00b7");
  const lookup = {};
  (v.pairs || []).forEach((p) => { lookup[p.a + "|" + p.b] = p; lookup[p.b + "|" + p.a] = p; });
  let html = `<table class="heat"><tr><th></th>${ids.map((i) => `<th class="col" title="${esc(short(i))}">${esc(abbr(i))}</th>`).join("")}</tr>`;
  ids.forEach((a) => {
    html += `<tr><th>${esc(short(a))}</th>`;
    ids.forEach((b) => {
      if (a === b) { html += `<td style="background:var(--surface-3);color:var(--text-3)">-</td>`; return; }
      const p = lookup[a + "|" + b];
      const val = p ? p.combined : 0;
      const bg = SEQ[Math.min(9, Math.floor(val * 10))];
      const ink = val > 0.45 ? "#fff" : "#16314d";
      html += `<td style="background:${bg};color:${ink}" title="${esc(short(a))} vs ${esc(short(b))}: text ${p?.text_similarity}, files ${p?.file_overlap}, same category ${p?.same_category}">${val.toFixed(2)}</td>`;
    });
    html += `</tr>`;
  });
  $("#heatBody").innerHTML = html + `</table>
    <p class="note" style="margin-top:8px">Lower is better: each cell is
      0.5&middot;text + 0.3&middot;file-overlap + 0.2&middot;same-category. Hover a cell for the breakdown.</p>`;
}

/* ---------- evaluation ---------- */
function renderEvalPanel(m) {
  $("#evalPanel").style.display = "";
  const t = $("#evalTask"); t.innerHTML = "";
  m.challenges.forEach((c) => { const o = el("option", null, `${c.task_id} - ${c.title}`); o.value = c.task_id; t.appendChild(o); });
  const c = $("#evalCandidate"); c.innerHTML = "";
  const ref = el("option", null, "the stored reference patch (expected: PASS)"); ref.value = "__reference__"; c.appendChild(ref);
  (S.status.candidates || []).forEach((n) => {
    const o = el("option", null, `${n} (a deliberately partial attempt)`); o.value = n; c.appendChild(o);
  });
}

$("#btnEvaluate").onclick = async () => {
  const btn = $("#btnEvaluate"); btn.disabled = true; btn.textContent = "Running...";
  const out = $("#evalResult"); out.className = ""; out.innerHTML = `<div class="empty">executing in an isolated snapshot...</div>`;
  const cand = $("#evalCandidate").value;
  try {
    const r = await post("/api/evaluate", {
      run_id: S.run.manifest.run_id, task_id: $("#evalTask").value,
      use_reference: cand === "__reference__",
      candidate_file: cand === "__reference__" ? null : cand,
    });
    const cls = r.overall === "PASS" ? "VALIDATED" : r.overall === "FAIL" ? "REJECTED" : "ENVIRONMENT_ERROR";
    let h = `<div class="chips"><span class="verdict ${cls}">${esc(r.overall)}</span>
      <span class="chip">${esc(r.candidate)}</span><span class="chip">${r.duration_s}s</span></div>
      <dl class="kv" style="margin:10px 0">
        <dt>acceptance</dt><dd>${r.acceptance.passed} passed, ${r.acceptance.failed + r.acceptance.errors} failed of ${r.acceptance.total}</dd>
        <dt>regression</dt><dd>${r.regression.passed} passed, ${r.regression.failed + r.regression.errors} failed - ${esc(r.regression.status)}</dd>
        <dt>criteria</dt><dd>${r.acceptance_criteria.declared} declared; ${esc(r.acceptance_criteria.status)}</dd>
        <dt>applied via</dt><dd>${esc(r.solution_applied_via)}</dd></dl>`;
    const bad = r.acceptance.results.filter((x) => x.status !== "passed");
    if (bad.length) {
      h += `<h2 class="sec">Failing acceptance tests</h2><table class="data"><tbody>` +
        bad.map((x) => `<tr><td class="mono">${esc(x.name.split("::").pop())}</td>
          <td class="st-${esc(x.status)}">${esc(x.status)}</td>
          <td style="color:var(--text-2)">${esc((x.message || "").split("\n")[0].slice(0, 150))}</td></tr>`).join("") +
        `</tbody></table>`;
    } else {
      h += `<p class="note">Every acceptance test passed and the repository's own suite is still green.</p>`;
    }
    out.innerHTML = h;
  } catch (e) { out.innerHTML = `<div class="empty" style="color:var(--critical)">${esc(e.message)}</div>`; }
  btn.disabled = false; btn.textContent = "Run evaluation";
};

$("#btnReplay").onclick = async () => {
  const btn = $("#btnReplay"); btn.disabled = true; btn.textContent = "Replaying...";
  const out = $("#evalResult"); out.className = ""; out.innerHTML = `<div class="empty">re-executing stored artefacts...</div>`;
  try {
    const r = await post("/api/replay", { run_id: S.run.manifest.run_id });
    out.innerHTML = `<div class="chips"><span class="verdict ${r.all_reproduced ? "VALIDATED" : "REJECTED"}">
        ${r.all_reproduced ? "ALL EVIDENCE REPRODUCED" : "REPLAY MISMATCH"}</span></div>
      <table class="data"><thead><tr><th>task</th><th>hash</th><th>patch</th>
        <th>baseline fails</th><th>reference pass</th><th>regression</th><th>reproduced</th></tr></thead><tbody>`
      + r.replays.map((x) => `<tr><td class="mono" style="font-size:11px">${esc(x.task_id)}</td>
          <td class="${x.content_hash_matches ? "st-passed" : "st-failed"}">${x.content_hash_matches ? "match" : "differs"}</td>
          <td class="${x.patch_applies ? "st-passed" : "st-failed"}">${x.patch_applies ? "applies" : "stale"}</td>
          <td>${x.baseline_failures}</td><td>${x.reference_passed}</td><td>${x.regression_passed}</td>
          <td class="${x.evidence_reproduced ? "st-passed" : "st-failed"}">${x.evidence_reproduced ? "yes" : "no"}</td></tr>`).join("")
      + `</tbody></table><p class="note" style="margin-top:8px">Replay re-runs the archived patch and
         hidden tests against the pinned content hash. LLM prose is stochastic; this stored-artefact
         replay is what VeriForge guarantees to be deterministic.</p>`;
  } catch (e) { out.innerHTML = `<div class="empty" style="color:var(--critical)">${esc(e.message)}</div>`; }
  btn.disabled = false; btn.textContent = "Replay stored evidence";
};

/* ---------- drawer ---------- */
const TABS = [["task", "Task"], ["criteria", "Acceptance criteria"], ["validation", "Validation evidence"],
              ["quality", "Quality score"], ["tests", "Hidden tests"], ["patch", "Reference patch"],
              ["provenance", "Provenance"]];

async function openDrawer(runId, taskId) {
  document.querySelectorAll(".card").forEach((c) => c.classList.toggle("sel", c.dataset.task === taskId));
  const d = S.challenges[taskId] || (S.challenges[taskId] = await api(`/api/runs/${runId}/challenges/${taskId}`));
  S.selected = d;
  $("#dTitle").textContent = d.spec.title;
  $("#dVerdict").textContent = d.validation?.verdict || "NOT_VALIDATED";
  $("#dVerdict").className = "verdict " + (d.validation?.verdict || "NOT_VALIDATED");
  const tabs = $("#dTabs"); tabs.innerHTML = "";
  TABS.forEach(([id, label], i) => {
    const b = el("button", i === 0 ? "on" : "", label);
    b.onclick = () => { tabs.querySelectorAll("button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); renderTab(id); };
    tabs.appendChild(b);
  });
  const wantTab = new URLSearchParams(location.hash.slice(1)).get("tab");
  const idx = Math.max(0, TABS.findIndex(([t]) => t === wantTab));
  tabs.querySelectorAll("button").forEach((x, i) => x.classList.toggle("on", i === idx));
  renderTab(TABS[idx][0]);
  $("#drawer").classList.add("open"); $("#scrim").classList.add("open");
}
$("#dClose").onclick = $("#scrim").onclick = () => {
  $("#drawer").classList.remove("open"); $("#scrim").classList.remove("open");
  document.querySelectorAll(".card").forEach((c) => c.classList.remove("sel"));
};

function miniMarkdown(md) {
  let h = esc(md)
    .replace(/^### (.*)$/gm, "<h3>$1</h3>").replace(/^## (.*)$/gm, "<h2>$1</h2>").replace(/^# (.*)$/gm, "<h1>$1</h1>")
    .replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/^\| (.*) \|$/gm, (m0, row) => {
      const cells = row.split(" | ");
      if (cells.every((c) => /^[\s-]*$/.test(c))) return "";          // table rule row
      if (cells.every((c) => c.trim() === "")) return "";              // empty row
      return `<tr>${cells.map((c) => `<td>${c}</td>`).join("")}</tr>`;
    })
    .replace(/(<tr>[\s\S]*?<\/tr>\n?)+/g, (t) => `<table>${t}</table>`)
    .replace(/^- (.*)$/gm, "<li>$1</li>")
    .replace(/(<li>[\s\S]*?<\/li>\n?)+/g, (t) => `<ul>${t}</ul>`)
    .replace(/^---$/gm, "<hr>");
  return h.split(/\n{2,}/).map((block) => {
    const b = block.trim();
    if (!b) return "";
    return /^<(h1|h2|h3|ul|table|hr|pre)/.test(b) ? b : `<p>${b}</p>`;
  }).join("\n");
}

function colorDiff(diff) {
  return diff.split("\n").map((l) => {
    const c = l.startsWith("+++") || l.startsWith("---") || l.startsWith("diff ") ? "hd"
      : l.startsWith("@@") ? "at" : l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "";
    return c ? `<span class="${c}">${esc(l)}</span>` : esc(l);
  }).join("\n");
}

function suiteTable(suite, title) {
  if (!suite) return "";
  const rows = suite.outcomes.map((o) => `<tr><td class="mono" style="font-size:11px">${esc(o.name.split("::").pop())}</td>
    <td class="st-${esc(o.status)}">${esc(o.status)}</td><td style="color:var(--text-3)">${o.duration_s}s</td>
    <td style="color:var(--text-2)">${esc((o.message || "").split("\n")[0].slice(0, 120))}</td></tr>`).join("");
  return `<h2 class="sec" style="margin-top:16px">${esc(title)}
      <span class="chip">${suite.passed} passed, ${suite.failed} failed, ${suite.errors} errors - exit ${suite.exit_code}, ${suite.duration_s}s</span></h2>
    <div class="note mono" style="margin-bottom:6px">$ ${esc(suite.command.join(" "))}</div>
    <table class="data"><tbody>${rows}</tbody></table>`;
}

function renderTab(id) {
  const d = S.selected, b = $("#dBody");
  const list = (items) => `<ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`;
  if (id === "task") {
    b.className = "body md"; b.innerHTML = miniMarkdown(d.task_markdown);
  } else if (id === "criteria") {
    b.className = "body";
    b.innerHTML = `<h2 class="sec">Acceptance criteria (${d.spec.acceptance_criteria.length})</h2>${list(d.spec.acceptance_criteria)}
      <h2 class="sec" style="margin-top:18px">Functional requirements (${d.spec.functional_requirements.length})</h2>${list(d.spec.functional_requirements)}
      <h2 class="sec" style="margin-top:18px">Constraints</h2>${list(d.spec.constraints)}
      <h2 class="sec" style="margin-top:18px">Test expectations</h2>${list(d.spec.test_expectations)}
      <h2 class="sec" style="margin-top:18px">Grounded symbols</h2>${list(d.spec.grounded_symbols)}`;
  } else if (id === "validation") {
    b.className = "body";
    const v = d.validation;
    if (!v) { b.innerHTML = `<div class="empty">this run skipped validation</div>`; return; }
    const checks = Object.entries(v.checks).map(([k, ok]) =>
      `<tr><td>${esc(k.replace(/_/g, " "))}</td><td class="${ok ? "st-passed" : "st-failed"}">${ok ? "pass" : "FAIL"}</td></tr>`).join("");
    b.innerHTML = `<div class="chips"><span class="verdict ${esc(v.verdict)}">${esc(v.verdict)}</span>
        <span class="chip">${v.duration_s}s</span>
        <span class="chip">repeat ${v.deterministic === true ? "match" : v.deterministic === false ? "MISMATCH" : "n/a"}</span></div>
      <h2 class="sec" style="margin-top:14px">Checks</h2><table class="data"><tbody>${checks}</tbody></table>
      <h2 class="sec" style="margin-top:16px">Findings</h2>${list(v.reasons)}
      <h2 class="sec" style="margin-top:16px">Tests failing on the unmodified repository (${v.failing_on_baseline.length})</h2>
      ${list(v.failing_on_baseline.map((n) => n.split("::").pop()))}
      ${suiteTable(v.baseline_acceptance, "1. Acceptance suite on the untouched baseline")}
      ${suiteTable(v.reference_acceptance, "2. Acceptance suite on the reference implementation")}
      ${suiteTable(v.repeat_acceptance, "3. Repeat run (determinism)")}
      ${suiteTable(v.reference_regression, "4. Pre-existing suite against the reference")}
      ${suiteTable(v.baseline_suite, "0. Pre-existing suite on the baseline")}`;
  } else if (id === "quality") {
    b.className = "body";
    const q = d.quality;
    let h = `<div class="chips"><span class="chip">total ${q.total} / 100</span><span class="chip">${esc(q.band)}</span></div>
      <p class="note" style="margin:10px 0 16px">The score rates the <em>artefact</em>. It cannot promote a
       challenge that failed execution validation - the band carries that gate explicitly.</p>`;
    Object.entries(q.components).forEach(([k, c]) => {
      h += `<div class="barrow"><span class="lbl">${esc(k.replace(/_/g, " "))}</span>
        <span class="track"><i style="width:${c.score * 100}%"></i></span>
        <span class="num">${(c.score * 100).toFixed(0)}%</span></div>
        <div class="reason">${esc(c.reason)} <span style="color:var(--text-3)">[weight ${(c.weight * 100).toFixed(0)}%, contributes ${c.weighted} pts, source: ${esc(c.source)}]</span></div>`;
    });
    b.innerHTML = h;
  } else if (id === "tests") {
    b.className = "body";
    b.innerHTML = `<p class="note">Installed at <code>${esc(d.tests_meta.install_path)}</code> -
      ${d.tests_meta.test_names.length} tests across scenario classes:
      ${d.tests_meta.scenario_kinds.map((k) => `<span class="chip">${esc(k)}</span>`).join(" ")}</p>
      <p class="note" style="margin-bottom:12px">Hidden from candidates. Assert observable behaviour only.</p>
      <pre class="code">${esc(d.tests_source)}</pre>`;
  } else if (id === "patch") {
    b.className = "body";
    b.innerHTML = `<p class="note" style="margin-bottom:12px">Reference solution - ${d.patch_ops.length} anchored
      operation(s). Stored apart from the candidate-facing task and applied only inside isolated snapshots.</p>
      <pre class="code">${colorDiff(d.patch_diff)}</pre>`;
  } else {
    b.className = "body";
    b.innerHTML = `<h2 class="sec">Provenance</h2><pre class="code">${esc(JSON.stringify(d.provenance, null, 2))}</pre>
      <h2 class="sec" style="margin-top:16px">Prose source</h2><p class="note">${esc(d.spec.prose_source)}</p>`;
  }
}

boot();
