/* Chatflow Assistant — conversations / history list. */
"use strict";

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
        const viewBtn = document.createElement("button");
        viewBtn.textContent = "View";
        viewBtn.addEventListener("click", () => viewConversation(c.id, c.title));
        const delBtn = document.createElement("button");
        delBtn.textContent = "Delete";
        delBtn.className = "danger";
        delBtn.addEventListener("click", () => deleteConversation(c.id));
        actions.append(viewBtn, delBtn);

        item.append(info, actions);
        el.appendChild(item);
      });
    });
  } catch (e) {
    toast(e.message, "error");
  }
}

async function viewConversation(id, title) {
  try {
    const c = await api(`/api/conversations/${id}`);
    const body = [
      `Conversation #${c.id} — ${title}`,
      `Customer: ${c.customer_label}`,
      `Tone: ${c.tone}`,
      "",
      "--- CONTEXT ---",
      c.messages || "(empty)",
      "",
      "--- SUGGESTIONS ---",
      ...(c.suggestions && c.suggestions.length ? c.suggestions.map((s, i) => `${i + 1}. ${s}`) : ["(none)"]),
    ].join("\n");
    const ta = document.createElement("textarea");
    ta.value = body;
    ta.style.cssText = "position:fixed;top:-9999px";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    toast("Conversation copied to clipboard.", "ok", 6000);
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

document.addEventListener("DOMContentLoaded", () => {
  if (window.initHistory) return;
  refreshStats();
});