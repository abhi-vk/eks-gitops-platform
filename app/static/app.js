// Incident Tracker frontend: plain JavaScript calling the /api/v1 endpoints.
// All user text is inserted with textContent (never innerHTML) to avoid XSS.

const API = "/api/v1";
let selectedId = null;

const $ = (id) => document.getElementById(id);

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  Object.assign(node, props);
  for (const child of children) {
    if (child != null) node.append(child);
  }
  return node;
}

async function api(path, options = {}) {
  const response = await fetch(API + path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`);
  return body;
}

function sendJson(method, path, data) {
  return api(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

function timeAgo(iso) {
  const minutes = Math.round((Date.now() - new Date(iso)) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

const badge = (cls, text) => el("span", { className: cls, textContent: text });

// ---------- List ----------

async function loadIncidents() {
  const params = new URLSearchParams();
  for (const f of ["status", "severity", "environment"]) {
    const value = $(`filter-${f}`).value;
    if (value) params.set(f, value);
  }
  const [filtered, all] = await Promise.all([
    api(`/incidents?${params}`),
    api("/incidents"),
  ]);
  renderStats(all);
  renderRows(filtered);
}

function renderStats(all) {
  const count = (fn) => all.filter(fn).length;
  const isOpen = (i) => i.status === "open" || i.status === "investigating";
  $("stat-open").textContent = count(isOpen);
  $("stat-p1").textContent = count((i) => isOpen(i) && i.severity === "P1");
  $("stat-investigating").textContent = count((i) => i.status === "investigating");
  $("stat-resolved").textContent = count((i) => i.status === "resolved");
  $("stat-cancelled").textContent = count((i) => i.status === "cancelled");
}

function renderRows(incidents) {
  const rows = incidents.map((i) => {
    const tr = el("tr", {},
      el("td", { textContent: i.id }),
      el("td", {}, badge(`sev ${i.severity}`, i.severity)),
      el("td", { className: "title", textContent: i.title }),
      el("td", {}, el("span", { className: "tag", textContent: i.service })),
      el("td", { textContent: i.environment }),
      el("td", {}, badge(`status ${i.status}`, i.status)),
      el("td", { textContent: timeAgo(i.created_at), title: i.created_at }),
    );
    if (i.id === selectedId) tr.classList.add("selected");
    tr.addEventListener("click", () => openDetail(i.id));
    return tr;
  });
  $("incident-rows").replaceChildren(...rows);
  $("empty-msg").hidden = incidents.length > 0;
}

// ---------- Detail ----------

async function openDetail(id) {
  selectedId = id;
  const incident = await api(`/incidents/${id}`);
  renderDetail(incident);
  $("detail").hidden = false;
  document.querySelector(".layout").classList.add("with-detail");
  document.querySelectorAll("#incident-rows tr").forEach((tr) => {
    tr.classList.toggle("selected", tr.firstChild.textContent === String(id));
  });
}

function closeDetail() {
  selectedId = null;
  $("detail").hidden = true;
  document.querySelector(".layout").classList.remove("with-detail");
  document.querySelectorAll("#incident-rows tr").forEach((tr) => tr.classList.remove("selected"));
}

function renderDetail(i) {
  const body = $("detail-body");
  const nodes = [
    el("h2", { textContent: `#${i.id} ${i.title}` }),
    el("div", { className: "meta" },
      badge(`sev ${i.severity}`, i.severity),
      badge(`status ${i.status}`, i.status),
      el("span", { className: "tag", textContent: `${i.service} · ${i.environment} · source: ${i.source}` }),
    ),
    el("div", { className: "tag", textContent: `Opened by ${i.created_by}, ${new Date(i.created_at).toLocaleString()}` }),
  ];
  if (i.description) nodes.push(el("p", { className: "description", textContent: i.description }));
  if (i.root_cause) nodes.push(el("div", { className: "root-cause", textContent: `Root cause: ${i.root_cause}` }));
  if (i.status === "cancelled" && i.cancel_reason) {
    nodes.push(el("div", { className: "cancel-reason", textContent: `Cancelled: ${i.cancel_reason}` }));
  }

  // Only incidents a person created can be edited; alert-created ones stay as the alert sent them.
  if (i.source === "manual") {
    const form = editForm(i);
    form.hidden = true;
    const toggle = el("button", { type: "button", className: "edit-btn", textContent: "Edit details" });
    toggle.addEventListener("click", () => {
      form.hidden = !form.hidden;
      toggle.textContent = form.hidden ? "Edit details" : "Cancel edit";
    });
    nodes.push(toggle, form);
  }

  nodes.push(el("h3", { textContent: "Change status" }), statusForm(i));

  nodes.push(el("h3", { textContent: "Timeline" }));
  nodes.push(el("ul", { className: "timeline" }, ...i.updates.map((u) =>
    el("li", {},
      el("div", { className: "when", textContent: `${new Date(u.created_at).toLocaleString()} · ${u.author}` }),
      el("div", { textContent: u.message }),
    ))));
  nodes.push(updateForm(i));

  nodes.push(el("h3", { textContent: "Attachments" }));
  if (i.attachments.length) {
    nodes.push(el("ul", { className: "attachments" }, ...i.attachments.map((a) =>
      el("li", {},
        el("a", { href: a.download_url, textContent: a.filename }),
        el("span", { className: "tag", textContent: ` ${(a.size_bytes / 1024).toFixed(1)} KB · ${a.uploaded_by}` }),
      ))));
  } else {
    nodes.push(el("div", { className: "tag", textContent: "No attachments yet." }));
  }
  nodes.push(attachmentForm(i));

  body.replaceChildren(...nodes);
}

function statusForm(i) {
  const status = el("select", {},
    ...["open", "investigating", "resolved", "cancelled"].map((s) => el("option", { value: s, textContent: s, selected: s === i.status })));
  const rootCause = el("textarea", { rows: 2, placeholder: "Root cause (required to resolve)", value: i.root_cause || "" });
  const cancelReason = el("textarea", { rows: 2, placeholder: "Why cancel? e.g. duplicate of #4, logged by mistake, false alarm", value: i.cancel_reason || "" });
  const author = el("input", { placeholder: "Your name", required: true, maxLength: 100 });
  const errorBox = el("p", { className: "form-error" });
  // Show the reason box that fits the chosen status: cancel reason for "cancelled", root cause otherwise.
  const showReasonBox = () => {
    cancelReason.hidden = status.value !== "cancelled";
    rootCause.hidden = status.value === "cancelled";
  };
  status.addEventListener("change", showReasonBox);
  showReasonBox();
  const form = el("form", { className: "mini-form" },
    el("div", { className: "row" }, status, author),
    rootCause,
    cancelReason,
    el("button", { type: "submit", className: "primary", textContent: "Save" }),
    errorBox,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const payload = { status: status.value, author: author.value };
    if (rootCause.value.trim() !== (i.root_cause || "")) payload.root_cause = rootCause.value;
    if (cancelReason.value.trim() !== (i.cancel_reason || "")) payload.cancel_reason = cancelReason.value;
    try {
      renderDetail(await sendJson("PATCH", `/incidents/${i.id}`, payload));
      loadIncidents();
    } catch (err) {
      errorBox.textContent = err.message;
    }
  });
  return form;
}

function editForm(i) {
  const title = el("input", { value: i.title, required: true, maxLength: 200 });
  const description = el("textarea", { rows: 3, value: i.description || "" });
  const service = el("input", { value: i.service, required: true, maxLength: 100 });
  const environment = el("select", {},
    ...["prod", "dev"].map((e) => el("option", { value: e, textContent: e, selected: e === i.environment })));
  const author = el("input", { placeholder: "Your name", required: true, maxLength: 100 });
  const errorBox = el("p", { className: "form-error" });
  const form = el("form", { className: "mini-form edit-form" },
    title,
    description,
    el("div", { className: "row" }, service, environment),
    el("div", { className: "row" }, author, el("button", { type: "submit", className: "primary", textContent: "Save details" })),
    errorBox,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      renderDetail(await sendJson("PATCH", `/incidents/${i.id}`, {
        title: title.value,
        description: description.value,
        service: service.value,
        environment: environment.value,
        author: author.value,
      }));
      loadIncidents();
    } catch (err) {
      errorBox.textContent = err.message;
    }
  });
  return form;
}

function updateForm(i) {
  const message = el("textarea", { rows: 2, placeholder: "Add an update, e.g. 'restarted pod, monitoring'", required: true });
  const author = el("input", { placeholder: "Your name", required: true, maxLength: 100 });
  const errorBox = el("p", { className: "form-error" });
  const form = el("form", { className: "mini-form" },
    message,
    el("div", { className: "row" }, author, el("button", { type: "submit", textContent: "Add update" })),
    errorBox,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      await sendJson("POST", `/incidents/${i.id}/updates`, { message: message.value, author: author.value });
      openDetail(i.id);
      loadIncidents();
    } catch (err) {
      errorBox.textContent = err.message;
    }
  });
  return form;
}

function attachmentForm(i) {
  const file = el("input", { type: "file", required: true });
  const author = el("input", { placeholder: "Your name", maxLength: 100 });
  const errorBox = el("p", { className: "form-error" });
  const form = el("form", { className: "mini-form" },
    file,
    el("div", { className: "row" }, author, el("button", { type: "submit", textContent: "Upload" })),
    errorBox,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData();
    data.append("file", file.files[0]);
    data.append("uploaded_by", author.value);
    try {
      await api(`/incidents/${i.id}/attachments`, { method: "POST", body: data });
      openDetail(i.id);
    } catch (err) {
      errorBox.textContent = err.message;
    }
  });
  return form;
}

// ---------- New incident ----------

function setupNewIncident() {
  const dialog = $("new-dialog");
  const form = $("new-form");
  $("new-incident-btn").addEventListener("click", () => {
    form.reset();
    $("new-error").textContent = "";
    dialog.showModal();
  });
  $("new-cancel").addEventListener("click", () => dialog.close());
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    try {
      const incident = await sendJson("POST", "/incidents", data);
      dialog.close();
      await loadIncidents();
      openDetail(incident.id);
    } catch (err) {
      $("new-error").textContent = err.message;
    }
  });
}

// ---------- Start ----------

async function showEnvironment() {
  try {
    const health = await fetch("/health").then((r) => r.json());
    $("env-badge").textContent = `${health.environment} · ${health.version}`;
    // /metrics is for Prometheus inside the cluster; don't advertise it in prod.
    $("metrics-link").hidden = health.environment === "prod";
  } catch {
    $("env-badge").textContent = "unknown";
  }
}

// ---------- Dark mode ----------
// The theme is set in index.html before the page draws; this button switches it
// and saves the choice in the browser (localStorage), so it survives a reload.

function setupThemeToggle() {
  const button = $("theme-toggle");
  const label = () => {
    button.textContent = document.documentElement.dataset.theme === "dark" ? "☀️ Light" : "🌙 Dark";
  };
  button.addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    label();
  });
  label();
}

for (const f of ["status", "severity", "environment"]) {
  $(`filter-${f}`).addEventListener("change", loadIncidents);
}
setupThemeToggle();
$("detail-close").addEventListener("click", closeDetail);
setupNewIncident();
showEnvironment();
loadIncidents().catch((err) => {
  $("empty-msg").hidden = false;
  $("empty-msg").textContent = `Could not load incidents: ${err.message}`;
});
