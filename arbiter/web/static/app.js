/* ARBITER interface behaviour.
 *
 * Two jobs: stream a run's events as they happen, and render the measured
 * results table. No framework and no build step -- this page is served by the
 * same single Python function that runs the orchestrator, and a bundler in
 * between would be one more thing to drift.
 */
"use strict";

const $ = (id) => document.getElementById(id);

/* ------------------------------------------------------------- appearance */

const themeBtn = $("theme");
const root = document.documentElement;

function currentTheme() {
  const set = root.getAttribute("data-theme");
  if (set) return set;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

// Sun when the next click gives light, moon when it gives dark.
function paintThemeIcon() {
  const next = currentTheme() === "dark" ? "light" : "dark";
  const icon = $("theme-icon");
  icon.innerHTML =
    next === "dark"
      ? '<path d="M16.5 11.8A6.8 6.8 0 1 1 8.2 3.5a5.4 5.4 0 0 0 8.3 8.3z"/>'
      : '<circle cx="10" cy="10" r="3.6"/><path d="M10 1.8v2M10 16.2v2M1.8 10h2M16.2 10h2M4.2 4.2l1.4 1.4M14.4 14.4l1.4 1.4M15.8 4.2l-1.4 1.4M5.6 14.4l-1.4 1.4"/>';
  themeBtn.setAttribute(
    "aria-label",
    next === "dark" ? "Switch to dark appearance" : "Switch to light appearance"
  );
}

themeBtn.onclick = () => {
  const next = currentTheme() === "dark" ? "light" : "dark";
  root.setAttribute("data-theme", next);
  try {
    localStorage.setItem("arbiter-theme", next);
  } catch (e) {}
  paintThemeIcon();
};
paintThemeIcon();

/* ------------------------------------------------------------------- tabs */

function showView(name) {
  const run = name === "run";
  $("view-run").hidden = !run;
  $("view-results").hidden = run;
  $("tab-run").setAttribute("aria-selected", String(run));
  $("tab-results").setAttribute("aria-selected", String(!run));
  // The view belongs in the URL so a particular table can be linked to.
  const url = new URL(location.href);
  if (run) url.searchParams.delete("view");
  else url.searchParams.set("view", "results");
  history.replaceState({}, "", url.toString());
  if (!run) loadResults();
}
$("tab-run").onclick = () => showView("run");
$("tab-results").onclick = () => showView("results");

/* ------------------------------------------------------------------ token */

// The demo link carries ?k=<token>, which authorises live runs. It is kept for
// the session so the page can be reloaded without losing access, and stripped
// from the address bar so the token is not read off a projector.
const TOKEN = (() => {
  const u = new URL(location.href);
  const k = u.searchParams.get("k");
  try {
    if (k) {
      sessionStorage.setItem("arbiter_token", k);
      u.searchParams.delete("k");
      history.replaceState({}, "", u.toString());
    }
    return sessionStorage.getItem("arbiter_token") || "";
  } catch (e) {
    return k || "";
  }
})();
const authHeaders = () => (TOKEN ? { "X-Arbiter-Token": TOKEN } : {});

/* ----------------------------------------------------------------- banners */

const ICON_WARN =
  '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M10 7v4.5M10 14.2v.3"/><path d="M8.6 2.8 1.7 15a1.6 1.6 0 0 0 1.4 2.4h13.8A1.6 1.6 0 0 0 18.3 15L11.4 2.8a1.6 1.6 0 0 0-2.8 0z"/></svg>';
const ICON_INFO =
  '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="M10 9v5M10 6.3v.3"/></svg>';

function banner(kind, html) {
  const el = $("banner");
  if (!kind) {
    el.hidden = true;
    return;
  }
  el.className = "banner " + kind;
  el.innerHTML = (kind === "warn" ? ICON_WARN : ICON_INFO) + "<div>" + html + "</div>";
  el.hidden = false;
}

/* ------------------------------------------------------------------ health */

let traceNames = [];

fetch("/api/health", { headers: authHeaders() })
  .then((r) => r.json())
  .then((h) => {
    const chip = $("mode");
    traceNames = h.traces || [];
    if (h.live_mode_available) {
      chip.className = "chip live";
      $("mode-text").textContent = "live";
    } else {
      chip.className = "chip offline";
      $("mode-text").textContent = "offline";
      $("go").disabled = true;
      banner(
        "warn",
        h.auth_required && !h.authorised
          ? "<strong>Public view.</strong> A live run executes model-written code and spends API quota, so it needs the demonstration link. <em>Offline demo</em> and <em>Replay</em> work here and show the same loop."
          : "<strong>No API key configured.</strong> Copy <code>.env.example</code> to <code>.env</code> and set <code>ARBITER_DEMO_KEY</code> to run live. <em>Offline demo</em> needs no key but uses a scripted provider, so it is never a result."
      );
    }
    fillTraces();
  })
  .catch(() => {});

/* ---------------------------------------------------------------- metrics */

const METRIC_IDS = ["m-it", "m-calls", "m-tok", "m-el", "m-roles", "m-res", "m-score"];

function resetMetrics() {
  METRIC_IDS.forEach((id) => ($(id).textContent = "—"));
}

function metrics(m) {
  if (!m) return;
  if (m.iterations != null) $("m-it").textContent = m.iterations;
  if (m.llm_calls != null) {
    // Say so when answers came from the response cache. A rehearsed task
    // replays identically and costs nothing; it must never look like a fresh
    // call to anyone watching.
    const c = m.cached_calls || 0;
    $("m-calls").textContent = m.llm_calls + (c ? ` (${c} cached)` : "");
  }
  if (m.tokens != null) $("m-tok").textContent = m.tokens.toLocaleString();
  if (m.elapsed != null) $("m-el").textContent = m.elapsed + "s";
  if (m.roles) $("m-roles").textContent = m.roles.join(" + ");
  if (m.resamples != null) $("m-res").textContent = m.resamples;
  if (m.best_score != null) $("m-score").textContent = m.best_score;
}

/* --------------------------------------------------------------- timeline */

const tl = $("timeline");

function tag(text, cls) {
  return `<span class="tag${cls ? " " + cls : ""}">${text}</span>`;
}

function addEvent(kind, role, text, tags, cls, extraHtml) {
  $("empty").hidden = true;
  const el = document.createElement("div");
  el.className = "event " + kind + (cls ? " " + cls : "");
  const at = text.ts != null ? text.ts + "s" : "";
  el.innerHTML =
    `<div class="top"><span class="role">${role || kind}</span>` +
    (tags || []).join("") +
    `<span class="at">${at}</span></div>` +
    (text.body
      ? `<p class="detail">${String(text.body)
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")}</p>`
      : "") +
    (extraHtml || "");
  tl.appendChild(el);
  el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  return el;
}

/* The gate is the part of this system that is ours, so the interface shows its
 * arithmetic rather than just its conclusion: localisation x recency against
 * the threshold. Someone watching can check the decision themselves. */
function gateHtml(d) {
  const i = Number(d.informativeness).toFixed(2);
  const loc = Number(d.localisation).toFixed(2);
  const rec = Number(d.recency).toFixed(2);
  const tau = Number(d.tau).toFixed(2);
  const verdict = d.decision === "refine" ? "&ge;" : "&lt;";
  return (
    `<div class="gate-maths">` +
    `<span>localisation ${loc}</span><span>&times;</span>` +
    `<span>recency ${rec}</span><span>=</span>` +
    `<b>I ${i}</b><span>${verdict}</span><span>&tau; ${tau}</span>` +
    `</div>`
  );
}

/* -------------------------------------------------------------- streaming */

let running = false;

function setRunning(on) {
  running = on;
  $("go").disabled = on || $("go").dataset.locked === "1";
  $("offline").disabled = on;
  $("replay").disabled = on;
  $("go").innerHTML = on ? '<span class="spinner"></span>Running' : "Run";
}

function start(url, body) {
  tl.innerHTML = "";
  $("empty").hidden = false;
  resetMetrics();
  banner(null);
  setRunning(true);

  fetch(url, {
    method: body ? "POST" : "GET",
    headers: body
      ? { "Content-Type": "application/json", ...authHeaders() }
      : authHeaders(),
    body: body ? JSON.stringify(body) : undefined,
  })
    .then(async (resp) => {
      if (!resp.ok) {
        let detail = await resp.text();
        try {
          detail = JSON.parse(detail).detail || detail;
        } catch (e) {}
        addEvent("error", "error", { body: `HTTP ${resp.status}: ${detail}` });
        return;
      }
      const reader = resp.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop();
        for (const p of parts) {
          const ev = (p.match(/^event: (.*)$/m) || [])[1];
          const dt = (p.match(/^data: (.*)$/m) || [])[1];
          if (dt) handle(ev, JSON.parse(dt));
        }
      }
    })
    .catch((e) => addEvent("error", "error", { body: String(e) }))
    .finally(() => setRunning(false));
}

function handle(ev, d) {
  if (ev === "start") {
    if (d.replay) {
      banner(
        "info",
        "<strong>Replay of a stored run.</strong> This is a recorded trace being re-streamed with its original timing, not a live execution."
      );
    }
    const tags = [];
    if (d.condition) tags.push(tag("condition " + d.condition));
    if (d.mock) tags.push(tag("offline provider", "opinion"));
    addEvent("plan", "task", { body: d.task || "" }, tags);
    return;
  }
  if (ev === "end") return;
  metrics(d.metrics);

  const data = d.data || {};

  if (d.kind === "final" || ev === "final") {
    const ok = !!data.passed;
    const tags = [
      tag("score " + (data.score != null ? data.score : "—"), ok ? "pass" : "fail"),
      tag("stop: " + (data.stop_reason || "—")),
    ];
    const el = addEvent(
      "final",
      ok ? "accepted" : "stopped",
      { body: data.content || "" },
      tags,
      ok ? "" : "stopped"
    );
    if (data.tests) {
      const pre = document.createElement("pre");
      pre.textContent = "Tests the solution was checked against:\n\n" + data.tests;
      el.appendChild(pre);
    }
    return;
  }

  if (d.kind === "unsupported") {
    addEvent("unsupported", "not verifiable", { body: d.summary || "" });
    return;
  }

  if (d.kind === "gate") {
    addEvent(
      "gate",
      "signal gate",
      { ts: d.ts },
      [tag(data.decision || "?", "gate")],
      "",
      gateHtml(data)
    );
    return;
  }

  const tags = [];
  if (d.iteration) tags.push(tag("iter " + d.iteration));
  if (data.score != null) tags.push(tag("score " + data.score, data.passed ? "pass" : "fail"));
  if (data.is_objective === false) tags.push(tag("model opinion, not ground truth", "opinion"));
  if (data.false_accept) tags.push(tag("FALSE ACCEPT", "fail"));
  if (data.resampled) tags.push(tag("independent sample", "gate"));
  addEvent(
    d.kind || ev,
    d.role || d.kind,
    { body: d.summary || "", ts: d.ts },
    tags,
    data.passed === true ? "ok" : ""
  );
}

/* ----------------------------------------------------------------- inputs */

// The math validator can only compare against a known answer, so ask for one.
function syncFamily() {
  const fam = $("family").value;
  $("expected-wrap").hidden = fam !== "math";
  const hints = {
    code:
      "The <strong>code</strong> family is checked by executing unit tests against one function, so phrase it as &ldquo;write a function that&nbsp;&hellip;&rdquo;. Whole applications and servers cannot be verified this way and are declined rather than guessed at.",
    sql:
      "The <strong>sql</strong> family executes your query against a sample database and compares the rows returned with a reference answer. A typed task has no reference, so use this family with the stored benchmark tasks or the replay view.",
    math:
      "The <strong>math</strong> family can only compare a final answer, which is why it is the weakest verifier in the study: it can say &ldquo;wrong&rdquo; but never which step was wrong. Enter the expected answer beside the task.",
  };
  $("task-hint").innerHTML = hints[fam] || hints.code;
}
$("family").onchange = syncFamily;
syncFamily();

const payload = (mock) => ({
  task: $("task").value,
  family: $("family").value,
  condition: $("condition").value,
  expected: $("expected").value,
  mock: mock,
});

$("go").onclick = () => start("/api/run", payload(false));
$("offline").onclick = () => start("/api/run", payload(true));
$("replay").onclick = () => {
  const trace = traceNames[0] || "arbiter60.jsonl";
  start("/api/replay?trace=" + encodeURIComponent(trace));
};

/* ---------------------------------------------------------------- results */

function fillTraces() {
  const sel = $("trace");
  sel.innerHTML = "";
  const names = traceNames.length ? traceNames : ["arbiter60.jsonl"];
  names.forEach((n) => {
    const o = document.createElement("option");
    o.value = n;
    o.textContent = n;
    sel.appendChild(o);
  });
  sel.onchange = loadResults;
}

function pct(x) {
  return (100 * x).toFixed(1) + "%";
}

function table(caption, head, rows) {
  const ths = head
    .map((h) => `<th${h.num ? ' class="num"' : ""}>${h.label}</th>`)
    .join("");
  const trs = rows
    .map(
      (r) =>
        `<tr${r.highlight ? ' class="highlight"' : ""}>` +
        r.cells
          .map((c, i) => `<td${head[i].num ? ' class="num"' : ""}>${c}</td>`)
          .join("") +
        "</tr>"
    )
    .join("");
  return (
    `<div class="table-wrap"><table><caption>${caption}</caption>` +
    `<thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></div>`
  );
}

const CONDITION_NOTE = {
  A: "single agent, one shot",
  "A+": "single agent, budget-matched to D, majority vote",
  B: "generator ↔ validator loop",
  C: "generator → critic → repair",
  D: "adaptive planner picks roles and iterations",
  E: "signal-gated refinement",
};

function loadResults() {
  const trace = $("trace").value || "arbiter60.jsonl";
  $("results-sub").textContent = "Loading " + trace + "…";
  $("results-body").innerHTML = "";
  $("stat-row").innerHTML = "";

  fetch("/api/results?trace=" + encodeURIComponent(trace))
    .then((r) => r.json())
    .then((d) => {
      if (!d.n_runs) {
        $("results-sub").textContent =
          "No completed runs in " + trace + " yet. The experiment sweep writes to it as it goes.";
        return;
      }
      $("results-sub").innerHTML =
        `<strong>${d.n_runs}</strong> task-runs from <code>${trace}</code>. ` +
        `Pass rates carry 95% Wilson intervals; costs are mean tokens per task-run. ` +
        `Runs made with the offline provider are excluded and cannot be aggregated.`;

      const conds = d.by_condition || {};
      const names = Object.keys(conds);

      // headline tiles
      const best = names
        .filter((n) => conds[n].n)
        .sort((a, b) => conds[b].pass_rate - conds[a].pass_rate)[0];
      const tiles = [
        ["Task-runs", d.n_runs],
        ["Conditions", names.length],
        ["Tasks", d.n_tasks || "—"],
        ["Best pass rate", best ? pct(conds[best].pass_rate) + " (" + best + ")" : "—"],
      ];
      $("stat-row").innerHTML = tiles
        .map((t) => `<div class="stat"><dt>${t[0]}</dt><dd>${t[1]}</dd></div>`)
        .join("");

      let html = "<h3 class=\"section-title\">By condition</h3>";
      html += table(
        "Every condition runs on the identical tasks and seeds, so the columns are directly comparable. Tokens per solve is the cost of a solved task, which is the number a cost-efficiency claim has to rest on.",
        [
          { label: "Cond" },
          { label: "What it is" },
          { label: "n", num: true },
          { label: "Pass", num: true },
          { label: "95% CI", num: true },
          { label: "Score", num: true },
          { label: "Tokens", num: true },
          { label: "Tok/solve", num: true },
          { label: "Calls", num: true },
        ],
        names
          .filter((n) => conds[n].n)
          .map((n) => {
            const s = conds[n];
            return {
              highlight: n === "E",
              cells: [
                `<span class="cond">${n}</span>`,
                CONDITION_NOTE[n] || "ablation point",
                s.n,
                pct(s.pass_rate),
                `[${pct(s.pass_lo)}, ${pct(s.pass_hi)}]`,
                s.mean_score.toFixed(3),
                Math.round(s.mean_tokens),
                s.tokens_per_solve ? Math.round(s.tokens_per_solve) : "—",
                s.mean_calls.toFixed(1),
              ],
            };
          })
      );

      if (d.by_family && Object.keys(d.by_family).length) {
        html += "<h3 class=\"section-title\">By task family</h3>";
        const rows = [];
        ["code", "sql", "math"].forEach((fam) => {
          names.forEach((n) => {
            const s = (d.by_family[fam] || {})[n];
            if (!s || !s.n) return;
            rows.push({
              cells: [
                fam,
                `<span class="cond">${n}</span>`,
                s.n,
                pct(s.pass_rate),
                `[${pct(s.pass_lo)}, ${pct(s.pass_hi)}]`,
                Math.round(s.mean_tokens),
              ],
            });
          });
        });
        html += table(
          "The three families differ in how much their verifier can tell the solver when it fails: executed tests name the failing check, a SQL result set shows only that the rows are wrong, and an answer match says nothing but “wrong”. Whether the benefit of refinement tracks that is the second research question.",
          [
            { label: "Family" },
            { label: "Cond" },
            { label: "n", num: true },
            { label: "Pass", num: true },
            { label: "95% CI", num: true },
            { label: "Tokens", num: true },
          ],
          rows
        );
      }

      if (d.gate && d.gate.length) {
        html += "<h3 class=\"section-title\">What the signal gate decided</h3>";
        html += table(
          "Condition E reads the verifier's feedback and chooses between refining and drawing an independent sample. The split below is not configured per family — it follows from how localised each validator's feedback actually is.",
          [
            { label: "Family" },
            { label: "Decisions", num: true },
            { label: "Refine", num: true },
            { label: "Re-sample", num: true },
            { label: "Mean informativeness", num: true },
          ],
          d.gate.map((g) => ({
            cells: [
              g.family,
              g.total,
              `${g.refine} (${pct(g.refine / g.total)})`,
              `${g.resample} (${pct(g.resample / g.total)})`,
              g.mean_informativeness.toFixed(3),
            ],
          }))
        );
      }

      if (d.comparisons && d.comparisons.length) {
        html += "<h3 class=\"section-title\">Paired comparisons</h3>";
        html += table(
          "Every condition is run on the same tasks and seeds, so these are paired tests (exact McNemar on the discordant pairs) rather than a comparison of two independent columns. p-values are Holm-corrected across the whole pre-declared set of comparisons.",
          [
            { label: "Comparison" },
            { label: "Pairs", num: true },
            { label: "Only first", num: true },
            { label: "Only second", num: true },
            { label: "p", num: true },
            { label: "p (Holm)", num: true },
            { label: "What it tests" },
          ],
          d.comparisons.map((c) => ({
            cells: [
              `<span class="cond">${c.first} vs ${c.second}</span>`,
              c.n_pairs,
              c.only_first,
              c.only_second,
              c.p_value == null ? "—" : c.p_value.toFixed(4),
              c.p_holm == null ? "—" : c.p_holm.toFixed(4),
              c.question,
            ],
          }))
        );
      }

      $("results-body").innerHTML = html;
    })
    .catch((e) => {
      $("results-sub").textContent = "Could not load results: " + e;
    });
}

// deep link support: /?view=results opens the table directly
if (new URL(location.href).searchParams.get("view") === "results") {
  showView("results");
}
