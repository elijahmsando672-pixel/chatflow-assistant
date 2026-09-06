/* Chatflow Assistant — conversations / history list: search, view, export, delete. */
"use strict";

let convSearchTimer = null;

async function loadConversations() {
  const lists = ["conv-list", "history-list"];
  try {
    const convs = await api("/api/conversations");
    lists.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.innerHTML = "";
      if (!convs.length) {
        el.innerHTML = '<div class="empty-state">No saved conversations yet.</div>';
        return;
      }
      convs.forEach((c) => {
        el.appendChild(buildConvItem(c));
      });
    });
  } catch (e) {
    toast(e.message, "error");
  }
}

function buildConvItem(c) {
  const item = document.createElement("div");
  item.className = "conv-item";
  const info = document.createElement("div");
  const title = document.createElement("div");
  title.className = "conv-title";
  title.textContent = c.title;
  const sub = document.createElement("div");
  sub.className = "conv-sub";
  sub.textContent = `#${c.id} · ${c.customer_label} · ${new Date(c.created_at).toLocaleString()}`;
  info.append(title, sub);

  const actions = document.createElement("div");
  actions.style.display = "flex";
  actions.style.gap = "6px";
  actions.style.flexWrap = "wrap";
  const viewBtn = document.createElement("button");
  viewBtn.textContent = "View";
  viewBtn.addEventListener("click", () => viewConversation(c.id, c.title));
  const exportBtn = document.createElement("button");
  exportBtn.textContent = "Export";
  exportBtn.addEventListener("click", () => exportConversation(c.id));
  const delBtn = document.createElement("button");
  delBtn.textContent = "Delete";
  delBtn.className = "danger";
  delBtn.addEventListener("click", () => deleteConversation(c.id));
  actions.append(viewBtn, exportBtn, delBtn);

  item.append(info, actions);
  return item;
}

async function searchConversations(query) {
  const lists = ["conv-list", "history-list"];
  try {
    const convs = await api(`/api/conversations/search?q=${encodeURIComponent(query)}`);
    lists.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.innerHTML = "";
      if (!convs.length) {
        el.innerHTML = '<div class="empty-state">No conversations match your search.</div>';
        return;
      }
      convs.forEach((c) => el.appendChild(buildConvItem(c)));
    });
  } catch (e) {
    toast(e.message, "error");
  }
}

async function viewConversation(id, title) {
  try {
    const c = await api(`/api/conversations/${id}`);
    document.getElementById("cv-title").textContent = `${title} (#${c.id})`;
    document.getElementById(
      "cv-meta"
    ).textContent = `${c.customer_label} · Tone: ${c.tone} · ${new Date(c.created_at).toLocaleString()}`;
    document.getElementById("cv-context").textContent = c.messages || "(empty)";
    const list = document.getElementById("cv-suggestions");
    list.innerHTML = "";
    if (c.suggestions && c.suggestions.length) {
      c.suggestions.forEach((s, i) => {
        const box = document.createElement("div");
        box.className = "cv-suggestion";
        const label = document.createElement("div");
        label.className = "cv-label";
        label.textContent = `Suggestion ${i + 1}`;
        const pre = document.createElement("pre");
        pre.textContent = s;
        box.append(label, pre);
        list.appendChild(box);
      });
    } else {
      list.innerHTML = '<div class="muted">(no suggestions)</div>';
    }
    window._cvData = c;
    document.getElementById("conv-modal").classList.remove("hidden");
  } catch (e) {
    toast(e.message, "error");
  }
}

function closeConvModal() {
  document.getElementById("conv-modal").classList.add("hidden");
  window._cvData = null;
}

async function copyConversation() {
  const c = window._cvData;
  if (!c) return;
  const body = [
    `Conversation #${c.id} — ${c.title}`,
    `Customer: ${c.customer_label}`,
    `Tone: ${c.tone}`,
    "",
    "--- CONTEXT ---",
    c.messages || "(empty)",
    "",
    "--- SUGGESTIONS ---",
    ...(c.suggestions && c.suggestions.length ? c.suggestions.map((s, i) => `${i + 1}. ${s}`) : ["(none)"]),
  ].join("\n");
  try {
    await navigator.clipboard.writeText(body);
    toast("Conversation copied to clipboard.", "ok", 6000);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = body;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    toast("Conversation copied to clipboard.", "ok", 6000);
  }
}

async function exportConversation(id) {
  try {
    const data = await api(`/api/conversations/${id}/export`);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `conversation-${id}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    toast("Conversation exported.", "ok");
  } catch (e) {
    toast(e.message, "error");
  }
}

async function deleteConversation(id) {
  if (!confirm("Delete this saved conversation? This cannot be undone.")) return;
  try {
    await api(`/api/conversations/${id}`, { method: "DELETE" });
    toast("Conversation deleted.", "ok");
    loadConversations();
    refreshStats();
  } catch (e) {
    toast(e.message, "error");
  }
}

async function clearAllConversations() {
  if (!confirm("Delete ALL saved conversations? This cannot be undone.")) return;
  try {
    const res = await api("/api/conversations", { method: "DELETE" });
    toast(`Deleted ${res.deleted || 0} conversations.`, "ok");
    loadConversations();
    refreshStats();
  } catch (e) {
    toast(e.message, "error");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const search = document.getElementById("conv-search");
  if (search) {
    search.addEventListener("input", () => {
      clearTimeout(convSearchTimer);
      convSearchTimer = setTimeout(() => {
        const q = search.value.trim();
        if (q) searchConversations(q);
        else loadConversations();
      }, 250);
    });
  }
  const clearConv = document.getElementById("btn-clear-conv");
  if (clearConv) clearConv.addEventListener("click", clearAllConversations);
  const refreshBtn = document.getElementById("btn-refresh-history");
  if (refreshBtn) refreshBtn.addEventListener("click", loadConversations);

  const bind = (id, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("click", fn);
  };
  bind("btn-cv-close", closeConvModal);
  bind("btn-cv-copy", copyConversation);
  bind("btn-cv-export", () => exportConversation(window._cvData && window._cvData.id));
  document.getElementById("conv-modal").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) closeConvModal();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !document.getElementById("conv-modal").classList.contains("hidden")) {
      closeConvModal();
    }
  });

  window.initHistory = true;
  refreshStats();
});