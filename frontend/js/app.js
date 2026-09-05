/* Chatflow Assistant — shared app utilities, API client, navigation. */
"use strict";

const API_BASE = "";

async function api(path, options = {}) {
  const opts = {
    method: options.method || "GET",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  };
  const res = await fetch(`${API_BASE}${path}`, opts);
  let data = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    const detail = data && (data.detail || data.message);
    const msg =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg).join("; ")
          : `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

function toast(message, type = "info", ms = 4000) {
  const wrap = document.getElementById("toast-wrap");
  if (!wrap) return;
  const el = document.createElement("div");
  el.className = `toast ${type === "error" ? "error" : type === "warning" ? "warning" : type === "ok" ? "ok" : ""}`;
  el.textContent = message;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), ms);
}

function charCount(text) {
  return (text || "").length;
}

function wordCount(text) {
  const t = (text || "").trim();
  return t ? t.split(/\s+/).length : 0;
}

function setActiveNav(section) {
  document.querySelectorAll(".nav-link").forEach((a) => {
    a.classList.toggle("active", a.dataset.section === section);
  });
}

function showSection(name) {
  ["dashboard", "conversations", "history", "settings"].forEach((s) => {
    const sec = document.getElementById(`section-${s}`);
    if (sec) sec.classList.toggle("hidden", s !== name);
  });
  setActiveNav(name);
}

function applyTheme(theme) {
  document.body.classList.toggle("light", theme === "light");
}

async function loadSettings(apply = true) {
  try {
    const s = await api("/api/settings");
    if (apply) applyTheme(s.theme);
    return s;
  } catch (e) {
    toast(e.message, "error");
    return null;
  }
}

async function loadStats() {
  try {
    const convs = await api("/api/conversations");
    const el = document.getElementById("stat-conv");
    if (el) el.textContent = convs.length;
    const sugg = document.getElementById("stat-sugg");
    if (sugg) sugg.textContent = convs.reduce((n, c) => n + (c.suggestions_count || 0), 0);
  } catch {
    /* ignore */
  }
}

document.addEventListener("DOMContentLoaded", async () => {
  loadSettings();
  const init = window.initApp;
  if (typeof init === "function") init();
});