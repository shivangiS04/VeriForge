/* VeriForge dashboard: Harbor task factory view (read-only, from committed evidence) */
const $ = (s) => document.querySelector(s);
const el = (t, c, h) => { const n = document.createElement(t); if (c) n.className = c; if (h !== undefined) n.innerHTML = h; return n; };
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const api = async (url) => {
  const r = await fetch(url);
  if (!r.ok) throw new Error((await r.text()).slice(0, 400));
  return r.headers.get("content-type")?.includes("json") ? r.json() : r.text();
};
const fmt = (v) => (v === null || v === undefined ? "—" : typeof v === "number" ? String(+v.toFixed(4)) : esc(v));
const yes = (b) => (b ? `<span class="ok">yes</span>` : `<span class="bad">no</span>`);
const reward = (v, want) => (v === null || v === undefined ? `<span class="muted">—</span>`
  : `<span class="${v === want ? "ok" : "bad"}">${fmt(v)}</span>`);
const S = { run: null, task: null, status: null };

async function boot() {
  try { S.status = await api("/api/status"); } catch (e) { S.status = null; }
  const runs = await api("/api/harbor/runs");
  const sel = $("#runSelect");
  if (!runs.length) { $("#targetBody").textContent = "No Harbor factory run found. Run `veriforge harbor generate`."; return; }
  runs.forEach((r) => sel.appendChild(el("option", "", `${esc(r.run_id)}`)));
  sel.onchange = () => load(sel.value);
  await load(runs[0].run_id);
}

async function load(runId) {
  S.run = await api(`/api/harbor/runs/${runId}`);
  renderHero(); renderTarget(); renderTiles(); renderTasks(); renderFunnel(); renderProbe(); renderVariation(); renderReplay();
}


// Every figure here is computed from the loaded run's evidence; nothing is hard-coded.
function renderHero() {
  const { summary: s, toolchain: tc } = S.run;
  const runs = S.run.harbor_runs || {};
  const built = s.tasks.filter((t) => t.status === "BUILT");
  const nop = built.map((t) => runs[t.task_id]?.nop?.reward);
  const orc = built.map((t) => runs[t.task_id]?.oracle?.reward);
  let k = 0, n = 0;
  built.forEach((t) => {
    const m = t.mutation || {};
    ["semantic", "ablation"].forEach((x) => { if (m[x]) { k += m[x].killed; n += m[x].total; } });
  });
  const all = (xs, v) => xs.length && xs.every((x) => x === v);
  const facts = [
    [`${esc(s.target.repository)} ${esc(s.target.version)}`, "approved baseline"],
    [String(built.length), "generated feature challenges"],
    [`Harbor ${esc(tc.harbor.harbor_version)}`, "task format and runner"],
    [`${nop.filter((x) => x === 0).length}/${built.length} × 0.0`, "NOP agent reward (task not solved by doing nothing)", all(nop, 0)],
    [`${orc.filter((x) => x === 1).length}/${built.length} × 1.0`, "ORACLE agent reward (reference solution passes)", all(orc, 1)],
    [`${k}/${n}`, "mutation cases caught by the tests", n > 0 && k === n],
  ];
  $("#heroFacts").innerHTML = facts.map(([v, k2, good]) =>
    `<div class="fact"><div class="v ${good ? "ok" : ""}">${v}</div><div class="k">${k2}</div></div>`).join("");
  const pub = S.status && S.status.public_demo;
  $("#heroNotice").innerHTML = (pub
    ? "<b>Read-only public demo.</b> Everything below is the stored evidence of Harbor runs that were executed beforehand on a developer machine (" +
      `${esc(S.run.summary.created_at || "")}). Harbor is <b>not</b> executing on this server, and nothing here can run code.`
    : "Everything below is read from the stored evidence of completed Harbor runs.") +
    " Each task row opens the real package, the recorded NOP / ORACLE trial logs and the mutation results.";
}

async function openReport() {
  const text = await api(`/api/harbor/runs/${S.run.summary.run_id}/report`);
  $("#dTitle").textContent = "Validation report";
  $("#dTabs").innerHTML = "";
  $("#dBody").innerHTML = `<pre class="file" style="white-space:pre-wrap">${esc(text)}</pre>`;
  $("#drawer").classList.add("open"); $("#scrim").classList.add("open");
}

function renderTarget() {
  const { summary: s, baseline: b, baseline_suite: suite, toolchain: tc } = S.run;
  $("#harborBadge").textContent = `harbor ${tc.harbor.harbor_version}`;
  const o = suite.outcomes;
  $("#targetBody").className = "";
  $("#targetBody").innerHTML = `
    <table class="hx">
      <tr><th>Repository</th><td><a href="${esc(s.target.repository_url)}">${esc(s.target.repository)}</a> &middot; version ${esc(s.target.version)} &middot; ${esc(s.target.license)}</td></tr>
      <tr><th>Approved base commit</th><td><code>${esc(s.target.base_commit)}</code></td></tr>
      <tr><th>Verified HEAD / tree</th><td><code>${esc(b.commit)}</code> / <code>${esc(b.tree)}</code></td></tr>
      <tr><th>Verification checks</th><td>${Object.entries(b.checks).map(([k, v]) => `<span class="pill">${esc(k)}: ${yes(v)}</span>`).join(" ")}</td></tr>
      <tr><th>Command</th><td><code>${esc(b.verification_command)}</code></td></tr>
      <tr><th>Upstream suite at baseline</th><td>${o.passed || 0} passed, ${o.skipped || 0} skipped, ${o.xfailed || 0} xfailed,
        <b>${o.failed || 0} failed</b>, ${o.error || 0} errors <span class="muted">(${esc(suite.command)})</span></td></tr>
      <tr><th>Toolchain</th><td>Harbor ${esc(tc.harbor.harbor_version)} (${esc(tc.harbor.harbor_python)}, separate venv) &middot; Docker ${esc(tc.docker_server)}</td></tr>
      <tr><th>Generation</th><td>${esc(s.generation.provider)} &middot; mode <code>${esc(s.generation.mode)}</code> &middot; live model calls: ${yes(s.generation.live_model_calls)}</td></tr>
    </table>`;
}

function renderTiles() {
  const t = S.run.summary.totals;
  const tiles = $("#tiles"); tiles.innerHTML = "";
  [["proposals screened", t.proposals, ""], ["selected", t.selected, ""],
   ["tasks built", t.tasks_built, "good"], ["fail→pass tests", t.fail_to_pass_tests, ""],
   ["pass→pass tests", t.pass_to_pass_tests, ""], ["local proof ok", `${t.local_proof_ok}/${t.tasks_built}`, "good"],
   ["Harbor nop = 0.0", `${t.harbor_nop_reward_0}/${t.tasks_built}`, "good"],
   ["Harbor oracle = 1.0", `${t.harbor_oracle_reward_1}/${t.tasks_built}`, "good"],
   ["Harbor runs executed", t.harbor_runs_executed, ""], ["harbor lint clean", t.harbor_static_ok ? "yes" : "no", t.harbor_static_ok ? "good" : "crit"]]
    .forEach(([k, v, c]) => tiles.appendChild(el("div", "tile " + c, `<div class="v">${v}</div><div class="k">${k}</div>`)));
  $("#legendNote").innerHTML = `<span class="pill local">local</span> VeriForge's own container proof (task image, network off, source read-only, graded by the task's <code>tests/test.sh</code>).
    <span class="pill harbor">harbor</span> rewards recorded by Harbor itself from <code>harbor run</code>. The two are measured separately and never substituted for each other.`;
}

function renderTasks() {
  const runs = S.run.harbor_runs || {};
  const rows = S.run.summary.tasks.map((t) => {
    if (t.status !== "BUILT") return `<tr><td>${esc(t.task_id)}</td><td colspan="9" class="bad">REJECTED: ${esc((t.problems || []).join("; "))}</td></tr>`;
    const h = runs[t.task_id] || {};
    const m = t.mutation || {};
    return `<tr class="click" data-task="${esc(t.task_id)}">
      <td><b>${esc(t.title)}</b><div class="muted">${esc(t.task_id)}</div></td>
      <td>${esc(t.category)}<div class="muted">${esc(t.difficulty)}</div></td>
      <td>${t.fail_to_pass}</td><td>${t.pass_to_pass}<div class="muted">${t.pass_to_pass_files} files</div></td>
      <td>+${t.patch.lines_added} / -${t.patch.lines_removed}</td>
      <td><span class="pill local">local</span> ${reward(t.local.baseline_reward, 0)} / ${reward(t.local.reference_reward, 1)} / ${reward(t.local.reference_repeat_reward, 1)}</td>
      <td>${m.semantic ? `${m.semantic.killed}/${m.semantic.total}` : "—"}<div class="muted">ablations ${m.ablation ? `${m.ablation.killed}/${m.ablation.total}` : "—"}</div></td>
      <td><span class="pill harbor">harbor</span> ${reward(h.nop?.reward, 0)}</td>
      <td><span class="pill harbor">harbor</span> ${reward(h.oracle?.reward, 1)}</td>
      <td>${h.nop?.exception || h.oracle?.exception ? `<span class="bad">${esc(h.nop?.exception || h.oracle?.exception)}</span>` : `<span class="ok">none</span>`}</td></tr>`;
  }).join("");
  $("#tasksBody").innerHTML = `<table class="hx"><tr><th>Task</th><th>Category</th><th>fail→pass</th><th>pass→pass</th><th>Patch</th>
    <th>Local baseline / reference / repeat</th><th>Mutants killed</th><th>nop</th><th>oracle</th><th>Exceptions</th></tr>${rows}</table>`;
  document.querySelectorAll("tr.click").forEach((r) => (r.onclick = () => openTask(r.dataset.task)));
}

function renderFunnel() {
  const sc = S.run.screening;
  $("#funnelBody").innerHTML = `<p class="note">${sc.proposals} grounded proposals &rarr; ${Object.entries(sc.funnel).map(([k, v]) => `${esc(k)} ${v}`).join(", ")}</p>
    <table class="hx"><tr><th>Proposal</th><th>Decision</th><th>Score</th><th>Reason</th></tr>
    ${sc.decisions.map((d) => `<tr><td>${esc(d.title)}<div class="muted">${esc(d.proposal_id)}</div></td>
      <td class="${d.status === "selected" ? "ok" : "muted"}">${esc(d.status)}<div class="muted">${esc(d.stage)}</div></td>
      <td>${fmt(d.score)}</td><td>${esc(d.reason)}</td></tr>`).join("")}</table>`;
}

function renderProbe() {
  const runs = S.run.harbor_runs || {};
  const rows = Object.entries(runs).map(([tid, r]) => {
    const p = r["isolation-probe"]?.isolation_probe;
    if (!p) return "";
    return `<tr><td>${esc(tid.replace("click-feature-", ""))}</td><td>${yes(!p.tests_dir_exists)}</td><td>${yes(!p.solution_dir_exists)}</td>
      <td>${yes(!p.hidden_files_found.length)}</td><td>${esc(p.user)} (${p.uid})</td><td>${yes(!p.network_egress_observed)}</td>
      <td>${yes(p.git_head === S.run.summary.target.base_commit && p.git_status_porcelain === "")}</td></tr>`;
  }).join("");
  $("#probeBody").innerHTML = rows ? `<table class="hx"><tr><th>Task</th><th>no /tests</th><th>no /solution</th><th>no hidden files</th><th>agent user</th><th>egress blocked</th><th>pristine baseline</th></tr>${rows}</table>
    <p class="note">Recorded by a probe agent run through <code>harbor run</code> during the agent phase. DNS resolution is permitted by Harbor's egress sidecar; HTTP(S) requests are blocked.</p>`
    : `<p class="empty">No probe runs in this factory run.</p>`;
}

function renderVariation() {
  const v = S.run.variation;
  const head = `<p class="note">Mean pairwise similarity <b>${v.mean_similarity}</b> (max ${v.max_similarity}; near-duplicate threshold ${v.near_duplicate_threshold}),
    ${v.distinct_categories} categories, difficulty ${esc(JSON.stringify(v.difficulty_distribution))}.</p>`;
  const rows = v.pairs.map((p) => `<tr><td>${esc(p.a.replace("click-feature-", ""))}</td><td>${esc(p.b.replace("click-feature-", ""))}</td>
    <td>${p.changed_symbols}</td><td>${p.test_api_usage}</td><td>${p.acceptance_text}</td><td>${p.interaction_kinds}</td><td>${p.category}</td><td><b>${p.combined}</b></td></tr>`).join("");
  $("#variationBody").innerHTML = head + `<table class="hx"><tr><th>A</th><th>B</th><th>changed symbols</th><th>test API usage</th><th>acceptance text</th><th>interactions</th><th>category</th><th>combined</th></tr>${rows}</table>`;
}

function renderReplay() {
  const parts = [];
  for (const [key, label] of [["replay", "Local replay"], ["replay_harbor", "Replay with Harbor runs"]]) {
    const r = S.run[key];
    if (!r) continue;
    parts.push(`<h4>${label} <span class="muted">${esc(r.replayed_at)}</span></h4><table class="hx"><tr><th>Task</th><th>package byte-identical</th><th>baseline</th><th>reference</th><th>harbor nop / oracle</th><th>reproduced</th></tr>
      ${r.tasks.map((t) => `<tr><td>${esc(t.task_id)}</td><td>${yes(t.package_sha256_match)}</td><td>${reward(t.baseline_reward, 0)}</td><td>${reward(t.reference_reward, 1)}</td>
      <td>${t.harbor ? `${reward(t.harbor.nop.reward, 0)} / ${reward(t.harbor.oracle.reward, 1)}` : "—"}</td><td>${yes(t.reproduced)}</td></tr>`).join("")}</table>`);
  }
  $("#replayBody").innerHTML = parts.join("") || `<p class="empty">No replay recorded for this run yet (<code>veriforge harbor replay</code>).</p>`;
}

const ORDER = ["instruction.md", "task.toml", "environment/Dockerfile", "solution/solve.sh", "solution/reference.patch", "tests/test.sh", "tests/fail_to_pass.json", "tests/pass_to_pass.json"];

async function trialView(taskId, agent) {
  const t = await api(`/api/harbor/runs/${S.run.summary.run_id}/trials/${taskId}/${agent}`);
  const order = ["verifier/reward.txt", "verifier/test-stdout.txt", "verifier/fail_to_pass.log",
                 "verifier/pass_to_pass.log", "agent/oracle.txt", "agent/isolation_probe.json",
                 "result.json", "trial.log", "job/result.json", "job/job.log"];
  const names = [...order.filter((n) => t.files[n]), ...Object.keys(t.files).filter((n) => !order.includes(n))];
  return `<p class="note"><span class="pill harbor">harbor</span> recorded result of
      <code>${esc(t.command || "")}</code> &mdash; reward <b>${fmt(t.reward)}</b>, exit code ${fmt(t.exit_code)},
      ${fmt(t.duration_s)} s, exception: ${esc(t.exception || "none")}.
      These are the stored files from that run; they were not produced on this server.</p>` +
    names.map((n) => `<h4>${esc(n)} <span class="muted">${t.files[n].bytes} B${t.files[n].truncated ? ", preview truncated" : ""}</span></h4>
      <pre class="file">${esc(t.files[n].content)}</pre>`).join("");
}

async function recordsView(taskId, key) {
  const r = await api(`/api/harbor/runs/${S.run.summary.run_id}/tasks/${taskId}/records`);
  return r[key] ? `<pre class="file">${esc(JSON.stringify(r[key], null, 2))}</pre>`
                : `<p class="empty">No ${esc(key)} record for this task.</p>`;
}

async function openTask(taskId) {
  const pkg = await api(`/api/harbor/tasks/${taskId}`);
  $("#dTitle").textContent = taskId;
  const files = Object.keys(pkg.files);
  const ordered = [...ORDER.filter((f) => files.includes(f)), ...files.filter((f) => !ORDER.includes(f)).sort()];
  const tabs = $("#dTabs"); tabs.innerHTML = "";
  const show = async (name) => {
    tabs.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.f === name));
    if (name.startsWith("__ev:")) {
      const [, kind, arg] = name.split(":");
      $("#dBody").innerHTML = `<p class="empty">loading&hellip;</p>`;
      try {
        $("#dBody").innerHTML = kind === "trial" ? await trialView(taskId, arg) : await recordsView(taskId, arg);
      } catch (e) { $("#dBody").innerHTML = `<p class="bad">${esc(e.message)}</p>`; }
      return;
    }
    if (name === "__tree__") {
      $("#dBody").innerHTML = `<div class="tree">${taskId}/<br>${files.sort().map((f) => `&nbsp;&nbsp;${esc(f)} <span class="muted">${pkg.files[f].bytes} B${pkg.files[f].executable ? ", executable" : ""}</span>`).join("<br>")}</div>
        <p class="note">Scaffolded with <code>harbor task init</code>; the agent sees only <code>instruction.md</code> and the image built from <code>environment/</code>. <code>solution/</code> and <code>tests/</code> are uploaded by Harbor only to the oracle step and the separate verifier container.</p>`;
      return;
    }
    const f = pkg.files[name];
    $("#dBody").innerHTML = `<pre class="file">${esc(f.content)}${f.truncated ? "\n… (truncated)" : ""}</pre>`;
  };
  const add = (name, label) => { const b = el("button", "", esc(label)); b.dataset.f = name; b.onclick = () => show(name); tabs.appendChild(b); };
  add("__tree__", "package");
  ordered.forEach((f) => add(f, f));
  const runs = (S.run.harbor_runs || {})[taskId] || {};
  if (runs.nop) add("__ev:trial:nop", "harbor NOP run");
  if (runs.oracle) add("__ev:trial:oracle", "harbor ORACLE run");
  if (runs["isolation-probe"]) add("__ev:trial:isolation-probe", "isolation probe");
  add("__ev:records:mutation", "mutation testing");
  add("__ev:records:local_validation", "local validation");
  show("__tree__");
  $("#drawer").classList.add("open"); $("#scrim").classList.add("open");
}
$("#dClose").onclick = $("#scrim").onclick = () => { $("#drawer").classList.remove("open"); $("#scrim").classList.remove("open"); };

$("#btnReport").onclick = () => openReport().catch((e) => alert(e.message));
boot().catch((e) => { $("#targetBody").textContent = "Error: " + e.message; });
