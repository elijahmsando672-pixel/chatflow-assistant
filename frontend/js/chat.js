/* Chatflow Assistant — main dashboard: context input, AI generation, reply cards. */
"use strict";

const chatState = {
  suggestions: [],
  recentReplies: [],
  tone: "Friendly",
  similarityWarningCount: 0,
};

function initChat() {
  const generateBtn = document.getElementById("btn-generate");
  const ctxInput = document.getElementById("context-input");
  const toneSelect = document.getElementById("tone-select");
  const saveBtn = document.getElementById("btn-save-conversation");
  const clearBtn = document.getElementById("btn-clear");

  loadSettings().then((s) => {
    if (s) {
      chatState.tone = s.default_tone;
      toneSelect.value = s.default_tone;
      applyTheme(s.theme);
    }
  });

  generateBtn.addEventListener("click", generateReplies);
  toneSelect.addEventListener("change", () => (chatState.tone = toneSelect.value));
  saveBtn.addEventListener("click", saveConversation);
  clearBtn.addEventListener("click", clearAll);

  // Nav
  document.querySelectorAll(".nav-link").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const s = a.dataset.section;
      navigateToSection(s);
    });
  });

  // Deep-link support: /dashboard#conversations opens that section.
  const initial = (window.location.hash || "#dashboard").replace("#", "");
  if (["dashboard", "conversations", "history", "settings"].includes(initial)) {
    showSection(initial);
    loadSectionData(initial);
  }
  window.addEventListener("hashchange", () => {
    const s = (window.location.hash || "#dashboard").replace("#", "");
    if (["dashboard", "conversations", "history", "settings"].includes(s)) {
      showSection(s);
      loadSectionData(s);
    }
  });
}

function navigateToSection(section) {
  showSection(section);
  loadSectionData(section);
  if (window.location.hash !== `#${section}`) {
    history.replaceState(null, "", `#${section}`);
  }
}

function loadSectionData(section) {
  if (section === "conversations" || section === "history") loadConversations();
  if (section === "settings") loadSettingsForm();
  if (section === "dashboard") refreshStats();
}

async function generateReplies() {
  const ctxInput = document.getElementById("context-input");
  const context = ctxInput.value.trim();
  if (!context) {
    toast("Enter some conversation context first.", "warning");
    ctxInput.focus();
    return;
  }
  const status = document.getElementById("generate-status");
  const btn = document.getElementById("btn-generate");
  btn.disabled = true;
  status.innerHTML = '<span class="spinner"></span> Generating…';

  try {
    const data = await api("/api/chat/generate", {
      method: "POST",
      body: { context, tone: chatState.tone, suggestion_count: 3 },
    });
    chatState.suggestions = data.suggestions;
    const wordings = data.warnings || [];
    chatState.similarityWarningCount += wordings.filter((w) => w.includes("Similar wording")).length;
    renderSuggestions();
    if (wordings.length) {
      toast(wordings[0], "warning", 5000);
    }
    document.getElementById("suggestions-section").classList.remove("hidden");
    status.textContent = `${data.suggestions.length} suggestions generated. Review before using.`;
  } catch (e) {
    status.textContent = "";
    toast(e.message, "error", 7000);
  } finally {
    btn.disabled = false;
  }
}

function renderSuggestions() {
  const list = document.getElementById("suggestion-list");
  list.innerHTML = "";
  chatState.suggestions.forEach((text, i) => {
    const card = document.createElement("div");
    card.className = "suggestion-card";
    card.dataset.index = i;

    const head = document.createElement("div");
    head.className = "s-head";
    const title = document.createElement("span");
    title.className = "s-title";
    title.textContent = `Suggestion ${i + 1}`;
    const pill = document.createElement("span");
    pill.className = "pill";
    pill.style.background = "var(--warning-bg)";
    pill.style.color = "var(--warning)";
    pill.textContent = "AI GENERATED — REVIEW BEFORE SENDING";
    head.append(title, pill);
    card.appendChild(head);

    const ta = document.createElement("textarea");
    ta.className = "suggestion-text";
    ta.value = text;
    ta.addEventListener("input", () => updateMeta(card, ta.value));
    card.appendChild(ta);

    const meta = document.createElement("div");
    meta.className = "s-meta";
    card.appendChild(meta);
    updateMeta(card, text);

    const actions = document.createElement("div");
    actions.className = "s-actions";

    const setIdx = (fn) => () => {
      const editor = card.querySelector(".suggestion-text");
      updateSuggestion(i, editor.value);
      fn(i);
    };

    const btnEdit = document.createElement("button");
    btnEdit.textContent = "✏️ Edit";
    btnEdit.addEventListener("click", setIdx(() => {}));
    btnEdit.addEventListener("click", () => {
      const editor = card.querySelector(".suggestion-text");
      editor.focus();
    });

    const btnCopy = mkBtn("📋 Copy", setIdx(copySuggestion), "copy");
    const btnRegen = mkBtn("🔄 Regenerate", setIdx(regenerateSuggestion), "regen");
    const btnType = mkBtn("⌨️ Type Into Chat", setIdx(typeSuggestion), "type");
    btnType.classList.add("primary");

    actions.append(btnEdit, btnCopy, btnRegen, btnType);
    card.appendChild(actions);

    const warn = document.createElement("div");
    warn.className = "similarity-warning hidden";
    warn.textContent = "⚠ Similar wording detected. Consider generating a more original response.";
    card.appendChild(warn);

    list.appendChild(card);
    checkSimilarityForCard(card, i, text);
  });
}

function mkBtn(label, onClick) {
  const b = document.createElement("button");
  b.textContent = label;
  b.addEventListener("click", onClick);
  return b;
}

function updateSuggestion(idx, value) {
  chatState.suggestions[idx] = value;
}

async function copySuggestion(idx) {
  const text = chatState.suggestions[idx];
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied to clipboard.", "ok");
  } catch {
    // Fallback
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    toast("Copied to clipboard.", "ok");
  }
}

async function regenerateSuggestion(idx) {
  const current = chatState.suggestions[idx];
  const status = document.getElementById("generate-status");
  status.innerHTML = '<span class="spinner"></span> Regenerating…';
  try {
    const data = await api("/api/chat/improve", {
      method: "POST",
      body: { reply: current, instruction: "Generate a different, fresh alternative with the same meaning.", tone: chatState.tone },
    });
    chatState.suggestions[idx] = data.reply;
    renderSuggestions();
    status.textContent = "Regenerated.";
  } catch (e) {
    status.textContent = "";
    toast(e.message, "error");
  }
}

async function checkSimilarityForCard(card, idx, text) {
  if (!chatState.recentReplies.length) return;
  try {
    const res = await api("/api/chat/check", {
      method: "POST",
      body: { reply: text, recent_replies: chatState.recentReplies },
    });
    const warn = card.querySelector(".similarity-warning");
    if (res.similar) {
      warn.classList.remove("hidden");
      chatState.similarityWarningCount += 1;
      refreshStats();
    }
  } catch {
    /* offline check is non-critical */
  }
}

function typeSuggestion(idx) {
  const text = chatState.suggestions[idx];
  if (!text.trim()) {
    toast("Cannot type an empty reply.", "warning");
    return;
  }
  chatState.recentReplies.push(text);
  const c = window.startAutotypeWithText;
  if (typeof c === "function") c(text);
}

function updateMeta(card, text) {
  const meta = card.querySelector(".s-meta");
  if (meta) meta.textContent = `Characters: ${charCount(text)} | Words: ${wordCount(text)}`;
}

async function saveConversation() {
  const ctx = document.getElementById("context-input").value.trim();
  const tone = chatState.tone;
  const suggestions = chatState.suggestions.filter((s) => s.trim());
  const title = prompt("Conversation title:", "Untitled conversation") || "Untitled conversation";
  try {
    const conv = await api("/api/conversations", {
      method: "POST",
      body: { title, customer_label: "Customer", tone, messages: ctx, suggestions },
    });
    toast(`Saved conversation #${conv.id}.`, "ok");
    refreshStats();
  } catch (e) {
    toast(e.message, "error");
  }
}

function clearAll() {
  document.getElementById("suggestions-section").classList.add("hidden");
  document.getElementById("suggestion-list").innerHTML = "";
  document.getElementById("context-input").value = "";
  chatState.suggestions = [];
  chatState.recentReplies = [];
}

async function refreshStats() {
  try {
    const convs = await api("/api/conversations");
    const convEl = document.getElementById("stat-conv");
    if (convEl) convEl.textContent = convs.length;
    const simEl = document.getElementById("stat-sim");
    if (simEl) simEl.textContent = chatState.similarityWarningCount;
  } catch {
    /* ignore */
  }
}

// Expose for app.js init
window.initApp = initChat;

// settings form
async function loadSettingsForm() {
  const s = await loadSettings(false);
  if (!s) return;
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val;
  };
  set("set-tone", s.default_tone);
  set("set-model", s.ai_model);
  set("set-interval", s.typing_interval);
  set("set-countdown", s.countdown_seconds);
  set("set-theme", s.theme);
  document.getElementById("set-autotype").checked = !!s.autotype_enabled;
}

const settingsForm = document.getElementById("settings-form");
if (settingsForm) {
  settingsForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = {
      default_tone: document.getElementById("set-tone").value,
      ai_model: document.getElementById("set-model").value.trim(),
      typing_interval: parseFloat(document.getElementById("set-interval").value) || 0.01,
      countdown_seconds: parseInt(document.getElementById("set-countdown").value, 10) || 5,
      autotype_enabled: document.getElementById("set-autotype").checked,
      theme: document.getElementById("set-theme").value,
    };
    try {
      const s = await api("/api/settings", { method: "PUT", body });
      applyTheme(s.theme);
      toast("Settings saved.", "ok");
    } catch (err) {
      toast(err.message, "error");
    }
  });
}