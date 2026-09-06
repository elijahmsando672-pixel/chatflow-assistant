/* Chatflow Assistant — Writing Profiles management UI.
Profiles are stored locally and contain no credentials, tokens or platform data.
Only one profile is active at a time. */
"use strict";

const COMM_STYLES = ["friendly", "professional", "casual", "warm", "concise"];
const PROFILE_TONES = [
  "Natural",
  "Friendly",
  "Professional",
  "Casual",
  "Warm",
  "Concise",
  "Conversational",
  "Short",
];

let profilesCache = [];
let editingProfile = null;

async function loadProfiles() {
  try {
    const list = await api("/api/profiles");
    profilesCache = list;
    renderProfileList(list);
    if (editingProfile) {
      const fresh = list.find((p) => p.id === editingProfile.id);
      if (fresh) {
        await loadProfileEditor(fresh.id);
      } else {
        editingProfile = null;
        showProfileEmptyState();
      }
    }
    const active = list.find((p) => p.is_active);
    if (!editingProfile && active) {
      await loadProfileEditor(active.id);
    } else if (!editingProfile && list.length) {
      await loadProfileEditor(list[0].id);
    } else if (!editingProfile && !list.length) {
      showProfileEmptyState();
    }
  } catch (e) {
    toast(e.message, "error");
  }
}

function renderProfileList(list) {
  const el = document.getElementById("profile-list");
  el.innerHTML = "";
  if (!list.length) {
    el.innerHTML = '<div class="empty-state small">No profiles yet. Create one below.</div>';
    return;
  }
  list.forEach((p) => {
    const item = document.createElement("div");
    item.className = "profile-item" + (editingProfile && editingProfile.id === p.id ? " sel" : "");
    const main = document.createElement("div");
    main.className = "profile-item-main";
    const name = document.createElement("div");
    name.className = "profile-item-name";
    name.textContent = p.name;
    const role = document.createElement("div");
    role.className = "profile-item-role";
    role.textContent = p.role || "No role";
    main.append(name, role);
    item.appendChild(main);
    if (p.is_active) {
      const pill = document.createElement("span");
      pill.className = "pill active-pill";
      pill.textContent = "ACTIVE";
      item.appendChild(pill);
    }
    item.addEventListener("click", () => loadProfileEditor(p.id));
    el.appendChild(item);
  });
}

async function loadProfileEditor(id) {
  try {
    const p = await api(`/api/profiles/${id}`);
    editingProfile = p;
    fillProfileForm(p);
    renderProfileList(profilesCache);
  } catch (e) {
    toast(e.message, "error");
  }
}

function fillProfileForm(p) {
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val ?? "";
  };
  set("pf-name", p.name);
  set("pf-role", p.role);
  set("pf-description", p.description);
  fillIntoSelect("pf-commstyle", COMM_STYLES, p.communication_style);
  fillIntoSelect("pf-tone", PROFILE_TONES, p.preferred_tone);
  set("pf-minlen", p.min_reply_length);
  set("pf-maxlen", p.max_reply_length);
  set("pf-topics-discuss", p.topics_can_discuss);
  set("pf-topics-avoid", p.topics_to_avoid);
  set("pf-instructions", p.custom_instructions);
  set("pf-examples", p.example_replies);
  set("pf-greeting", p.greeting_preference);
  set("pf-closing", p.closing_preference);
  const meta = document.getElementById("pf-meta");
  if (meta) {
    const created = new Date(p.created_at).toLocaleString();
    const updated = new Date(p.updated_at).toLocaleString();
    meta.textContent = `Created ${created} · Updated ${updated}`;
  }
  const status = document.getElementById("pf-status");
  if (status) status.textContent = "";
  const delBtn = document.getElementById("btn-pf-delete");
  if (delBtn) delBtn.disabled = false;
  const actBtn = document.getElementById("btn-pf-activate");
  if (actBtn) {
    actBtn.disabled = !!p.is_active;
    actBtn.textContent = p.is_active ? "Active ✓" : "Activate";
  }
}

function fillIntoSelect(selectId, list, value) {
  const el = document.getElementById(selectId);
  if (!el) return;
  const exists = [...el.options].some((o) => o.value === value);
  if (!exists) {
    const opt = document.createElement("option");
    opt.value = value;
    opt.textContent = value;
    el.appendChild(opt);
  }
  el.value = value;
}

function showProfileEmptyState() {
  editingProfile = null;
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val ?? "";
  };
  set("pf-name", "");
  set("pf-role", "");
  set("pf-description", "");
  fillIntoSelect("pf-commstyle", COMM_STYLES, "friendly");
  fillIntoSelect("pf-tone", PROFILE_TONES, "Friendly");
  set("pf-minlen", 10);
  set("pf-maxlen", 500);
  set("pf-topics-discuss", "");
  set("pf-topics-avoid", "");
  set("pf-instructions", "");
  set("pf-examples", "");
  set("pf-greeting", "");
  set("pf-closing", "");
  const meta = document.getElementById("pf-meta");
  if (meta) meta.textContent = "";
  const status = document.getElementById("pf-status");
  if (status) status.textContent = "No profile selected.";
  const delBtn = document.getElementById("btn-pf-delete");
  if (delBtn) delBtn.disabled = true;
  const actBtn = document.getElementById("btn-pf-activate");
  if (actBtn) {
    actBtn.disabled = true;
    actBtn.textContent = "Activate";
  }
}

function collectProfileForm() {
  return {
    name: document.getElementById("pf-name").value.trim(),
    role: document.getElementById("pf-role").value.trim(),
    description: document.getElementById("pf-description").value,
    communication_style: document.getElementById("pf-commstyle").value,
    preferred_tone: document.getElementById("pf-tone").value,
    topics_can_discuss: document.getElementById("pf-topics-discuss").value,
    topics_to_avoid: document.getElementById("pf-topics-avoid").value,
    custom_instructions: document.getElementById("pf-instructions").value,
    example_replies: document.getElementById("pf-examples").value,
    greeting_preference: document.getElementById("pf-greeting").value,
    closing_preference: document.getElementById("pf-closing").value,
    min_reply_length: parseInt(document.getElementById("pf-minlen").value, 10) || 10,
    max_reply_length: parseInt(document.getElementById("pf-maxlen").value, 10) || 500,
  };
}

async function newProfile() {
  editingProfile = null;
  renderProfileList(profilesCache);
  const set = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val ?? "";
  };
  set("pf-name", "");
  set("pf-role", "");
  set("pf-description", "");
  fillIntoSelect("pf-commstyle", COMM_STYLES, "friendly");
  fillIntoSelect("pf-tone", PROFILE_TONES, "Friendly");
  set("pf-minlen", 10);
  set("pf-maxlen", 500);
  set("pf-topics-discuss", "");
  set("pf-topics-avoid", "");
  set("pf-instructions", "");
  set("pf-examples", "");
  set("pf-greeting", "");
  set("pf-closing", "");
  const meta = document.getElementById("pf-meta");
  if (meta) meta.textContent = "Creating a new profile.";
  const status = document.getElementById("pf-status");
  if (status) status.textContent = "";
  const delBtn = document.getElementById("btn-pf-delete");
  if (delBtn) delBtn.disabled = true;
  const actBtn = document.getElementById("btn-pf-activate");
  if (actBtn) {
    actBtn.disabled = true;
    actBtn.textContent = "Activate";
  }
  document.getElementById("pf-name").focus();
}

async function saveProfile() {
  const data = collectProfileForm();
  if (!data.name) {
    toast("Profile name is required.", "warning");
    document.getElementById("pf-name").focus();
    return;
  }
  const status = document.getElementById("pf-status");
  try {
    if (editingProfile) {
      await api(`/api/profiles/${editingProfile.id}`, { method: "PUT", body: data });
      if (status) status.textContent = "Saved.";
      toast("Profile updated.", "ok");
    } else {
      const created = await api("/api/profiles", { method: "POST", body: data });
      editingProfile = created;
      toast("Profile created.", "ok");
      if (status) status.textContent = "Saved.";
    }
    await loadProfiles();
  } catch (e) {
    toast(e.message, "error");
  }
}

async function duplicateProfile() {
  if (!editingProfile) {
    toast("Save a profile first, then duplicate.", "warning");
    return;
  }
  try {
    const copy = await api(`/api/profiles/${editingProfile.id}/duplicate`, { method: "POST" });
    toast("Profile duplicated.", "ok");
    await loadProfiles();
    await loadProfileEditor(copy.id);
  } catch (e) {
    toast(e.message, "error");
  }
}

async function activateProfile() {
  if (!editingProfile || editingProfile.is_active) return;
  try {
    const act = await api(`/api/profiles/${editingProfile.id}/activate`, { method: "POST" });
    toast(`"${act.name}" is now active.`, "ok");
    await loadProfiles();
    if (window.populateActiveProfileSelect) {
      await window.populateActiveProfileSelect(act.id);
    }
  } catch (e) {
    toast(e.message, "error");
  }
}

async function resetProfile() {
  if (!editingProfile) return;
  if (!confirm(`Reset "${editingProfile.name}" to the generic defaults?`)) return;
  try {
    await api(`/api/profiles/${editingProfile.id}/reset`, { method: "POST" });
    toast("Profile reset to defaults — review and save.", "warning", 6000);
    await loadProfileEditor(editingProfile.id);
  } catch (e) {
    toast(e.message, "error");
  }
}

async function deleteProfile() {
  if (!editingProfile) return;
  if (!confirm(`Delete profile "${editingProfile.name}"? This cannot be undone.`)) return;
  try {
    await api(`/api/profiles/${editingProfile.id}`, { method: "DELETE" });
    toast("Profile deleted.", "ok");
    editingProfile = null;
    await loadProfiles();
    if (window.populateActiveProfileSelect) {
      await window.populateActiveProfileSelect(null);
    }
  } catch (e) {
    toast(e.message, "error");
  }
}

async function populateActiveProfileSelect(activeId) {
  const el = document.getElementById("set-active-profile");
  if (!el) return;
  try {
    const list = profilesCache.length ? profilesCache : await api("/api/profiles");
    profilesCache = list;
    el.innerHTML = "";
    list.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.name;
      el.appendChild(opt);
    });
    if (activeId && list.some((p) => p.id === activeId)) {
      el.value = String(activeId);
    } else if (list.length) {
      el.value = String(list[0].id);
    }
    return el.value ? parseInt(el.value, 10) : null;
  } catch (e) {
    toast(e.message, "error");
    return null;
  }
}

window.populateActiveProfileSelect = populateActiveProfileSelect;

document.addEventListener("DOMContentLoaded", () => {
  const bind = (id, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("click", fn);
  };
  bind("btn-new-profile", newProfile);
  bind("btn-pf-save", saveProfile);
  bind("btn-pf-duplicate", duplicateProfile);
  bind("btn-pf-activate", activateProfile);
  bind("btn-pf-reset", resetProfile);
  bind("btn-pf-delete", deleteProfile);
  if (!window.initHistory) {
    refreshStats();
  }
});