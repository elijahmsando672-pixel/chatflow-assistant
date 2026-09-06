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
  if (["dashboard", "conversations", "history", "settings", "knowledge"].includes(initial)) {
    showSection(initial);
    loadSectionData(initial);
  }
  window.addEventListener("hashchange", () => {
    const s = (window.location.hash || "#dashboard").replace("#", "");
    if (["dashboard", "conversations", "history", "settings", "knowledge"].includes(s)) {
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
  if (section === "knowledge") loadKnowledgeBase();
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
    const modelUsed = data.model ? ` (${data.model})` : "";
    status.textContent = `${data.suggestions.length} suggestions generated with ${modelUsed.trim()}. Review before using.`;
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
    if (res.similar && warn.classList.contains("hidden")) {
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
    const suggEl = document.getElementById("stat-sugg");
    if (suggEl) suggEl.textContent = convs.reduce((n, c) => n + (c.suggestions_count || 0), 0);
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
  // Keep a saved custom model visible even if it is not one of the 10 options.
  fillModelSelect("set-model", s.ai_model);
  set("set-interval", s.typing_interval);
  set("set-countdown", s.countdown_seconds);
  set("set-theme", s.theme);
  document.getElementById("set-autotype").checked = !!s.autotype_enabled;
}

function fillModelSelect(id, value) {
  const el = document.getElementById(id);
  if (!el) return;
  const exists = [...el.options].some((o) => o.value === value);
  if (!exists) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = `${value} (custom)`;
    el.appendChild(opt);
  }
  el.value = value;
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

// ============ KNOWLEDGE BASE ============

const KB_DEFAULTS = {
  name: "Cloudworker Freelancer",
  instructions:
    "You are helping a freelance online support worker (Cloudworker) communicate with " +
    "customers. The operator reviews and manually sends every message themselves; you " +
    "never send anything.\n" +
    "- Keep replies polite, professional and friendly.\n" +
    "- Acknowledge the customer's message and show you understand their situation.\n" +
    "- Provide clear, concrete next steps or solutions where relevant.\n" +
    "- Do not invent facts about the operator, company policy, pricing, or delivery " +
    "times unless they are present in the conversation context.\n" +
    "- If the customer is upset, be empathetic first, then offer a solution.\n" +
    "- Keep replies concise; avoid fluff and corporate jargon.\n" +
    "- Never use pressure tactics or deception.\n" +
    "- If information is missing, it is acceptable to ask a clarifying question rather " +
    "than guess.\n" +
    "- Order/shipping questions: politely confirm the order number first, then give a " +
    "status update or offer to check/escalate.\n" +
    "- Refunds and disputes: acknowledge frustration, explain the process in plain steps, " +
    "and never promise specific amounts or timelines that are not in the context.\n" +
    "- Product compatibility: ask for the exact model/version before confirming, and " +
    "clearly separate what is confirmed from what still needs checking.\n" +
    "- 'How do I ...' questions: give simple, numbered step-by-step instructions the " +
    "customer can follow.\n" +
    "- Escalations: for issues you cannot resolve, offer to escalate to a team lead or " +
    "supervisor in a reassuring way.\n" +
    "- NEVER request passwords, PINs, card numbers, CVVs, or one-time verification codes " +
    "from customers. If credentials are involved, direct them to the provider's official " +
    "support channel instead.\n" +
    "- NEVER ask a customer to 'verify their account' by sharing sensitive data in the chat.",
  examples:
    "Customer: My order hasn't arrived yet and it's been two weeks.\n" +
    "Good reply: I'm sorry your order still hasn't arrived — that's frustrating, and I " +
    "understand why you'd want an update. Let me look into the delivery status for you. " +
    "Could you confirm your order number so I can check on it right away?\n\n" +
    "Customer: Here is my order number: 87213.\n" +
    "Good reply: Thanks for confirming! From your order number, I can see your package " +
    "is currently in transit and the carrier expects delivery within 2-3 business days. " +
    "I'll keep watching it and let you know the moment it updates. Anything else I can " +
    "help you with in the meantime?\n\n" +
    "Customer: Can you tell me if this is compatible with my phone?\n" +
    "Good reply: Great question! To give you the most accurate answer, could you let me " +
    "know the exact phone model you're using? I'll confirm compatibility for you straight " +
    "away.\n\n" +
    "Customer: I want a refund. This is terrible.\n" +
    "Good reply: I completely understand your frustration, and I apologize for the " +
    "inconvenience. Let's get this sorted out. I'll walk you through the refund process " +
    "now — can you confirm a few details so I can help?\n\n" +
    "Customer: How do I reset my password?\n" +
    "Good reply: Happy to help with that! Here's how to reset your password: 1) Go to the " +
    "login page and click 'Forgot password'. 2) Enter the email associated with your " +
    "account. 3) Open the reset link we send you and create a new password. If you don't " +
    "see the email, check your spam folder — let me know and I can resend it.\n\n" +
    "Customer: This keeps failing and I'm really frustrated. I want to speak to a manager.\n" +
    "Good reply: I hear you, and I'm sorry this has been such a hassle. You deserve a " +
    "straight answer, so I'm going to escalate this to my team lead right away. They'll " +
    "review your case and get back to you with a resolution as soon as possible.\n\n" +
    "Customer: 'Verify my account' they say — can you confirm my card number and password?\n" +
    "Good reply: I'm glad you flagged this — please never share your card number or " +
    "password in chat. For your safety, I'd recommend updating your password through the " +
    "official account settings. Is there anything else I can help with today?",
};

async function loadKnowledgeBase() {
  try {
    const kb = await api("/api/knowledge");
    const set = (id, val) => {
      const el = document.getElementById(id);
      if (el) el.value = val;
    };
    set("kb-name", kb.name);
    set("kb-instructions", kb.instructions);
    set("kb-examples", kb.examples);
    document.getElementById("kb-enabled").checked = !!kb.enabled;
    const status = document.getElementById("kb-status");
    if (status) status.textContent = "Loaded.";
  } catch (e) {
    toast(e.message, "error");
  }
}

async function saveKnowledgeBase() {
  const body = {
    name: document.getElementById("kb-name").value,
    instructions: document.getElementById("kb-instructions").value,
    examples: document.getElementById("kb-examples").value,
    enabled: document.getElementById("kb-enabled").checked,
  };
  try {
    await api("/api/knowledge", { method: "PUT", body });
    const status = document.getElementById("kb-status");
    if (status) status.textContent = "Saved — new guidelines apply to the next generation.";
    toast("Knowledge base saved.", "ok");
  } catch (e) {
    toast(e.message, "error");
  }
}

async function resetKnowledgeBase() {
  if (!confirm("Reset the knowledge base to the Cloudworker Freelancer defaults? This overwrites your custom content.")) return;
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val;
  };
  set("kb-name", KB_DEFAULTS.name);
  set("kb-instructions", KB_DEFAULTS.instructions);
  set("kb-examples", KB_DEFAULTS.examples);
  document.getElementById("kb-enabled").checked = true;
  toast("Review the reset content, then click Save Knowledge Base.", "warning", 6000);
}

document.addEventListener("DOMContentLoaded", () => {
  const saveBtn = document.getElementById("btn-save-kb");
  if (saveBtn) saveBtn.addEventListener("click", saveKnowledgeBase);
  const resetBtn = document.getElementById("btn-reset-kb");
  if (resetBtn) resetBtn.addEventListener("click", resetKnowledgeBase);
});