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
  ["dashboard", "conversations", "history", "settings", "knowledge"].forEach((s) => {
    const sec = document.getElementById(`section-${s}`);
    if (sec) sec.classList.toggle("hidden", s !== name);
  });
  setActiveNav(name);
}

const THEME_KEY = "chatflow-theme";

function applyTheme(theme) {
  const light = theme === "light";
  const root = document.documentElement;
  root.classList.toggle("light", light);
  document.body.classList.toggle("light", light);
  try {
    localStorage.setItem(THEME_KEY, light ? "light" : "dark");
  } catch {
    /* ignore */
  }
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

function setThemeMeta(theme) {
  let m = document.querySelector('meta[name="theme-color"]');
  if (!m) {
    m = document.createElement("meta");
    m.name = "theme-color";
    document.head.appendChild(m);
  }
  m.content = theme === "light" ? "#f4f5f9" : "#0f1117";
}

document.addEventListener("DOMContentLoaded", async () => {
  loadSettings().then((s) => {
    if (s) setThemeMeta(s.theme);
  });
  const init = window.initApp;
  if (typeof init === "function") init();
});