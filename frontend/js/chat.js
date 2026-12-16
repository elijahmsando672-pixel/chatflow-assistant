/* Chatflow Assistant — main dashboard: context input, AI generation, reply cards. */
"use strict";

const chatState = {
  suggestions: [],
  recentReplies: [],
  tone: "Friendly",
  responseLength: "Medium",
  modifier: "none",
  platform: "general", // "general" | "whatsapp"
  similarityWarningCount: 0,
  replyModerations: [],
  contextModeration: null,
  blocked: false,
  blocked_message: "",
};

const MODERATION_BLOCK_MESSAGE =
  "MessageMate detected potentially unsafe content. Review the conversation manually before responding.";

const IMPROVE_MODES = [
  { value: "", label: "Custom instruction…" },
  { value: "more_natural", label: "More natural" },
  { value: "shorter", label: "Shorter" },
  { value: "longer", label: "Longer" },
  { value: "friendlier", label: "Friendlier" },
  { value: "more_professional", label: "More professional" },
  { value: "fix_grammar", label: "Fix grammar" },
  { value: "improve_clarity", label: "Improve clarity" },
  { value: "remove_repetition", label: "Remove repetition" },
  { value: "less_robotic", label: "Less robotic" },
];

function initChat() {
  const generateBtn = document.getElementById("btn-generate");
  const ctxInput = document.getElementById("context-input");
  const toneSelect = document.getElementById("tone-select");
  const lengthSelect = document.getElementById("length-select");
  const modifierSelect = document.getElementById("modifier-select");
  const saveBtn = document.getElementById("btn-save-conversation");
  const clearBtn = document.getElementById("btn-clear");

  // Deployment config (auth mode, autotype mode, local agent URL).
  api("/api/config")
    .then((cfg) => {
      if (!cfg) return;
      window.CHATFLOW_CONFIG = {
        autotype_mode: cfg.autotype_mode || "local",
        api_base: cfg.api_base || "",
      };
      if (cfg.agent_url) {
        window.CHATFLOW_AGENT_URL = cfg.agent_url;
      }
    })
    .catch(() => {});

  loadSettings().then((s) => {
    if (s) {
      chatState.tone = s.default_tone;
      toneSelect.value = s.default_tone;
      chatState.responseLength = s.default_response_length || "Medium";
      lengthSelect.value = chatState.responseLength;
    }
  });

  generateBtn.addEventListener("click", generateReplies);
  toneSelect.addEventListener("change", () => (chatState.tone = toneSelect.value));
  lengthSelect.addEventListener("change", () => (chatState.responseLength = lengthSelect.value));
  modifierSelect.addEventListener("change", () => (chatState.modifier = modifierSelect.value));

  // Platform selection (General Chat / WhatsApp Web)
  const platformSelect = document.getElementById("platform-select");
  const platformBadge = document.getElementById("platform-badge");

  function applyPlatformUI() {
    const ctx = document.getElementById("context-input");
    if (chatState.platform === "whatsapp") {
      platformBadge.classList.remove("hidden");
      if (ctx) {
        ctx.placeholder =
          "Paste your WhatsApp Web conversation here, e.g.\n\nCustomer:\nHi, I have a question about my order.\n\nOperator:\nHello! I'd be happy to help. Could you share your order number?\n\nCustomer:\nIt's #87213.\n";
      }
    } else {
      platformBadge.classList.add("hidden");
      if (ctx) {
        ctx.placeholder =
          "Paste recent conversation here, e.g.\n\nCustomer:\nHow was your weekend?\n\nOperator:\nIt was pretty good. I mostly relaxed.\n\nCustomer:\nNice 😂 What did you do?";
      }
    }
  }

  // Load persisted platform preference.
  try {
    const saved = localStorage.getItem("chatflow_platform");
    if (saved === "whatsapp" || saved === "general") {
      chatState.platform = saved;
      platformSelect.value = chatState.platform;
    }
  } catch (e) {
    /* ignore localStorage errors */
  }

  applyPlatformUI();

  platformSelect.addEventListener("change", () => {
    chatState.platform = platformSelect.value;
    try {
      localStorage.setItem("chatflow_platform", chatState.platform);
    } catch (e) {
      /* ignore */
    }
    applyPlatformUI();
  });

  saveBtn.addEventListener("click", saveConversation);
  clearBtn.addEventListener("click", clearAll);

  // Nav
  document.querySelectorAll(".nav-link").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      navigateToSection(a.dataset.section);
    });
  });

  // Deep-link support: /dashboard#conversations opens that section.
  const initial = (window.location.hash || "#dashboard").replace("#", "");
  if (SECTIONS.includes(initial)) {
    showSection(initial);
    loadSectionData(initial);
  }
  window.addEventListener("hashchange", () => {
    const s = (window.location.hash || "#dashboard").replace("#", "");
    if (SECTIONS.includes(s)) {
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
  if (section === "profiles") loadProfiles();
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

  // WhatsApp-specific hint: shorter, conversational, emoji-friendly replies.
  let generationContext = context;
  if (chatState.platform === "whatsapp") {
    generationContext +=
      "\n\n---\nPlatform hint: This reply is for WhatsApp Web. Keep it short, conversational, and friendly. Emojis are appropriate. Avoid long paragraphs and formal structure.";
  }

  try {
    const data = await api("/api/chat/generate", {
      method: "POST",
      body: {
        context: generationContext,
        tone: chatState.tone,
        response_length: chatState.responseLength,
        modifier: chatState.modifier,
        suggestion_count: 3,
      },
    });
    chatState.suggestions = data.suggestions || [];
    chatState.replyModerations = data.reply_moderations || [];
    chatState.contextModeration = data.context_moderation || null;
    chatState.blocked = !!data.blocked;
    chatState.blocked_message = data.blocked_message || "";

    const wordings = data.warnings || [];
    chatState.similarityWarningCount += wordings.filter((w) => w.includes("Similar wording")).length;

    renderModerationBanner();
    if (chatState.blocked) {
      document.getElementById("suggestions-section").classList.add("hidden");
      status.textContent = "Generation paused by content-safety review. Nothing was drafted.";
      toast(chatState.blocked_message || MODERATION_BLOCK_MESSAGE, "error", 7000);
      return;
    }

    renderSuggestions();
    if (wordings.length) {
      toast(wordings[0], "warning", 5000);
    }
    document.getElementById("suggestions-section").classList.remove("hidden");
    document.getElementById("suggestions-note").textContent =
      "Each suggestion is scored by a writing-quality heuristic. Review before use.";
    const modelUsed = data.model ? ` (${data.model})` : "";
    status.textContent = `${data.suggestions.length} suggestions generated with ${modelUsed.trim()}. Review before using.`;
  } catch (e) {
    status.textContent = "";
    toast(e.message, "error", 7000);
  } finally {
    btn.disabled = false;
  }
}

function renderModerationBanner() {
  const banner = document.getElementById("moderation-banner");
  if (!banner) return;
  banner.classList.add("hidden");
  banner.innerHTML = "";
  if (chatState.blocked && chatState.contextModeration) {
    banner.classList.remove("hidden");
    banner.innerHTML =
      `<div>🛑 ${escapeHtml(chatState.blocked_message || MODERATION_BLOCK_MESSAGE)}</div>` +
      `<div class="fine">The conversation was not auto-drafted or typed. ` +
      `You can still respond manually.</div>`;
  }
}

function renderSuggestions() {
  const list = document.getElementById("suggestion-list");
  list.innerHTML = "";
  chatState.suggestions.forEach((text, i) => {
    const card = document.createElement("div");
    card.className = "suggestion-card";
    card.dataset.index = i;
    card.dataset.approved = "0";
    card.dataset.rejected = "0";
    card.dataset.modAction = "ALLOW";
    card.dataset.modSeverity = "LOW";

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
    const badge = document.createElement("span");
    badge.className = "quality-badge q-pending";
    badge.textContent = "…";
    head.append(title, pill, badge);
    card.appendChild(head);

    const ta = document.createElement("textarea");
    ta.className = "suggestion-text";
    ta.value = text;
    ta.addEventListener("input", () => {
      chatState.suggestions[i] = ta.value;
      updateMeta(card, ta.value);
      card.dataset.approved = "0";
      scheduleRecheck(card, i);
    });
    card.appendChild(ta);

    const meta = document.createElement("div");
    meta.className = "s-meta";
    card.appendChild(meta);
    updateMeta(card, text);

    const warnBox = document.createElement("div");
    warnBox.className = "check-warnings";
    card.appendChild(warnBox);

    buildModArea(card);

    const actions = document.createElement("div");
    actions.className = "s-actions";

    const btnEdit = document.createElement("button");
    btnEdit.textContent = "✏️ Edit";
    btnEdit.addEventListener("click", () => {
      card.querySelector(".suggestion-text").focus();
    });

    const btnCopy = mkBtn("📋 Copy", () => copySuggestion(i));
    btnCopy.dataset.act = "copy";
    const btnRegen = mkBtn("🔄 Regenerate", () => regenerateSuggestion(i));
    btnRegen.dataset.act = "regen";

    const improveBox = document.createElement("div");
    improveBox.className = "improve-row";
    const impMode = document.createElement("select");
    impMode.className = "imp-mode";
    IMPROVE_MODES.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m.value;
      opt.textContent = m.label;
      impMode.appendChild(opt);
    });
    const impCustom = document.createElement("input");
    impCustom.className = "imp-custom";
    impCustom.placeholder = "Custom improve instruction…";
    impCustom.type = "text";
    const btnImprove = mkBtn("✨ Improve", () => improveSuggestion(i));
    btnImprove.dataset.act = "improve";
    improveBox.append(impMode, impCustom, btnImprove);

    const btnType = mkBtn("⌨️ Type Into Chat", () => typeSuggestion(i));
    btnType.dataset.act = "type";
    btnType.classList.add("primary");

    actions.append(btnEdit, improveBox, btnCopy, btnRegen, btnType);
    card.appendChild(actions);

    list.appendChild(card);

    if (chatState.replyModerations[i]) {
      applyModeration(card, chatState.replyModerations[i]);
    }
    runQualityCheck(card, i, text);
  });
}

function buildModArea(card) {
  const row = document.createElement("div");
  row.className = "mod-row";
  const status = document.createElement("span");
  status.className = "mod-status mod-safe";
  status.textContent = "✓ Safe";
  const reason = document.createElement("div");
  reason.className = "mod-reason";
  const blockHint = document.createElement("div");
  blockHint.className = "mod-block-hint hidden";
  const approval = document.createElement("div");
  approval.className = "mod-approval hidden";
  const btnApprove = mkBtn("✔ Approve", () => approveSuggestion(parseInt(card.dataset.index, 10)));
  btnApprove.classList.add("success");
  const btnReject = mkBtn("✖ Reject", () => rejectSuggestion(parseInt(card.dataset.index, 10)));
  btnReject.classList.add("danger");
  const approvedNote = document.createElement("span");
  approvedNote.className = "approved-note hidden";
  approvedNote.textContent = "✓ Approved — review before sending";
  approval.append(btnApprove, btnReject, approvedNote);
  row.append(status, reason, blockHint, approval);
  card.appendChild(row);
}

function applyModeration(card, mod) {
  if (!card) return;
  const m = mod || { category: "SAFE", severity: "LOW", action: "ALLOW", reason: "" };
  card.dataset.modAction = m.action;
  card.dataset.modSeverity = m.severity;
  card.dataset.modJson = JSON.stringify(m);

  const status = card.querySelector(".mod-status");
  const reason = card.querySelector(".mod-reason");
  const blockHint = card.querySelector(".mod-block-hint");
  const approval = card.querySelector(".mod-approval");
  const approvedNote = card.querySelector(".approved-note");

  status.classList.remove("mod-safe", "mod-warn", "mod-review", "mod-block");
  reason.textContent = "";
  reason.title = "";
  blockHint.classList.add("hidden");
  blockHint.textContent = "";
  approval.classList.add("hidden");

  if (m.action === "BLOCK") {
    status.classList.add("mod-block");
    status.textContent = "🛑 Blocked";
    blockHint.classList.remove("hidden");
    blockHint.textContent = MODERATION_BLOCK_MESSAGE;
    status.title = m.reason || "";
  } else if (m.action === "HUMAN_REVIEW") {
    status.classList.add("mod-review");
    status.textContent = "⚠ Sensitive content";
    reason.textContent = `${m.reason} Approval is required before copying or typing.`;
    status.title = m.reason || "";
    approval.classList.remove("hidden");
  } else if (m.action === "WARN") {
    status.classList.add("mod-warn");
    status.textContent = "⚠ Review recommended";
    reason.textContent = m.reason;
    status.title = m.reason || "";
    approval.classList.remove("hidden");
  } else {
    status.classList.add("mod-safe");
    status.textContent = "✓ Safe";
    status.title = m.reason || "";
  }

  if (approvedNote) {
    approvedNote.classList.toggle("hidden", card.dataset.approved !== "1");
  }
  card.classList.toggle("approved", card.dataset.approved === "1");
  updateCardGating(card);
}

function updateCardGating(card) {
  const action = card.dataset.modAction || "ALLOW";
  const approved = card.dataset.approved === "1";
  const rejected = card.dataset.rejected === "1";
  const copy = card.querySelector('[data-act="copy"]');
  const type = card.querySelector('[data-act="type"]');
  const regen = card.querySelector('[data-act="regen"]');
  const improve = card.querySelector('[data-act="improve"]');

  if (rejected) {
    [copy, type, regen, improve].forEach((b) => b && (b.disabled = true));
    return;
  }
  if (action === "ALLOW") {
    copy.disabled = false;
    type.disabled = false;
  } else if (action === "BLOCK") {
    copy.disabled = true;
    type.disabled = true;
  } else {
    copy.disabled = !approved;
    type.disabled = !approved;
  }
  regen.disabled = false;
  improve.disabled = false;
}

function canActOnCard(card) {
  if (!card || card.dataset.rejected === "1") {
    toast("This suggestion was rejected.", "warning");
    return false;
  }
  const action = card.dataset.modAction || "ALLOW";
  if (action === "BLOCK") {
    toast(MODERATION_BLOCK_MESSAGE, "error", 6000);
    return false;
  }
  if (action !== "ALLOW" && card.dataset.approved !== "1") {
    toast("Approve this suggestion before copying or typing it.", "warning");
    return false;
  }
  return true;
}

function approveSuggestion(idx) {
  const card = getCard(idx);
  if (!card) return;
  card.dataset.approved = "1";
  let mod = null;
  try {
    mod = card.dataset.modJson ? JSON.parse(card.dataset.modJson) : null;
  } catch (e) {
    mod = null;
  }
  applyModeration(card, mod);
  toast("Approved. You are responsible for reviewing the message before sending.", "ok");
}

function rejectSuggestion(idx) {
  const card = getCard(idx);
  if (!card) return;
  if (!confirm("Reject this suggestion? It will be removed from the list.")) return;
  card.dataset.rejected = "1";
  card.classList.add("rejected");
  chatState.suggestions[idx] = "";
  const tag = document.createElement("span");
  tag.className = "rejected-tag";
  tag.textContent = " ✖ Rejected";
  card.querySelector(".s-title").append(tag);
  updateCardGating(card);
}

const recheckTimers = {};

function scheduleRecheck(card, idx) {
  if (recheckTimers[idx]) clearTimeout(recheckTimers[idx]);
  recheckTimers[idx] = setTimeout(() => {
    const editor = card.querySelector(".suggestion-text");
    if (editor && chatState.suggestions[idx] === editor.value) {
      runQualityCheck(card, idx, editor.value);
    }
  }, 450);
}

function mkBtn(label, onClick) {
  const b = document.createElement("button");
  b.textContent = label;
  b.addEventListener("click", onClick);
  return b;
}

function getCard(idx) {
  return document.querySelector(`.suggestion-card[data-index="${idx}"]`);
}

function updateSuggestion(idx, value) {
  chatState.suggestions[idx] = value;
}

async function copySuggestion(idx) {
  const card = getCard(idx);
  if (!canActOnCard(card)) return;
  const text = chatState.suggestions[idx];
  if (!text.trim()) {
    toast("Nothing to copy.", "warning");
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied to clipboard.", "ok");
  } catch {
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
  if (!current.trim()) {
    toast("Nothing to regenerate.", "warning");
    return;
  }
  const status = document.getElementById("generate-status");
  status.innerHTML = '<span class="spinner"></span> Regenerating…';
  try {
    const data = await api("/api/chat/improve", {
      method: "POST",
      body: {
        reply: current,
        instruction: "Generate a different, fresh alternative with the same meaning.",
        tone: chatState.tone,
      },
    });
    const card = getCard(idx);
    const editor = card.querySelector(".suggestion-text");
    editor.value = data.reply;
    chatState.suggestions[idx] = data.reply;
    card.dataset.approved = "0";
    updateMeta(card, data.reply);
    if (data.moderation) applyModeration(card, data.moderation);
    runQualityCheck(card, idx, data.reply);
    status.textContent = "Regenerated. Review before use.";
  } catch (e) {
    status.textContent = "";
    toast(e.message, "error");
  }
}

async function improveSuggestion(idx) {
  const current = chatState.suggestions[idx];
  if (!current.trim()) {
    toast("Nothing to improve.", "warning");
    return;
  }
  const card = getCard(idx);
  const mode = card.querySelector(".imp-mode").value;
  const custom = card.querySelector(".imp-custom").value.trim();
  const status = document.getElementById("generate-status");
  status.innerHTML = '<span class="spinner"></span> Improving…';
  try {
    const body = { reply: current, tone: chatState.tone };
    if (custom) {
      body.instruction = custom;
    } else if (mode) {
      body.mode = mode;
    } else {
      body.instruction = "Improve the clarity and natural tone of this reply.";
    }
    const data = await api("/api/chat/improve", { method: "POST", body });
    const editor = card.querySelector(".suggestion-text");
    editor.value = data.reply;
    chatState.suggestions[idx] = data.reply;
    card.dataset.approved = "0";
    updateMeta(card, data.reply);
    if (data.moderation) applyModeration(card, data.moderation);
    runQualityCheck(card, idx, data.reply);
    status.textContent = "Improved. Review before use.";
    toast("Reply improved.", "ok");
  } catch (e) {
    status.textContent = "";
    toast(e.message, "error");
  }
}

async function runQualityCheck(card, idx, text) {
  const badge = card.querySelector(".quality-badge");
  const warnBox = card.querySelector(".check-warnings");
  warnBox.innerHTML = "";
  try {
    const res = await api("/api/chat/check", {
      method: "POST",
      body: { reply: text, recent_replies: chatState.recentReplies },
    });
    badge.textContent = res.score;
    badge.classList.remove("q-pending", "q-excellent", "q-good", "q-fail");
    badge.classList.add(res.score === "Excellent" ? "q-excellent" : res.score === "Good" ? "q-good" : "q-fail");
    if (res.similar && !card.dataset.counted) {
      card.dataset.counted = "1";
      chatState.similarityWarningCount += 1;
      refreshStats();
    }
    res.warnings.forEach((w) => {
      const div = document.createElement("div");
      div.className = "check-warning" + (w.startsWith("Similar") ? " warn-sim" : "");
      div.textContent = w;
      warnBox.appendChild(div);
    });
    if (res.moderation) {
      applyModeration(card, res.moderation);
    }
  } catch (e) {
    badge.textContent = "Offline";
  }
}

function typeSuggestion(idx) {
  const card = getCard(idx);
  const text = chatState.suggestions[idx];
  if (!text.trim()) {
    toast("Cannot type an empty reply.", "warning");
    return;
  }
  if (!canActOnCard(card)) return;
  chatState.recentReplies.push(text);

  const c = window.startAutotypeWithText;
  if (typeof c === "function") {
    c(text, { approved: card.dataset.approved === "1", platform: chatState.platform });
  }
}

function updateMeta(card, text) {
  const meta = card.querySelector(".s-meta");
  if (meta) meta.textContent = `Characters: ${charCount(text)} | Words: ${wordCount(text)}`;
}

async function saveConversation() {
  const ctx = document.getElementById("context-input").value.trim();
  const tone = chatState.tone;
  const suggestions = chatState.suggestions.filter((s) => s.trim());
  if (!suggestions.length) {
    toast("Generate some suggestions first.", "warning");
    return;
  }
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
  document.getElementById("suggestions-note").textContent = "";
  chatState.suggestions = [];
  chatState.recentReplies = [];
  chatState.replyModerations = [];
  chatState.contextModeration = null;
  chatState.blocked = false;
  renderModerationBanner();
  Object.keys(recheckTimers).forEach((k) => clearTimeout(recheckTimers[k]));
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

// ============ SETTINGS FORM ============
async function loadSettingsForm() {
  const s = await loadSettings(false);
  if (!s) return;
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val;
  };
  set("set-tone", s.default_tone);
  set("set-length", s.default_response_length || "Medium");
  fillModelSelect("set-model", s.ai_model);
  set("set-temperature", s.temperature);
  set("set-style", s.preferred_style);
  set("set-emoji", s.emoji_preference);
  set("set-interval", s.typing_interval);
  set("set-countdown", s.countdown_seconds);
  set("set-theme", s.theme);
  document.getElementById("set-autotype").checked = !!s.autotype_enabled;
  if (window.populateActiveProfileSelect) {
    await window.populateActiveProfileSelect(s.active_profile_id);
  }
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
    const profileSel = document.getElementById("set-active-profile");
    const activeId = profileSel && profileSel.value ? parseInt(profileSel.value, 10) : null;
    const body = {
      default_tone: document.getElementById("set-tone").value,
      default_response_length: document.getElementById("set-length").value,
      ai_model: document.getElementById("set-model").value.trim(),
      temperature: parseFloat(document.getElementById("set-temperature").value) || 0.8,
      preferred_style: document.getElementById("set-style").value,
      emoji_preference: document.getElementById("set-emoji").value,
      active_profile_id: activeId,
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
  name: "My Knowledge Base",
  guidelines:
    "You are helping a freelance customer support specialist communicate with " +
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
    "- NEVER claim to have performed an action you did not actually perform.\n" +
    "- NEVER request passwords, PINs, card numbers, CVVs, or one-time verification codes " +
    "from customers. If credentials are involved, direct them to the provider's official " +
    "support channel instead.\n" +
    "- NEVER ask a customer to 'verify their account' by sharing sensitive data in the chat.",
  frequently_used_phrases: "",
  custom_instructions: "",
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
    set("kb-guidelines", kb.guidelines);
    set("kb-frequent", kb.frequently_used_phrases);
    set("kb-custom", kb.custom_instructions);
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
    guidelines: document.getElementById("kb-guidelines").value,
    frequently_used_phrases: document.getElementById("kb-frequent").value,
    custom_instructions: document.getElementById("kb-custom").value,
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
  if (!confirm("Reset the knowledge base to the default? This overwrites your custom content.")) return;
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val;
  };
  set("kb-name", KB_DEFAULTS.name);
  set("kb-guidelines", KB_DEFAULTS.guidelines);
  set("kb-frequent", KB_DEFAULTS.frequently_used_phrases);
  set("kb-custom", KB_DEFAULTS.custom_instructions);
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