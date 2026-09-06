/* Chatflow Assistant — safe autotype.

Flow: user clicks "Type Into Chat" → visible 5s countdown → user focuses the
target field → backend types into whatever field is focused → user reviews and
manually sends. ESC or Cancel stops everything. This code NEVER sends a message.
*/
"use strict";

const atModal = {
  el: null,
  title: null,
  subtitle: null,
  countdown: null,
  status: null,
  approveBox: null,
  cancelBtn: null,
  active: false,
  cancelled: false,
  cancelledByUser: false,
  eskeydownHandler: null,
};

function initAutotype() {
  atModal.el = document.getElementById("autotype-modal");
  atModal.title = document.getElementById("at-title");
  atModal.subtitle = document.getElementById("at-subtitle");
  atModal.countdown = document.getElementById("at-countdown");
  atModal.status = document.getElementById("at-status");
  atModal.approveBox = document.getElementById("at-approve");
  atModal.cancelBtn = document.getElementById("at-cancel");

  atModal.cancelBtn.addEventListener("click", () => {
    atModal.cancelled = true;
    atModal.cancelledByUser = true;
    hideAtApprove();
    showAtStatus("Cancelled. Nothing was typed.");
    closeAtModalSoon();
    // Also ask backend to abort any in-flight typing.
    fetch("/api/autotype/cancel", { method: "POST" }).catch(() => {});
  });

  window.startAutotypeWithText = startAutotypeWithText;
}

function openAtModal() {
  atModal.active = true;
  atModal.cancelled = false;
  atModal.cancelledByUser = false;
  hideAtApprove();
  atModal.el.classList.remove("hidden");
}

function hideAtApprove() {
  if (atModal.approveBox) atModal.approveBox.classList.add("hidden");
}

function showAtApprove() {
  if (atModal.approveBox) atModal.approveBox.classList.remove("hidden");
}

function closeAtModalSoon(ms = 800) {
  setTimeout(() => {
    atModal.active = false;
    atModal.el.classList.add("hidden");
  }, ms);
}

function showAtStatus(text) {
  if (atModal.status) atModal.status.textContent = text;
}

function showAtTitle(text) {
  if (atModal.title) atModal.title.textContent = text;
}

function showAtSubtitle(text) {
  if (atModal.subtitle) atModal.subtitle.textContent = text;
}

async function startAutotypeWithText(text) {
  const settings = await loadSettings(false);
  if (!settings || !settings.autotype_enabled) {
    toast(
      "Autotype is disabled. Enable it in Settings (you must do this explicitly).",
      "warning",
      6000
    );
    return;
  }

  // Immediate emergency stop while modal open (covers countdown + typing).
  atModal.eskeydownHandler = (e) => {
    if (e.key === "Escape" && atModal.active) {
      atModal.cancelled = true;
      atModal.cancelledByUser = true;
      showAtStatus("ESC pressed. Stopped.");
      fetch("/api/autotype/cancel", { method: "POST" }).catch(() => {});
      closeAtModalSoon();
    }
  };
  document.addEventListener("keydown", atModal.eskeydownHandler);

  openAtModal();
  showAtTitle("Prepare to type");
  showAtSubtitle("Click into the desired text field before typing starts.");
  showAtStatus("");
  atModal.cancelBtn.classList.remove("hidden");

  const seconds = Math.max(1, settings.countdown_seconds || 5);
  const interval = Math.max(0, parseFloat(settings.typing_interval) || 0.01);

  for (let n = seconds; n >= 1; n--) {
    if (atModal.cancelled) {
      cleanupAtEscape();
      return;
    }
    atModal.countdown.textContent = n;
    await sleep(1000);
  }

  if (atModal.cancelled) {
    cleanupAtEscape();
    return;
  }

  showAtTitle("Typing…");
  showAtSubtitle("Do not switch the focused window.");
  showAtStatus('');
  atModal.countdown.textContent = "…";
  atModal.cancelBtn.classList.add("hidden");

  try {
    const res = await api("/api/autotype/type", {
      method: "POST",
      body: { text, countdown_seconds: 0, interval },
    });
    if (res.cancelled) {
      hideAtApprove();
      showAtTitle("Typing stopped");
      showAtSubtitle("The text may be incomplete. Review the chat field before deciding.");
      showAtStatus(res.message || "Typing stopped before it finished.");
      toast("Typing stopped — the text may be incomplete. Please review.", "warning");
    } else {
      showAtTitle("Typed — awaiting your approval to send");
      showAtSubtitle("The message is now in the chat field and ready for review.");
      showAtStatus("It was NOT sent automatically.");
      showAtApprove();
      toast("Message typed into the chat — awaiting your approval to send.", "ok", 8000);
    }
  } catch (e) {
    hideAtApprove();
    showAtStatus(e.message);
    showAtTitle("Autotype error");
    showAtSubtitle("Nothing was sent. Review the error below.");
    toast(e.message, "error", 7000);
  }

  cleanupAtEscape();
  setTimeout(() => {
    atModal.active = false;
    atModal.el.classList.add("hidden");
  }, 4000);
}

function cleanupAtEscape() {
  if (atModal.eskeydownHandler) {
    document.removeEventListener("keydown", atModal.eskeydownHandler);
    atModal.eskeydownHandler = null;
  }
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

// ESC also stops countdown even if modal wasn't interacted with.
document.addEventListener("DOMContentLoaded", initAutotype);