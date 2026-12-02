const state = {
  view: "queue",
  loading: true,
  error: "",
  bootstrap: null,
  signals: [],
  demand: [],
  accounts: [],
  audit: [],
  outbox: [],
  home: null,
  selectedId: null,
  query: "",
  actor: "Console operator",
  snoozeHours: 24,
  busy: false,
};

const titles = {
  queue: ["Expansion queue", "Signals worth a seller’s hour"],
  inbox: ["Captured requests", "Every intake, including the ones we refused to page"],
  demand: ["Feature demand by ARR", "What product should build, weighted by the book of business"],
  accounts: ["Account catalog", "Fictional workspaces mapped to ARR, tier, and renewal"],
  audit: ["Audit log", "Append-only. Claim, route, dedup, and replay each leave a row."],
  slack: ["Slack surface", "App Home, the outbox, and the same card the owner would see"],
};

const $ = (id) => document.getElementById(id);

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function mrkdwn(value) {
  return esc(value).replace(/\*([^*]+)\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
}

function money(value) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(value || 0);
}

function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => node.classList.remove("show"), 3200);
}

async function getJson(url) {
  const response = await fetch(url);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail || `Could not load ${url}`;
    throw new Error(typeof detail === "string" ? detail : "Request failed");
  }
  return data;
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = data.detail || "Request failed";
    throw new Error(typeof detail === "string" ? detail : "Request failed");
  }
  return data;
}

async function load() {
  state.loading = true;
  state.error = "";
  render();
  try {
    const [bootstrap, signals, demand, accounts, audit, outbox, home] = await Promise.all([
      getJson("/api/bootstrap"),
      getJson("/api/signals"),
      getJson("/api/demand"),
      getJson("/api/accounts"),
      getJson("/api/audit"),
      getJson("/api/outbox"),
      getJson("/api/app-home"),
    ]);
    state.bootstrap = bootstrap;
    state.signals = signals;
    state.demand = demand.rows || [];
    state.accounts = accounts;
    state.audit = audit;
    state.outbox = outbox;
    state.home = home.view;
    if (!state.selectedId || !signals.some((row) => row.id === state.selectedId)) {
      const queue = queueRows();
      state.selectedId = (queue[0] || signals[0] || {}).id || null;
    }
    state.loading = false;
  } catch (error) {
    state.loading = false;
    state.error = error.message || "The console could not reach Quay.";
  }
  render();
}

function queueRows() {
  return state.signals
    .filter((row) => row.disposition === "routed" || row.disposition === "queued")
    .slice()
    .sort((a, b) => {
      const ae = a.status === "escalated" ? 0 : 1;
      const be = b.status === "escalated" ? 0 : 1;
      return ae - be || b.score - a.score || (b.arr_at_capture || 0) - (a.arr_at_capture || 0);
    });
}

function visibleRows() {
  const source = state.view === "inbox" ? state.signals : queueRows();
  const query = state.query.trim().toLowerCase();
  if (!query) return source;
  return source.filter((row) =>
    `${row.title} ${row.account_name} ${row.detail} ${row.status}`.toLowerCase().includes(query)
  );
}

function selected() {
  return state.signals.find((row) => row.id === state.selectedId) || null;
}

function render() {
  document.querySelectorAll(".rail button").forEach((button) => {
    button.setAttribute("aria-current", button.dataset.view === state.view ? "page" : "false");
  });
  const [kicker, heading] = titles[state.view];
  $("kicker").textContent = kicker;
  $("heading").textContent = heading;
  const mode = state.bootstrap
    ? `CRM ${state.bootstrap.crm_mode} · Slack ${state.bootstrap.slack_mode} · ${state.bootstrap.as_of}`
    : "Loading";
  $("mode").textContent = mode;
  renderStats();
  const workspace = $("workspace");
  if (state.loading) {
    workspace.innerHTML = `<div class="loading">Loading the queue…</div>`;
    return;
  }
  if (state.error) {
    workspace.innerHTML = `<div class="error"><strong>Quay could not load.</strong><p>${esc(state.error)}</p></div>`;
    return;
  }
  if (!state.signals.length && state.view !== "accounts") {
    workspace.innerHTML = `
      <div class="empty">
        <h3>No signals yet</h3>
        <p>Load the synthetic catalog to replay Slack Connect messages, modals, and internal requests.</p>
        <button class="btn" type="button" data-action="load-demo">Load synthetic dataset</button>
      </div>`;
    return;
  }
  if (state.view === "demand") workspace.innerHTML = renderDemand();
  else if (state.view === "accounts") workspace.innerHTML = renderAccounts();
  else if (state.view === "audit") workspace.innerHTML = renderAudit();
  else if (state.view === "slack") workspace.innerHTML = renderSlack();
  else workspace.innerHTML = renderWork(state.view === "inbox");
}

function renderStats() {
  const metrics = (state.bootstrap && state.bootstrap.metrics) || {};
  const cards = [
    ["ARR routed", money(metrics.arr_routed_usd)],
    ["Routed", metrics.routed ?? "—"],
    ["Queued", metrics.queued ?? "—"],
    ["Opportunities", metrics.opportunities_created ?? "—"],
    ["Escalated", metrics.escalated ?? "—"],
    ["Intake p50", metrics.processing_p50_ms != null ? `${metrics.processing_p50_ms} ms` : "—"],
  ];
  $("stats").innerHTML = cards
    .map(([label, value]) => `<div class="stat"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`)
    .join("");
}

function renderWork(inbox) {
  const rows = visibleRows();
  const current = selected();
  const list = rows.length
    ? rows.map((row) => signalButton(row)).join("")
    : `<div class="empty">Nothing matches that search.</div>`;
  return `
    <div class="work">
      <section class="panel">
        <div class="toolbar">
          <h3>${inbox ? "All captured requests" : "Owner queue"}</h3>
          <button class="btn secondary" type="button" data-action="sample">Replay Slack Connect</button>
        </div>
        <input class="search" id="search" placeholder="Search account or ask" value="${esc(state.query)}">
        <div class="list">${list}</div>
        ${inbox ? captureForm() : ""}
      </section>
      <section>${current ? detail(current) : `<div class="empty">Select a signal.</div>`}</section>
    </div>`;
}

function signalButton(row) {
  const band = row.disposition === "routed" || row.disposition === "queued" ? row.score_band : row.disposition;
  return `
    <button class="signal" type="button" data-select="${esc(row.id)}" aria-pressed="${row.id === state.selectedId}">
      <div class="score ${esc(band)}">${esc(row.score)}</div>
      <div>
        <strong>${esc(row.account_name || row.domain || "Unmapped")}</strong>
        <small>${esc(row.title)}</small>
        <span class="pill ${esc(row.status)}">${esc(row.status_label)}</span>
      </div>
    </button>`;
}

function detail(row) {
  const reasons = (row.reasons || [])
    .filter((item) => item.points || item.code === "account_unmapped" || item.code === "score_capped")
    .map((item) => `<span>${esc(item.label)}${item.points ? ` · ${item.points}` : ""}</span>`)
    .join("");
  return `
    <article class="detail">
      <p class="kicker">${esc(row.source)} · ${esc(row.classifier_method)}</p>
      <h3>${esc(row.title)}</h3>
      <p>${esc(row.detail)}</p>
      <div class="meta reasons">${reasons}</div>
      <p>
        ${esc(row.route_owner || "No owner")}
        ${row.route_csm ? ` · CSM ${esc(row.route_csm)}` : ""}
        ${row.page_owner ? " · owner paged" : ""}
        ${row.duplicate_of ? ` · duplicate of ${esc(row.duplicate_of)}` : ""}
      </p>
      <p>Illustrative expansion ${esc(money(row.illustrative_amount_usd))} · renewal ${esc(row.renewal_at_capture || "n/a")}</p>
      ${row.card ? renderCard(row) : `<p class="ctx">No Slack card. This request was not paged.</p>`}
      <div class="operator">
        <label>Act as
          <select id="actor">
            ${["Console operator", "Priya Shah", "Maya Chen", "Jonah Adler"].map((name) =>
              `<option ${name === state.actor ? "selected" : ""}>${esc(name)}</option>`
            ).join("")}
          </select>
        </label>
        <label>Snooze
          <select id="hours">
            ${[4, 24, 72].map((hours) => `<option value="${hours}" ${Number(state.snoozeHours) === hours ? "selected" : ""}>${hours} hours</option>`).join("")}
          </select>
        </label>
      </div>
    </article>`;
}

function renderCard(row) {
  const blocks = (row.card && row.card.blocks) || [];
  const body = blocks.map((block) => renderBlock(block, row)).join("");
  return `
    <div class="slack-card">
      <div class="slack-head">
        <div class="slack-mark">Q</div>
        <div><strong>Quay</strong><em>APP</em><div class="ctx">${esc(row.route_channel || "#expansion-signals")}</div></div>
      </div>
      ${body}
    </div>`;
}

function renderBlock(block, row) {
  if (block.type === "header") return `<h3>${esc(block.text.text)}</h3>`;
  if (block.type === "divider") return "<hr>";
  if (block.type === "section" && block.fields) {
    return `<div class="fields">${block.fields.map((field) => `<div>${mrkdwn(field.text)}</div>`).join("")}</div>`;
  }
  if (block.type === "section") return `<p>${mrkdwn(block.text.text)}</p>`;
  if (block.type === "context") {
    return `<p class="ctx">${(block.elements || []).map((item) => mrkdwn(item.text)).join("<br>")}</p>`;
  }
  if (block.type === "actions") {
    return `<div class="slack-actions">${(block.elements || []).map((item) => slackButton(item, row)).join("")}</div>`;
  }
  return "";
}

function slackButton(element, row) {
  const id = element.action_id;
  const wired = id === "claim_signal" || id === "create_opportunity" || id === "snooze_signal";
  if (!wired) {
    return `<button type="button" class="slack-btn" disabled>${esc(element.text.text)}</button>`;
  }
  let disabled = state.busy;
  if (id === "claim_signal" && row.claimed_by) disabled = true;
  if (id === "create_opportunity" && row.crm_opportunity_id) disabled = true;
  if (id === "snooze_signal" && (row.status === "snoozed" || row.status === "opportunity_created")) disabled = true;
  if (row.disposition === "noise" || row.disposition === "deduped") disabled = true;
  const style = element.style === "primary" ? "primary" : "";
  return `<button type="button" class="slack-btn ${style}" data-card-action="${esc(id)}" data-signal="${esc(row.id)}" ${disabled ? "disabled" : ""}>${esc(element.text.text)}</button>`;
}

function captureForm() {
  const options = state.accounts
    .map((account) => `<option value="${esc(account.domain)}">${esc(account.name)}</option>`)
    .join("");
  return `
    <form class="capture" id="capture">
      <h3 class="wide">Operator intake, same fields as the Slack modal</h3>
      <label>Account domain
        <select name="domain">${options}</select>
      </label>
      <label>Category
        <select name="category">
          <option value="integration">Integration</option>
          <option value="feature">Feature</option>
          <option value="marketplace">Marketplace</option>
          <option value="upgrade">Upgrade</option>
        </select>
      </label>
      <label>Urgency
        <select name="urgency">
          <option value="low">Low</option>
          <option value="medium" selected>Medium</option>
          <option value="high">High</option>
          <option value="blocker">Blocker</option>
        </select>
      </label>
      <label>Seats affected
        <input name="seats" inputmode="numeric" placeholder="80">
      </label>
      <label class="wide">Capability
        <input name="capability" placeholder="Okta SSO">
      </label>
      <label class="wide">What do they need?
        <textarea name="detail" rows="3" required placeholder="SSO is blocking the rollout."></textarea>
      </label>
      <label><input type="checkbox" name="blocker"> Blocks a rollout or expansion</label>
      <button class="btn" type="submit">Capture request</button>
    </form>`;
}

function renderDemand() {
  const max = state.demand.reduce((best, row) => Math.max(best, row.arr_usd), 0);
  const rows = state.demand.length
    ? state.demand.map((row, index) => `
        <div class="bar-row">
          <div><strong>${esc(row.label)}</strong><small>${esc(row.requests)} requests · ${esc(row.accounts)} accounts</small></div>
          <div class="track"><span style="width:${max ? Math.max(4, (row.arr_usd / max) * 100) : 0}%"></span></div>
          <div class="bar-meta">${esc(money(row.arr_usd))}</div>
        </div>`).join("")
    : `<div class="empty">No product demand has been logged.</div>`;
  return `
    <p>Each bar is the combined ARR of accounts that asked. Repeat asks from the same account do not inflate the dollars. The top bar is the largest book of business, not the loudest request count.</p>
    <div class="bars">${rows}</div>`;
}

function renderAccounts() {
  const body = state.accounts.map((account) => `
    <tr>
      <td>${esc(account.name)} <span class="pill">synthetic</span></td>
      <td>${esc(money(account.arr_usd))}</td>
      <td>${esc(account.tier)}</td>
      <td>${esc(account.renewal_date)}</td>
      <td>${esc(account.ae_name)}</td>
      <td>${esc(account.csm_name)}</td>
      <td>${esc(account.domain)}</td>
    </tr>`).join("");
  return `
    <table>
      <thead><tr><th>Account</th><th>ARR</th><th>Tier</th><th>Renewal</th><th>AE</th><th>CSM</th><th>Domain</th></tr></thead>
      <tbody>${body}</tbody>
    </table>`;
}

function renderAudit() {
  const rows = state.audit.map((row) => `
    <div class="audit-item">
      <strong>${esc(row.action)}</strong> · ${esc(row.actor)}
      <small>${esc(row.created_at || "")} · ${esc(row.signal_id || "system")}</small>
      <div><code>${esc(JSON.stringify(row.payload))}</code></div>
    </div>`).join("");
  return `<div class="detail">${rows || "The audit log is empty."}</div>`;
}

function renderSlack() {
  const home = state.home ? renderCard({ card: state.home, route_channel: "App Home", disposition: "logged", status: "logged" }) : "";
  const outbox = state.outbox.slice(0, 12).map((row) => `
    <div class="audit-item">
      <strong>${esc(row.method)}</strong> → ${esc(row.destination || "")}
      <span class="pill">${esc(row.mode)}</span>
      <small>${esc(row.text || "")}</small>
    </div>`).join("");
  return `
    <div class="work">
      <section class="detail">
        <h3>App Home</h3>
        <p>Published when Slack sends <code>app_home_opened</code>. This preview is built from the live queue.</p>
        ${home}
      </section>
      <section class="detail">
        <h3>Outbox</h3>
        <p>With no bot token these calls stay local. A token sends them to Slack and still records the row.</p>
        ${outbox || "<p>No Slack calls yet.</p>"}
      </section>
    </div>`;
}

async function act(signalId, action) {
  const path = action === "claim_signal" ? "claim" : action === "create_opportunity" ? "opportunity" : "snooze";
  const body = path === "snooze"
    ? { actor: state.actor, hours: Number(state.snoozeHours) }
    : { actor: state.actor };
  state.busy = true;
  render();
  try {
    const result = await postJson(`/api/signals/${signalId}/${path}`, body);
    toast(result.message || "Updated");
    state.selectedId = signalId;
    await load();
  } catch (error) {
    state.busy = false;
    toast(error.message);
    render();
  } finally {
    state.busy = false;
  }
}

document.body.addEventListener("click", async (event) => {
  const view = event.target.closest("[data-view]");
  if (view) {
    state.view = view.dataset.view;
    render();
    return;
  }
  const select = event.target.closest("[data-select]");
  if (select) {
    state.selectedId = select.dataset.select;
    render();
    return;
  }
  const card = event.target.closest("[data-card-action]");
  if (card && !card.disabled) {
    await act(card.dataset.signal, card.dataset.cardAction);
    return;
  }
  if (event.target.closest("[data-action='sample']")) {
    try {
      const result = await postJson("/api/samples/slack-connect", {});
      toast(result.message || "Sample captured");
      state.selectedId = result.signal && result.signal.id;
      state.view = "queue";
      await load();
    } catch (error) {
      toast(error.message);
    }
    return;
  }
  if (event.target.closest("[data-action='load-demo']")) {
    try {
      await postJson("/api/demo/load", {});
      toast("Synthetic catalog loaded");
      await load();
    } catch (error) {
      toast(error.message);
    }
  }
});

document.body.addEventListener("change", (event) => {
  if (event.target.id === "actor") state.actor = event.target.value;
  if (event.target.id === "hours") state.snoozeHours = event.target.value;
});

document.body.addEventListener("input", (event) => {
  if (event.target.id === "search") {
    state.query = event.target.value;
    render();
    const search = $("search");
    if (search) {
      search.focus();
      search.setSelectionRange(state.query.length, state.query.length);
    }
  }
});

document.body.addEventListener("submit", async (event) => {
  if (event.target.id !== "capture") return;
  event.preventDefault();
  const form = new FormData(event.target);
  const seats = String(form.get("seats") || "").trim();
  try {
    const result = await postJson("/api/intake", {
      text: form.get("detail"),
      source: "operator",
      domain_hint: form.get("domain"),
      category: form.get("category"),
      urgency: form.get("urgency"),
      blocker: form.get("blocker") === "on",
      seats_affected: seats ? Number(seats) : null,
      capability_text: form.get("capability"),
      user_name: state.actor,
      external_event_id: `operator_${crypto.randomUUID()}`,
    });
    toast(result.message || "Captured");
    state.selectedId = result.signal && result.signal.id;
    await load();
  } catch (error) {
    toast(error.message);
  }
});

load();
