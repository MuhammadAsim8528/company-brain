const SAMPLE_SOP = {
  title: "Refund Request Escalation SOP",
  source_type: "slack-thread",
  content: `1. Check the customer's invoice ID and purchase date in billing logs.
2. Verify whether the request is within the 30-day refund window.
3. If the refund amount is under $250, approve it and issue a confirmation email.
4. Always require manager approval before issuing any refund over $250.
5. Never share internal billing notes or other customer data in the reply.
6. Log the ticket ID, amount, and final decision in the weekly ops digest.`,
};

let state = {
  skills: [],
  selectedId: null,
  statusFilter: "",
  query: "",
};

const skillListEl = document.getElementById("skill-list");
const detailPaneEl = document.getElementById("detail-pane");
const ingestModalEl = document.getElementById("ingest-modal");
const toastEl = document.getElementById("toast");

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.remove("hidden");
  setTimeout(() => toastEl.classList.add("hidden"), 3200);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function fetchHealth() {
  const res = await fetch("/api/health");
  const data = await res.json();
  const badge = document.getElementById("compiler-badge");
  badge.style.cursor = "pointer";
  badge.title = "Click to change provider or model";
  badge.textContent = data.llm_enabled
    ? `${data.llm_provider.toUpperCase()} · ${data.llm_model}`
    : "Local Compiler";
  badge.onclick = openSettings;

  try {
    const inboxRes = await fetch("/api/inbox/status");
    const inboxData = await inboxRes.json();
    const scanBtn = document.getElementById("scan-inbox-btn");
    scanBtn.textContent = inboxData.count ? `Scan Inbox (${inboxData.count})` : "Scan Inbox";
  } catch {
    // Ignore transient status error
  }
}

async function loadSkills() {
  const allRes = await fetch("/api/skills");
  const allData = await allRes.json();
  const allSkills = allData.skills || [];

  const counts = {
    "": allSkills.length,
    pending: allSkills.filter((s) => s.status === "pending").length,
    approved: allSkills.filter((s) => s.status === "approved").length,
    rejected: allSkills.filter((s) => s.status === "rejected").length,
  };
  document.querySelectorAll(".tab").forEach((tab) => {
    const key = tab.dataset.status;
    const label = key ? key.charAt(0).toUpperCase() + key.slice(1) : "All";
    tab.textContent = `${label} (${counts[key] ?? 0})`;
  });

  const params = new URLSearchParams();
  if (state.statusFilter) params.set("status", state.statusFilter);
  if (state.query) params.set("q", state.query);
  const res = await fetch(`/api/skills?${params.toString()}`);
  const data = await res.json();
  state.skills = data.skills || [];
  if (!state.skills.find((s) => s.id === state.selectedId)) {
    state.selectedId = state.skills.length ? state.skills[0].id : null;
  }
  renderList();
  renderDetail();
}

function renderList() {
  if (!state.skills.length) {
    skillListEl.innerHTML = `<p style="color:#9aa3b2;font-size:12px;padding:12px;">No skills found in this view.</p>`;
    return;
  }
  skillListEl.innerHTML = state.skills
    .map(
      (s) => `
      <div class="skill-item ${s.id === state.selectedId ? "selected" : ""}" data-id="${s.id}">
        <div class="skill-item-top">
          <span class="skill-item-title">${escapeHtml(s.name)}</span>
          <span class="badge ${s.status}">${s.status}</span>
        </div>
        <p class="skill-item-desc">${escapeHtml(s.description)}</p>
      </div>`
    )
    .join("");

  skillListEl.querySelectorAll(".skill-item").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedId = Number(el.dataset.id);
      renderList();
      renderDetail();
    });
  });
}

function renderDetail() {
  const skill = state.skills.find((s) => s.id === state.selectedId);
  if (!skill) {
    detailPaneEl.innerHTML = `
      <div class="empty-state">
        <h2>No skill selected</h2>
        <p>Click <strong>+ Ingest Knowledge</strong> to paste meeting notes, Slack threads, or SOPs and compile your first Hermes skill.</p>
        <button id="empty-sample-btn" class="btn btn-secondary">Load Sample SOP</button>
      </div>`;
    document.getElementById("empty-sample-btn")?.addEventListener("click", openIngestWithSample);
    return;
  }

  detailPaneEl.innerHTML = `
    <div class="detail-header">
      <div>
        <span class="badge ${skill.status}">${skill.status.toUpperCase()}</span>
        <h2 style="margin:8px 0 4px;">${escapeHtml(skill.name)}</h2>
        <span style="font-size:12px;color:#9aa3b2;">Slug: <code>${escapeHtml(skill.slug)}</code> · Source: ${escapeHtml(skill.source_type || "notes")}</span>
      </div>
      <div class="detail-actions">
        <button id="save-btn" class="btn btn-secondary">Save</button>
        <button id="recompile-btn" class="btn btn-secondary">Re-compile</button>
        <button id="reject-btn" class="btn btn-reject">Reject</button>
        <button id="delete-btn" class="btn btn-ghost">Delete</button>
        <button id="approve-btn" class="btn btn-approve">Approve &amp; Export</button>
      </div>
    </div>

    <div class="form-grid">
      ${
        skill.exported_path
          ? `<div class="export-box"><strong>Exported to Hermes:</strong> ${escapeHtml(skill.exported_path)}</div>`
          : ""
      }
      <label>
        Skill Name
        <input id="edit-name" type="text" value="${escapeHtml(skill.name)}" />
      </label>
      <label>
        Description (used by Hermes for routing)
        <input id="edit-desc" type="text" value="${escapeHtml(skill.description)}" />
      </label>
      <label>
        SKILL.md Instructions
        <textarea id="edit-body" class="code" rows="15">${escapeHtml(skill.body)}</textarea>
      </label>
      <div>
        <p style="font-size:12px;color:#9aa3b2;margin:0 0 6px;">Original Source Snippet (${escapeHtml(skill.source_title || "")})</p>
        <div class="source-box">${escapeHtml(skill.source_content || "")}</div>
      </div>
    </div>
  `;

  document.getElementById("save-btn").addEventListener("click", async () => {
    await saveEdits(skill.id);
    showToast("Saved draft edits.");
  });

  document.getElementById("recompile-btn").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    btn.textContent = "Compiling...";
    try {
      const res = await fetch(`/api/skills/${skill.id}/recompile`, { method: "POST" });
      const data = await res.json();
      if (data.warning) {
        showToast(`Fallback to local: ${data.warning}`);
      } else {
        showToast(`Re-compiled using ${data.compiler}.`);
      }
      await loadSkills();
    } finally {
      btn.disabled = false;
      btn.textContent = "Re-compile";
    }
  });

  document.getElementById("delete-btn").addEventListener("click", async () => {
    if (!confirm(`Delete "${skill.name}"?`)) return;
    const res = await fetch(`/api/skills/${skill.id}`, { method: "DELETE" });
    if (res.ok) {
      showToast("Skill deleted.");
      state.selectedId = null;
      await loadSkills();
    }
  });

  document.getElementById("approve-btn").addEventListener("click", async () => {
    await saveEdits(skill.id);
    const res = await fetch(`/api/skills/${skill.id}/approve`, { method: "POST" });
    const data = await res.json();
    if (res.ok) {
      showToast(`Approved & exported to Hermes: ${data.skill.slug}/SKILL.md`);
      await loadSkills();
    } else {
      showToast(data.error || "Failed to approve skill.");
    }
  });

  document.getElementById("reject-btn").addEventListener("click", async () => {
    const res = await fetch(`/api/skills/${skill.id}/reject`, { method: "POST" });
    if (res.ok) {
      showToast("Skill marked as rejected.");
      await loadSkills();
    }
  });
}

async function saveEdits(id) {
  const payload = {
    name: document.getElementById("edit-name").value,
    description: document.getElementById("edit-desc").value,
    body: document.getElementById("edit-body").value,
  };
  await fetch(`/api/skills/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

function openIngestWithSample() {
  document.getElementById("ingest-title").value = SAMPLE_SOP.title;
  document.getElementById("ingest-type").value = SAMPLE_SOP.source_type;
  document.getElementById("ingest-content").value = SAMPLE_SOP.content;
  ingestModalEl.classList.remove("hidden");
}

document.getElementById("open-ingest-btn").addEventListener("click", () => {
  ingestModalEl.classList.remove("hidden");
});
document.getElementById("scan-inbox-btn").addEventListener("click", async () => {
  const res = await fetch("/api/inbox/scan", { method: "POST" });
  const data = await res.json();
  if (res.ok) {
    showToast(data.count ? `Ingested ${data.count} file(s) from inbox/` : "Inbox folder is empty.");
    await loadSkills();
  } else {
    showToast(data.error || "Inbox scan failed.");
  }
});
document.getElementById("close-ingest-btn").addEventListener("click", () => {
  ingestModalEl.classList.add("hidden");
});
document.getElementById("fill-sample-btn").addEventListener("click", openIngestWithSample);
document.getElementById("empty-sample-btn")?.addEventListener("click", openIngestWithSample);

document.getElementById("ingest-file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const text = await file.text();
  document.getElementById("ingest-content").value = text;
  if (!document.getElementById("ingest-title").value) {
    document.getElementById("ingest-title").value = file.name.replace(/\.[^.]+$/, "");
  }
});

document.getElementById("ingest-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    title: document.getElementById("ingest-title").value.trim(),
    source_type: document.getElementById("ingest-type").value,
    content: document.getElementById("ingest-content").value.trim(),
  };
  const res = await fetch("/api/ingest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (res.ok) {
    ingestModalEl.classList.add("hidden");
    e.target.reset();
    state.selectedId = data.skill.id;
    state.statusFilter = "";
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.status === ""));
    if (data.warning) {
      showToast(`Saved with local fallback (${data.warning})`);
    } else {
      showToast(`Compiled via ${data.compiler} and added to Approval Inbox.`);
    }
    await loadSkills();
  } else {
    showToast(data.error || "Failed to compile skill.");
  }
});

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    state.statusFilter = tab.dataset.status;
    loadSkills();
  });
});

document.getElementById("search-input").addEventListener("input", (e) => {
  state.query = e.target.value;
  loadSkills();
});

const settingsModalEl = document.getElementById("settings-modal");
const themeToggleBtn = document.getElementById("theme-toggle-btn");

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("cb_theme", next);
  if (themeToggleBtn) {
    themeToggleBtn.textContent = next === "dark" ? "Light" : "Dark";
  }
  const themeSelect = document.getElementById("setting-theme");
  if (themeSelect) themeSelect.value = next;
}

applyTheme(localStorage.getItem("cb_theme") || "light");

themeToggleBtn?.addEventListener("click", () => {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  applyTheme(current === "dark" ? "light" : "dark");
});

async function loadLiveModels(selectedModel) {
  const modelSelect = document.getElementById("setting-model");
  modelSelect.innerHTML = `<option value="">Loading live models...</option>`;
  const res = await fetch("/api/models");
  const data = await res.json();
  const models = data.models || [];
  if (!models.length) {
    modelSelect.innerHTML = `<option value="">No models found</option>`;
    return;
  }
  modelSelect.innerHTML = models
    .map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`)
    .join("");
  if (selectedModel && models.includes(selectedModel)) {
    modelSelect.value = selectedModel;
  } else if (data.active_model && models.includes(data.active_model)) {
    modelSelect.value = data.active_model;
  }
}

async function openSettings() {
  const res = await fetch("/api/settings");
  const data = await res.json();
  document.getElementById("setting-provider").value = data.provider || "auto";
  document.getElementById("settings-status").textContent =
    `GROQ_API_KEY: ${data.groq_key_set ? "Configured" : "Not set"}\n` +
    `OPENAI_API_KEY: ${data.openai_key_set ? "Configured" : "Not set"}\n` +
    `Active: ${data.active_provider} (${data.active_model})\n` +
    `Export Dir: ${data.hermes_skills_dir}\n` +
    `Inbox Dir: ${data.inbox_dir}`;
  settingsModalEl.classList.remove("hidden");
  await loadLiveModels(data.model || data.active_model);
}

document.getElementById("refresh-models-btn").addEventListener("click", async () => {
  await loadLiveModels(document.getElementById("setting-model").value);
  showToast("Fetched live model list from provider API.");
});

document.getElementById("open-settings-btn").addEventListener("click", openSettings);
document.getElementById("close-settings-btn").addEventListener("click", () => {
  settingsModalEl.classList.add("hidden");
});
document.getElementById("settings-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  applyTheme(document.getElementById("setting-theme").value);
  const payload = {
    provider: document.getElementById("setting-provider").value,
    model: document.getElementById("setting-model").value,
  };
  const res = await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.ok) {
    settingsModalEl.classList.add("hidden");
    showToast("Settings saved!");
    await fetchHealth();
  }
});

fetchHealth();
loadSkills();
