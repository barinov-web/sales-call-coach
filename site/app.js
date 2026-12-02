/* Sales Call Coach - static demo. Reads JSON from ./data, no build step, no keys. */
"use strict";

const $app = document.getElementById("app");
const cache = {};
const LEVEL_TEXT = { 2: "Met", 1: "Partly", 0: "Not met", na: "n/a" };
const OUTCOME = { sold: "Sold", follow_up: "Follow-up", lost: "Lost" };
const PRODUCT = { oc: "Car OC", oc_ac: "Car OC+AC", home: "Home" };
const OBJ = {
  price: "Too expensive", think_about_it: "Needs to think", competitor_cheaper: "Cheaper elsewhere",
  already_insured: "Already insured", no_phone_sales: "No phone sales", dont_need_it: "Doesn't need it",
};

async function get(path) {
  if (!cache[path]) {
    cache[path] = fetch("data/" + path).then((r) => {
      if (!r.ok) throw new Error(path + " " + r.status);
      return r.json();
    });
  }
  return cache[path];
}

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ts = (s) => { s = Math.max(0, Math.floor(s || 0)); return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); };
const usd = (x, d = 2) => "$" + Number(x).toFixed(d);
const pct = (x) => (x == null ? "–" : Math.round(x) + "%");
const chip = (lv) => `<span class="chip lv-${lv}">${LEVEL_TEXT[lv]}</span>`;
const fillClass = (p) => (p < 60 ? "bad" : p < 80 ? "warn" : "");

function setNav(name) {
  document.querySelectorAll("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.nav === name));
}

const reasonText = (r) => r === "missing in model output"
  ? "Not scored: the AI's answer skipped this item. It counts as not met, and the call goes to a person."
  : esc(r);

/* ------------------------------------------------------------------ router */
async function route() {
  const parts = (location.hash.replace(/^#\/?/, "") || "").split("/");
  const [page, id] = parts;
  try {
    if (!page) { setNav("overview"); await overview(); }
    else if (page === "calls") { setNav("calls"); await callsPage(); }
    else if (page === "call") { setNav("calls"); await callPage(id, parts[2]); }
    else if (page === "seller") { setNav("overview"); await sellerPage(id); }
    else if (page === "practice") { setNav("practice"); await (id ? practicePage(id) : practiceList()); }
    else if (page === "quality") { setNav("quality"); await qualityPage(); }
    else if (page === "about") { setNav("about"); about(); }
    else { $app.innerHTML = `<p>Page not found. <a href="#/">Back to overview</a></p>`; }
  } catch (e) {
    console.error(e);
    $app.innerHTML = `<div class="card"><h2>Could not load data</h2><p class="muted">${esc(e.message)}</p></div>`;
  }
  if (!id || page !== "call") window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);

/* ---------------------------------------------------------------- overview */
async function overview() {
  const [rep, meta, quality] = await Promise.all([get("report.json"), get("meta.json"), get("quality.json")]);
  const sonnet = quality.runs["test-sonnet-5-5"];
  const flagShare = Math.round((100 * rep.calls_with_red_flag) / rep.calls);
  $app.innerHTML = `
    <div class="head"><div>
      <h1>Sales team calls, week ${esc(rep.week)}</h1>
      <p class="sub">Every call of ${esc(meta.company)}'s phone sales team scored against the same 14-point scorecard, with quotes from the call as evidence. Red flags mark legal must-says that were missed.</p>
      <p class="sub faint" style="font-size:13px;margin-top:6px">Demo data: one synthetic week with mistakes planted on purpose, so the scores are lower than you would expect from a real team.</p>
      <p style="margin-top:10px"><a class="btn ghost" href="#/about">▶ Watch the walkthrough (under 2 min)</a></p>
    </div></div>
    <div class="grid kpis">
      <div class="card kpi"><div class="label">Calls reviewed</div><div class="value">${rep.calls}</div><div class="note">${Math.round(rep.minutes)} minutes of talk, 100% coverage</div></div>
      <div class="card kpi"><div class="label">Average score</div><div class="value">${rep.avg_score}%</div><div class="note">share of possible scorecard points</div></div>
      <div class="card kpi"><div class="label">Calls with a red flag</div><div class="value">${rep.calls_with_red_flag}</div><div class="note">${flagShare}% of calls missed a mandatory item</div></div>
      <div class="card kpi"><div class="label">Processing cost</div><div class="value">${usd(rep.cost.total_usd)}</div><div class="note">${usd(rep.cost.per_call_usd, 3)} per call (model + speech-to-text, two channels)</div></div>
    </div>
    <div class="grid two">
      <div class="card">
        <h2>Where the team loses points</h2>
        <p class="hint">Share of points per scorecard item, all calls where the item applies.</p>
        <div class="bars">${rep.items.map((it) => `
          <div class="bar-row" title="${esc(it.name)}: not met in ${it.not_met} calls">
            <span class="n">${it.id}</span>
            <span class="name">${esc(it.name)}${it.mandatory ? '<span class="tag must">MUST</span>' : ""}</span>
            <span class="track"><span class="fill ${fillClass(it.met_rate)}" style="width:${it.met_rate}%"></span></span>
            <span class="pct">${pct(it.met_rate)}</span>
          </div>`).join("")}
        </div>
      </div>
      <div class="card">
        <h2>Calls a person should check</h2>
        <p class="hint">All red flags, calls the AI was unsure about, and a random 5% of the rest. ${rep.manual_check.length} calls this week.</p>
        <p class="hint">The list is long because the AI flagged ${flagShare}% of the demo calls: the synthetic week was deliberately filled with mistakes. With a real team, its length follows how often red flags happen.</p>
        <ul class="list">${rep.manual_check.slice(0, 11).map((q) => `
          <li><a href="#/call/${q.call_id}">${q.call_id}</a><span class="why">${esc(q.why)}</span></li>`).join("")}
        </ul>
        <p style="margin-top:10px"><a href="#/calls">All calls →</a></p>
      </div>
    </div>
    <div class="card section">
      <h2>Sellers: what to practise next</h2>
      <p class="hint">Two weakest items per seller (at least 3 calls each) and the practice scenario that trains them.</p>
      <div class="table-wrap"><table>
        <thead><tr><th>Seller</th><th>Team</th><th class="num">Calls</th><th class="num">Avg</th><th class="num">Red-flag calls</th><th>Practise next</th></tr></thead>
        <tbody>${rep.sellers.map((s) => `
          <tr class="click" onclick="location.hash='#/seller/${s.seller.id}'">
            <td><a href="#/seller/${s.seller.id}">${esc(s.seller.name)}</a></td><td class="muted">${esc(s.seller.team)}</td>
            <td class="num">${s.calls}</td><td class="num">${s.avg_score}%</td><td class="num">${s.red_flag_calls}</td>
            <td>${s.focus.map((f) => `<span class="pill">#${f.item} ${esc(f.name)}</span>`).join("") || '<span class="faint">nothing below 75%</span>'}</td>
          </tr>`).join("")}
        </tbody></table></div>
    </div>
    <div class="card section">
      <h2>Can you trust these scores?</h2>
      <p class="hint">Measured on 140 held-out test calls with known correct answers. <a href="#/quality">Method and all numbers →</a></p>
      <div class="grid kpis" style="margin:0">
        <div class="kpi"><div class="label">Agreement on mandatory items</div><div class="value">${sonnet ? sonnet.summary.kappa_mean_mandatory.toFixed(2) : "–"}</div><div class="note">weighted kappa, 1.0 = perfect</div></div>
        <div class="kpi"><div class="label">Red flags caught</div><div class="value">${sonnet ? pct(sonnet.red_flags.recall) : "–"}</div><div class="note">precision ${sonnet ? pct(sonnet.red_flags.precision) : "–"}</div></div>
        <div class="kpi"><div class="label">CRM fields right</div><div class="value">${sonnet ? pct(sonnet.crm.field_accuracy) : "–"}</div><div class="note">product, outcome, price, dates, channel</div></div>
        <div class="kpi"><div class="label">Quotes found in the call</div><div class="value">${sonnet ? pct(sonnet.evidence.verified) : "–"}</div><div class="note">every quote is checked against the transcript</div></div>
      </div>
    </div>`;
}

/* ------------------------------------------------------------------ calls */
let callFilter = { seller: "", outcome: "", flag: false, voiced: false };
async function callsPage() {
  const [calls, rep] = await Promise.all([get("calls.json"), get("report.json")]);
  const sellers = Object.fromEntries(rep.sellers.map((s) => [s.seller.id, s.seller.name]));
  $app.innerHTML = `
    <div class="head"><div><h1>Calls</h1><p class="sub">Open a call to see the transcript, the score per item with quotes, the CRM update and the review history. Calls with a speaker icon have audio.</p></div></div>
    <div class="filters">
      <select id="f-seller"><option value="">All sellers</option>${Object.entries(sellers).map(([id, n]) => `<option value="${id}">${esc(n)}</option>`).join("")}</select>
      <select id="f-outcome"><option value="">All outcomes</option>${Object.entries(OUTCOME).map(([k, v]) => `<option value="${k}">${v}</option>`).join("")}</select>
      <label class="check"><input type="checkbox" id="f-flag"> Red flag only</label>
      <label class="check"><input type="checkbox" id="f-voiced"> With audio</label>
      <span class="count" id="f-count"></span>
    </div>
    <div class="card" style="padding:6px 10px"><div class="table-wrap"><table>
      <thead><tr><th>Call</th><th>When</th><th>Seller</th><th>Product</th><th>Outcome</th><th class="num">Length</th><th class="num">Score</th><th>Red flags</th></tr></thead>
      <tbody id="rows"></tbody></table></div></div>`;
  const draw = () => {
    const rows = calls.filter((c) => (!callFilter.seller || c.seller === callFilter.seller)
      && (!callFilter.outcome || c.outcome === callFilter.outcome)
      && (!callFilter.flag || c.flags.length) && (!callFilter.voiced || c.voiced));
    document.getElementById("f-count").textContent = rows.length + " calls";
    document.getElementById("rows").innerHTML = rows.map((c) => `
      <tr class="click" onclick="location.hash='#/call/${c.id}'">
        <td><a href="#/call/${c.id}">${c.id}</a>${c.voiced ? ' <span title="has audio">🔊</span>' : ""}</td>
        <td class="muted">${c.at.replace("T", " ")}</td><td>${esc(sellers[c.seller] || c.seller)}</td>
        <td>${PRODUCT[c.product] || "–"}</td><td>${OUTCOME[c.outcome] || "–"}</td>
        <td class="num">${ts(c.dur)}</td><td class="num">${c.total}%</td>
        <td>${c.flags.length ? `<span class="flag">${c.flags.map((f) => "#" + f).join(" ")}</span>` : '<span class="faint">–</span>'}</td>
      </tr>`).join("");
  };
  const bind = (id, key, prop = "value") => {
    const el = document.getElementById(id);
    el[prop] = callFilter[key];
    el.addEventListener("change", () => { callFilter[key] = el[prop]; draw(); });
  };
  bind("f-seller", "seller"); bind("f-outcome", "outcome"); bind("f-flag", "flag", "checked"); bind("f-voiced", "voiced", "checked");
  draw();
}

/* ------------------------------------------------------------------- call */
async function callPage(id, tab) {
  const [c, meta] = await Promise.all([get(`calls/${id}.json`), get("meta.json")]);
  const r = c.review;
  const card = meta.scorecard;
  const showEn = !!c.en;
  $app.innerHTML = `
    <div class="crumbs"><a href="#/calls">Calls</a> / ${c.id}</div>
    <div class="card"><div class="call-head">
      <div class="score-ring" style="--p:${r.total}"><span>${Math.round(r.total)}</span></div>
      <div style="flex:1;min-width:220px">
        <h1 style="font-size:22px">Call ${c.id} · <a href="#/seller/${c.seller.id}">${esc(c.seller.name)}</a></h1>
        <div class="meta-line"><span>${c.at.slice(0, 16).replace("T", " ")}</span><span>${c.direction === "outbound" ? "Outbound" : "Inbound"}</span>
          <span>${ts(c.duration)}</span><span>${PRODUCT[r.crm.product] || ""}</span><span>${OUTCOME[r.crm.outcome] || ""}</span></div>
      </div>
      <div>${r.red_flags.length ? `<span class="chip lv-0">Red flag: ${r.red_flags.map((i) => "#" + i).join(", ")}</span>` : '<span class="chip lv-2">No red flags</span>'}
        ${r.needs_review ? ' <span class="chip lv-1">For human check</span>' : ""}</div>
    </div>
    <p class="muted" style="margin-top:12px;font-size:14px">${esc(r.summary)}</p></div>
    <div class="split">
      <div class="card call-left">
        ${c.audio ? `<div class="audio"><audio id="player" controls preload="metadata" src="${c.audio}"></audio>
          <p class="faint" style="font-size:12px;margin-top:4px">Synthetic voices (macOS Polish voice). Click a time to jump.</p></div>` : ""}
        <div class="filters" style="margin:4px 0 8px"><h2 style="margin-right:auto">Transcript</h2>
          ${showEn ? '<label class="check"><input type="checkbox" id="en-toggle" checked> English translation</label>' : '<span class="faint" style="font-size:12.5px">Polish. English translation on calls with audio.</span>'}</div>
        <p class="faint" style="font-size:12.5px;margin-bottom:8px">Personal data is masked before the transcript is sent to the model.</p>
        <div class="transcript" id="tr">${c.turns.map((t) => `
          <div class="turn ${t.speaker}" id="t${t.i}">
            <button class="ts" data-t="${t.start}">${ts(t.start)}</button>
            <div><div class="who">${t.speaker === "agent" ? "Seller" : "Customer"}</div><div>${esc(t.text)}</div>
            ${showEn && c.en[t.i] ? `<div class="en">${esc(c.en[t.i])}</div>` : ""}</div>
          </div>`).join("")}</div>
      </div>
      <div class="card">
        <div class="tabs" id="tabs">
          <button data-tab="score">Scorecard</button><button data-tab="crm">CRM update</button><button data-tab="review">Review &amp; disputes</button>
        </div>
        <div id="panel"></div>
      </div>
    </div>`;

  const player = document.getElementById("player");
  const jump = (turn, start) => {
    document.querySelectorAll(".turn.hl").forEach((el) => el.classList.remove("hl"));
    const el = document.getElementById("t" + turn);
    if (el) { el.classList.add("hl"); el.scrollIntoView({ behavior: "smooth", block: "center" }); }
    if (player && start != null) seek(start);
  };
  const seek = (t) => {
    const go = () => { player.currentTime = t; player.play().catch(() => {}); };
    if (player.readyState >= 1) go();
    else { player.addEventListener("loadedmetadata", go, { once: true }); player.preload = "metadata"; player.load(); }
  };
  document.getElementById("tr").addEventListener("click", (e) => {
    const b = e.target.closest(".ts");
    if (b && player) seek(+b.dataset.t);
  });
  const enToggle = document.getElementById("en-toggle");
  if (enToggle) enToggle.addEventListener("change", () => document.querySelectorAll(".turn .en").forEach((el) => { el.style.display = enToggle.checked ? "" : "none"; }));

  const panels = {
    score: () => `
      <div class="legend"><span>${chip(2)}</span><span>${chip(1)}</span><span>${chip(0)}</span><span>${chip("na")}</span><span><span class="tag must" style="margin:0">MUST</span> legal must-say</span></div>
      ${r.items.map((it) => {
        const spec = card[it.id - 1];
        const corrected = r.human_corrected && r.human_corrected.includes(it.id);
        const lv = r.levels[String(it.id)];
        return `<div class="item"><div class="item-top"><div class="item-name"><span class="n">${it.id}.</span>${esc(spec.name)}${spec.mandatory ? '<span class="tag must">MUST</span>' : ""}</div>${chip(lv)}</div>
          <div class="reason">${reasonText(it.reason)}</div>
          ${corrected ? `<div class="corrected">Corrected by a person (AI said: ${LEVEL_TEXT[c.ai_levels[String(it.id)]]}). See Review tab.</div>` : ""}
          ${it.evidence.filter((e) => e.verified).map((e) => `<button class="quote" data-turn="${e.turn}" data-start="${e.start}"><span class="t">${ts(e.start)}</span>“${esc(e.quote)}”</button>`).join("")}
        </div>`;
      }).join("")}
      ${r.objections.length ? `<div class="item"><div class="item-name">Objections found</div>${r.objections.map((o) => `<button class="quote" data-turn="${o.turn}" data-start="${o.start}"><span class="t">${ts(o.start)}</span><b>${OBJ[o.type] || o.type}:</b> “${esc(o.quote)}”</button>`).join("")}</div>` : ""}
      <p class="faint" style="font-size:12px;margin-top:10px">Model ${esc(r.model)} · prompt ${esc(r.prompt_version)} · scorecard ${esc(r.scorecard_version)} · ${usd(r.usage.cost_usd, 3)} · ${r.usage.latency_s}s</p>`,
    crm: () => {
      const p = c.crm.proposed, w = c.crm.written, k = c.crm.kept_human;
      const rows = Object.keys(p).map((key) => {
        const state = key in k ? `<span class="chip lv-1">kept person's value</span>` : key in w ? `<span class="chip lv-2">written</span>` : `<span class="chip lv-na">already set</span>`;
        const val = key in k ? `${esc(k[key][0])}<div class="faint" style="font-size:12px">AI suggested: ${esc(k[key][1])}</div>` : esc(p[key]);
        return `<tr><td><code>${key}</code></td><td>${val}</td><td>${state}</td></tr>`;
      }).join("");
      return `<p class="notice">After the call, the deal <b>${esc(c.crm.deal_id)}</b> is updated in the CRM (HubSpot field names). Fields a person changed by hand are never overwritten, and syncing the same call twice changes nothing.</p>
        ${Object.keys(k).length ? '<p class="notice warn">A team lead edited this deal by hand before the sync. The AI kept the person\'s value.</p>' : ""}
        <div class="table-wrap"><table><thead><tr><th>Property</th><th>Value</th><th>Result</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    },
    review: () => {
      const log = c.audit.map((e) => `<li><div class="when">${e.at.slice(0, 16).replace("T", " ")} · ${esc(e.actor)}</div>${auditText(e, card)}</li>`).join("");
      return `<p class="notice">The seller can dispute any item; a team lead decides. Every change is written to an append-only log. AI scores are never edited in place: corrections sit on top of them.</p>
        <h3 style="margin-bottom:6px">History</h3>
        ${log ? `<ul class="log">${log}</ul>` : '<p class="faint">No disputes or corrections on this call.</p>'}
        <h3 style="margin:16px 0 6px">Dispute an item (demo)</h3>
        <div class="filters"><select id="d-item">${card.map((s) => `<option value="${s.id}">${s.id}. ${esc(s.name)}</option>`).join("")}</select></div>
        <textarea id="d-text" rows="2" placeholder="What did the AI get wrong? Point to the moment in the call."></textarea>
        <p style="margin-top:8px"><button class="btn" id="d-send">Send to team lead</button> <span id="d-ok" class="muted"></span></p>`;
    },
  };
  const tabs = document.getElementById("tabs");
  const show = (name) => {
    tabs.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    document.getElementById("panel").innerHTML = panels[name]();
    const send = document.getElementById("d-send");
    if (send) send.addEventListener("click", () => {
      const txt = document.getElementById("d-text").value.trim();
      document.getElementById("d-ok").textContent = txt ? "Sent. In the real system this opens a dispute in the team lead's queue (nothing is stored in this demo)." : "Add a short comment first.";
    });
  };
  tabs.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) show(b.dataset.tab); });
  document.getElementById("panel").addEventListener("click", (e) => {
    const q = e.target.closest(".quote"); if (q) jump(q.dataset.turn, q.dataset.start === "null" ? null : +q.dataset.start);
  });
  show(tab && panels[tab] ? tab : "score");
}

function auditText(e, card) {
  const name = (i) => (card[i - 1] ? `#${i} ${card[i - 1].name}` : "#" + i);
  if (e.action === "dispute_opened") return `Seller disputed <b>${esc(name(e.item))}</b> (AI: ${LEVEL_TEXT[e.ai_level]}): “${esc(e.comment)}”`;
  if (e.action === "dispute_rejected") return `Dispute rejected: “${esc(e.comment)}”`;
  if (e.action === "dispute_accepted") return `Dispute accepted, new level ${LEVEL_TEXT[e.new_level]}: “${esc(e.comment)}”`;
  if (e.action === "score_changed") return `Score of <b>${esc(name(e.item))}</b> changed from ${LEVEL_TEXT[e.before]} to ${LEVEL_TEXT[e.after]}: “${esc(e.reason)}”`;
  return esc(e.action);
}

/* ----------------------------------------------------------------- seller */
async function sellerPage(id) {
  const [rep, calls, meta] = await Promise.all([get("report.json"), get("calls.json"), get("meta.json")]);
  const s = rep.sellers.find((x) => x.seller.id === id);
  if (!s) { $app.innerHTML = "<p>Seller not found.</p>"; return; }
  const mine = calls.filter((c) => c.seller === id);
  const scen = Object.fromEntries(meta.practice.map((p) => [p.id, p]));
  $app.innerHTML = `
    <div class="crumbs"><a href="#/">Overview</a> / Seller</div>
    <div class="head"><div><h1>${esc(s.seller.name)}</h1><p class="sub">${esc(s.seller.team)} · ${s.calls} calls this week · average ${s.avg_score}% · ${s.red_flag_calls} calls with a red flag</p></div></div>
    <div class="grid two">
      <div class="card"><h2>Practise next</h2><p class="hint">The weakest items in this week's calls, with a real example and a phrase to try.</p>
        ${s.focus.length ? s.focus.map((f) => `<div class="focus">
          <div class="item-top"><h3>#${f.item} ${esc(f.name)}${f.mandatory ? '<span class="tag must">MUST</span>' : ""}</h3><span class="chip ${f.met_rate < 60 ? "lv-0" : "lv-1"}">${f.met_rate}% of points</span></div>
          <p class="muted" style="margin-top:6px">${esc(f.tip_en)}</p>
          ${f.example ? `<p style="margin-top:8px;font-size:13.5px">Example from <a href="#/call/${f.example.call_id}">${f.example.call_id}</a>: ${esc(f.example.reason)}</p>
            ${f.example.quote ? `<a class="quote" href="#/call/${f.example.call_id}">“${esc(f.example.quote)}”</a>` : ""}` : ""}
          <div class="say">Try: “${esc(f.say_pl)}”<div class="en">${esc(f.say_en || "")}</div></div>
          ${scen[f.scenario] ? `<p style="margin-top:10px"><a class="btn ghost" href="#/practice/${f.scenario}">Practise: ${esc(scen[f.scenario].title)}</a></p>` : ""}
        </div>`).join("") : '<p class="muted">No item below 75% this week.</p>'}
      </div>
      <div class="card"><h2>Strong points</h2><p class="hint">Items met in 90% or more of the points.</p>
        ${s.strengths.length ? s.strengths.map((x) => `<span class="pill acc">#${x.item} ${esc(x.name)} · ${x.met_rate}%</span>`).join("") : '<p class="faint">None above 90% yet.</p>'}
        <h2 style="margin-top:20px">Calls</h2>
        <ul class="list" style="margin-top:6px">${mine.map((c) => `<li><a href="#/call/${c.id}">${c.id}</a><span class="why">${c.total}% ${c.flags.length ? `<span class="flag">· red flag</span>` : ""}</span></li>`).join("")}</ul>
      </div>
    </div>`;
}

/* --------------------------------------------------------------- practice */
async function practiceList() {
  const meta = await get("meta.json");
  $app.innerHTML = `
    <div class="head"><div><h1>Practice with an AI customer</h1>
      <p class="sub">Sellers practise on simulated customers and get scored with the same scorecard as real calls. In this demo the conversation is scripted with choices at five moments; every possible path was scored in advance by the real model. Run locally with <code>scc practice</code> to talk freely to an AI customer.</p></div></div>
    ${meta.practice.length ? (() => { const a = meta.practice.reduce((x, p) => x + p.agree, 0), t = meta.practice.reduce((x, p) => x + p.decisions, 0), n = meta.practice.reduce((x, p) => x + p.paths, 0);
      return `<p class="notice">Check of the practice scorer: across all ${n} possible conversations, the AI gave the level the scenario was designed for in ${a} of ${t} decision moments (${Math.round(100 * a / t)}%).</p>`; })() : ""}
    <div class="grid kpis" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr))">${meta.practice.map((p) => `
      <a class="card" href="#/practice/${p.id}" style="color:inherit;text-decoration:none">
        <h2>${esc(p.title)}</h2><p class="muted" style="margin:8px 0 10px;font-size:14px">${esc(p.summary)}</p>
        <div>${p.focus.map((i) => `<span class="pill">#${i} ${esc(meta.scorecard[i - 1].name)}</span>`).join("")}</div>
      </a>`).join("")}</div>`;
}

async function practicePage(id) {
  const [data, meta] = await Promise.all([get(`practice/${id}.json`), get("meta.json")]);
  const sc = data.scenario;
  let path = "";
  $app.innerHTML = `
    <div class="crumbs"><a href="#/practice">Practice</a> / ${esc(sc.title_en)}</div>
    <div class="head"><div><h1>${esc(sc.title_en)}</h1><p class="sub">${esc(sc.persona.summary_en)} You are the seller, Ola Nowicka from TU Kalinowa. Pick what you would say at each moment.</p></div>
      <button class="btn ghost" id="restart">Start again</button></div>
    <div class="split" style="margin-top:0">
      <div class="card"><div class="chat" id="chat"></div></div>
      <div class="card" id="side"><h2>How it works</h2><p class="muted" style="margin-top:6px;font-size:14px">This scenario trains: ${sc.focus_items.map((i) => `<span class="pill">#${i} ${esc(meta.scorecard[i - 1].name)}</span>`).join("")}</p>
        <p class="muted" style="font-size:14px">At the end you get the score of the whole conversation from the same AI reviewer that scores real calls (${esc(data.model)}).</p></div>
    </div>`;
  const chat = document.getElementById("chat");
  const addMsg = (t) => { chat.insertAdjacentHTML("beforeend", `<div class="msg ${t.s === "A" ? "a" : "c"}">${esc(t.t)}${t.en ? `<div class="en">${esc(t.en)}</div>` : ""}</div>`); };
  const steps = sc.script.filter((el) => el.step);
  const play = (fromIndex) => {
    for (let i = fromIndex; i < sc.script.length; i++) {
      const el = sc.script[i];
      if (!el.step) { addMsg(el); continue; }
      chat.insertAdjacentHTML("beforeend", `<div class="choice" id="ch"><div class="q">${esc(el.prompt_en)}</div><div class="opts">${el.options.map((o) => `
        <button class="opt" data-id="${o.id}"><b>${esc(o.label_en)}</b><div class="pl">“${esc(o.turns.filter((t) => t.s === "A").map((t) => t.t).join(" "))}”</div>${o.turns.some((t) => t.en) ? `<div class="pl en">${esc(o.turns.filter((t) => t.s === "A").map((t) => t.en).join(" "))}</div>` : ""}</button>`).join("")}</div></div>`);
      document.getElementById("ch").addEventListener("click", (e) => {
        const b = e.target.closest(".opt"); if (!b) return;
        const opt = el.options.find((o) => o.id === b.dataset.id);
        document.getElementById("ch").remove();
        path += opt.id;
        opt.turns.forEach(addMsg);
        play(i + 1);
      });
      chat.lastElementChild.scrollIntoView({ behavior: "smooth", block: "nearest" });
      return;
    }
    showResult();
  };
  const showResult = () => {
    const res = data.paths[path];
    const side = document.getElementById("side");
    const focus = new Set(steps.flatMap((s) => s.items));
    side.innerHTML = `<div class="call-head"><div class="score-ring" style="--p:${res.total}"><span>${Math.round(res.total)}</span></div>
      <div><h2>Your score</h2><p class="muted" style="font-size:13.5px">${res.red_flags.length ? `<span class="flag">Red flag on ${res.red_flags.map((i) => "#" + i).join(", ")}</span>` : "No red flags"}</p></div></div>
      <div class="result-items" style="margin-top:12px">${res.items.filter((it) => focus.has(it.id)).map((it) => {
        const tip = meta.coaching[String(it.id)];
        return `<div class="item"><div class="item-top"><div class="item-name"><span class="n">${it.id}.</span>${esc(meta.scorecard[it.id - 1].name)}</div>${chip(it.level)}</div>
          <div class="reason">${reasonText(it.reason)}</div>${it.level !== 2 && it.level !== "na" ? `<div class="say">Try: “${esc(tip.say_pl)}”<div class="en">${esc(tip.say_en)}</div></div>` : ""}</div>`;
      }).join("")}</div>
      <p class="faint" style="font-size:12px;margin-top:10px">Scored by ${esc(data.model)}. Path ${path}: one of ${Object.keys(data.paths).length} possible conversations.</p>`;
    side.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  document.getElementById("restart").addEventListener("click", () => practicePage(id));
  play(0);
}

/* ---------------------------------------------------------------- quality */
async function qualityPage() {
  const [q, meta] = await Promise.all([get("quality.json"), get("meta.json")]);
  const runs = ["test-sonnet-5-5", "test-haiku-5-5", "rules"].filter((k) => q.runs[k]).map((k) => q.runs[k]);
  const row = (label, f, better = "high", fmt = (x) => x) => {
    const vals = runs.map(f);
    const best = better === "high" ? Math.max(...vals.filter((v) => v != null)) : Math.min(...vals.filter((v) => v != null));
    return `<tr><td>${label}</td>${vals.map((v) => `<td class="num ${v === best ? "best" : ""}">${v == null ? "–" : fmt(v)}</td>`).join("")}</tr>`;
  };
  const s = q.runs["test-sonnet-5-5"];
  const asr = q.asr;
  $app.innerHTML = `
    <div class="head"><div><h1>How good is the AI reviewer?</h1>
      <p class="sub">Measured, not claimed. The test set is ${s ? s.n_calls : 140} synthetic calls in Polish with planted mistakes, so the correct score of every item is known. The prompt and the scorecard were tuned on 40 other calls and then frozen before this test.</p></div></div>
    <div class="card"><h2>Test set: three ways to score the same calls</h2>
      <p class="hint">Weighted kappa: agreement beyond chance, 1.0 = perfect, above 0.8 is usually read as very strong.</p>
      <div class="table-wrap"><table class="compare">
        <thead><tr><th></th>${runs.map((r) => `<th class="num">${esc(r.label)}</th>`).join("")}</tr></thead>
        <tbody>
          ${row("Agreement, mandatory items (kappa)", (r) => r.summary.kappa_mean_mandatory, "high", (v) => v.toFixed(3))}
          ${row("Agreement, all items (kappa)", (r) => r.summary.kappa_mean_all, "high", (v) => v.toFixed(3))}
          ${row("Exact level, all items", (r) => r.summary.item_accuracy, "high", pct)}
          ${row("Red flags caught (recall)", (r) => r.red_flags.recall, "high", pct)}
          ${row("Red flags that were real (precision)", (r) => r.red_flags.precision, "high", pct)}
          ${row("Objections found (F1)", (r) => r.objections.f1, "high", pct)}
          ${row("CRM fields extracted right", (r) => r.crm.field_accuracy, "high", pct)}
          ${row("Better call ranked higher", (r) => r.ranking.concordance, "high", pct)}
          ${row("Model cost per call", (r) => (r.label.startsWith("Keyword") ? null : r.usage.cost_per_call_usd), "low", (v) => usd(v, 4))}
          ${row("Time per call (median)", (r) => (r.label.startsWith("Keyword") ? null : r.usage.latency_p50_s), "low", (v) => v + " s")}
        </tbody></table></div>
      <p class="method" style="margin-top:10px">Cost is what the Claude Code CLI reports for the tokens used: list prices with prompt caching (the runs used a Claude subscription). Without caching, Sonnet would cost about $0.036 per call. Keyword rules were written while looking at the phrase bank, so they are an optimistic baseline: real calls are far less regular.</p>
    </div>
    <div class="grid two section">
      <div class="card"><h2>Per item (Claude Sonnet 5.5, test set)</h2><p class="hint">Weighted kappa per scorecard item.</p>
        <div class="bars">${s.items.map((it) => `<div class="bar-row"><span class="n">${it.id}</span><span class="name">${esc(it.name)}${it.mandatory ? '<span class="tag must">MUST</span>' : ""}</span>
          <span class="track"><span class="fill ${fillClass(100 * it.kappa)}" style="width:${Math.max(0, 100 * it.kappa)}%"></span></span><span class="pct">${it.kappa == null ? "–" : it.kappa.toFixed(2)}</span></div>`).join("")}</div>
      </div>
      <div class="card"><h2>Calibration: how the prompt got here</h2><p class="hint">Three rounds on the 40 calibration calls. Each round, disagreements were read one by one.</p>
        <table><thead><tr><th>Round</th><th class="num">Kappa all</th><th class="num">Kappa must</th><th>What changed</th></tr></thead><tbody>
        ${q.calibration.map((c, i) => `<tr><td>${i + 1}</td><td class="num">${c.summary.kappa_mean_all.toFixed(2)}</td><td class="num">${c.summary.kappa_mean_mandatory.toFixed(2)}</td><td class="muted">${["First prompt. The AI's disagreements exposed 3 bugs in the test data generator (labels that contradicted the transcript). Generator fixed, rubric clarified for 4 items.", "Remaining disagreements were mostly weak reference phrases in the data. 'Pick the lower level when unsure' limited to must-say items.", "Data regenerated with stronger phrases. Prompt and scorecard frozen before the test."][i] || ""}</td></tr>`).join("")}
        </tbody></table>
      </div>
    </div>
    ${asr ? `<div class="card section"><h2>Speech to text (Polish)</h2>
      <p class="hint">${asr.rows.length / 2} test calls voiced with the built-in macOS Polish voice, two speakers on separate stereo channels (like a call-centre recorder), transcribed on-device with ${esc(asr.model.split("/").pop())} on a laptop (${esc(asr.machine)}).</p>
      <div class="grid kpis" style="margin:0">
        <div class="kpi"><div class="label">Word error rate, clean audio</div><div class="value">${asr.summary.studio.wer}%</div></div>
        <div class="kpi"><div class="label">Word error rate, phone line (8 kHz)</div><div class="value">${asr.summary.phone.wer}%</div></div>
        <div class="kpi"><div class="label">Speed</div><div class="value">${(1 / asr.summary.phone.rtf).toFixed(0)}× real time</div><div class="note">on-device, no per-minute fee</div></div>
        <div class="kpi"><div class="label">Speaker separation</div><div class="value">by channel</div><div class="note">no guessing who speaks</div></div>
      </div>
      ${q.pii_asr ? `<p class="method" style="margin-top:10px">Personal data in what speech-to-text heard: ${q.pii_asr.masked} of ${q.pii_asr.values} planted values hidden. The first rules caught only 4 of 12 (an ID number came out in words, emails lost the “@”); rules for spoken forms were added while looking at these calls, so this is not an independent test.</p>` : ""}
      ${q.asr_scoring ? (() => { const a = q.asr_scoring; return `<h3 style="margin:18px 0 6px">From audio to score</h3>
      <p class="method">The same ${a.calls} calls scored twice: from the script and from what speech-to-text heard on the phone-quality copy. ${a.same_level} of ${a.items} item levels came out the same; agreement with the answer key ${a.exact_vs_key_text}% from the script vs ${a.exact_vs_key_asr}% from audio. ${a.downgrades === a.differences.length ? `All ${a.downgrades} differences were <b>lower</b> scores, never higher: here recognition errors made the reviewer stricter, not more lenient.` : `${a.downgrades} of ${a.differences.length} differences were lower scores.`} Example: “AC” heard as “OC” turned a correct sentence into a false claim (“theft is covered by OC”) and raised a red flag. That is why every red flag goes to a person who can play the recording.</p>`; })() : ""}
      <p class="method" style="margin-top:10px">Synthetic speech is easier than real phone calls: expect a higher error rate on live calls. The <a href="https://huggingface.co/blog/michaljunczyk/introducing-polish-asr-leaderboard">Polish ASR Leaderboard</a> reports a median word error rate of about 32% on conversational speech across models.</p></div>` : ""}
    <div class="card section"><h2>Method in short</h2><ul class="method">
      <li>180 calls generated from a Polish phrase bank: for every call the generator first decides the level of each of the 14 items, then writes text of exactly that level. That gives a known correct answer.</li>
      <li>Calls 1-40 for calibration, 41-180 held out. Same seed, same calls: <code>scc generate</code>.</li>
      <li>Every score must quote the call. Quotes are checked against the transcript; a missing or invented quote sends the call to a person.</li>
      <li>Weighted kappa (quadratic) per item; red-flag precision and recall on mandatory items; objection F1; CRM field accuracy; pairwise ranking of better vs worse calls.</li>
      <li>Not measured here: real customers, real noise, how sellers react to the feedback, sales results. Those need a pilot.</li></ul></div>`;
}

/* ------------------------------------------------------------------ about */
function about() {
  $app.innerHTML = `
    <div class="head"><div><h1>About this demo</h1></div></div>
    <div class="card" style="max-width:820px;padding:0;overflow:hidden;margin-bottom:16px">
      <video controls preload="metadata" playsinline poster="video/poster.jpg" style="display:block;width:100%;height:auto;background:#000">
        <source src="video/walkthrough.mp4" type="video/mp4">
      </video>
    </div>
    <p class="hint" style="max-width:820px;margin:-8px 0 16px">A walkthrough of this demo (under 2 minutes), with subtitles. The voice-over is generated with ElevenLabs.</p>
    <div class="card" style="max-width:820px"><div class="method" style="color:var(--ink);font-size:15px;line-height:1.65">
      <p>A team lead in a phone sales team can listen to only a few of every 100 calls. Legal must-says (needs analysis, recording notice, product documents, no misleading claims) and lost deals stay unseen, and new sellers learn slowly.</p>
      <p style="margin-top:12px">This project scores every call against one 14-point scorecard, with a quote from the call for each item, updates the deal in the CRM without overwriting people, gives each seller a coaching card, gives the manager a weekly report with the calls a person should check, and lets sellers practise on an AI customer scored the same way (scripted in this demo, live in the terminal).</p>
      <p style="margin-top:12px"><b>Principles.</b> The AI scores what was said, never tone or emotion (the EU AI Act bans emotion recognition at work). People decide disputed scores. Sellers see the quotes behind every score. Personal data is masked before the transcript is sent to a model.</p>
      <p style="margin-top:12px"><b>The company is fictional</b> (TU Kalinowa) and all calls are synthetic. The scorecard follows Polish insurance distribution rules, but this is a learning project, not legal advice.</p>
      <p style="margin-top:12px">Built by Dmytro Barinov with AI coding agents (Claude Code): the agents wrote part of the code from his specs; he designed the logic and the scorecard, reviewed and corrected the code, and tested it. <a href="https://github.com/barinov-web/sales-call-coach">Source, method and tests on GitHub</a>.</p>
    </div></div>`;
}

route();
