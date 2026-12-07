// rapidselector-configurator: the toast (as velo-supervisor's showToast, 6 s with a progress bar), dialogs and copy
// buttons. No framework: htmx does the requests.
"use strict";

let toastTimer = null;
let toastCountdown = null;

function showToast(message, kind = "success") {
  if (kind === true || kind === "true" || kind === "True") kind = "success";
  if (kind === false || kind === "false" || kind === "False") kind = "error";
  const toast = document.getElementById("messageToast");
  const progressBar = document.getElementById("toastProgressBar");
  toast.classList.remove("warning", "error");
  if (kind !== "success") toast.classList.add(kind);
  document.getElementById("toastTitle").textContent =
    kind === "warning" ? "Warning" : kind === "error" ? "Error" : "Success";
  document.getElementById("toastMessage").textContent = message;
  // Shown again, so it is the newest in the top layer: above a dialog opened since.
  if (toast.matches(":popover-open")) toast.hidePopover();
  toast.showPopover();

  clearTimeout(toastTimer);
  clearInterval(toastCountdown);
  const total = 6000, interval = 10;
  let remaining = total;
  progressBar.style.width = "100%";
  toastCountdown = setInterval(() => {
    remaining -= interval;
    progressBar.style.width = `${Math.max(0, remaining / total * 100)}%`;
    if (remaining <= 0) clearInterval(toastCountdown);
  }, interval);
  toastTimer = setTimeout(hideToast, total);
}

function hideToast() {
  clearInterval(toastCountdown);
  const toast = document.getElementById("messageToast");
  if (toast.matches(":popover-open")) toast.hidePopover();
}

// The server sends HX-Trigger: {"toast": {"message": ..., "kind": "success" | "warning" | "error"}}.
document.body.addEventListener("toast", (event) => showToast(event.detail.message, event.detail.kind));

// Copy buttons. navigator.clipboard needs HTTPS or localhost; on the LAN over http the old way still works,
// with a field next to the button: an open modal dialog makes the rest of the page inert.
function copyText(text, near) {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  near.after(area);
  area.select();
  const ok = document.execCommand("copy");
  area.remove();
  return ok ? Promise.resolve() : Promise.reject(new Error("copy refused"));
}

document.addEventListener("click", (event) => {
  const copy = event.target.closest("[data-copy]");
  if (copy) {
    copyText(copy.dataset.copy, copy).then(
      () => showToast(copy.dataset.copied || "Copied.", "success"),
      () => showToast("Could not copy: select the text and copy it by hand.", "error"));
  }
  const close = event.target.closest("[data-close-dialog]");
  if (close) close.closest("dialog").close();
});

// A dialog's content arrives by htmx into <dialog id="dialog">; open it once it is there.
document.body.addEventListener("htmx:afterSwap", (event) => {
  const dialog = document.getElementById("dialog");
  if (event.detail.target === dialog && dialog.innerHTML.trim() && !dialog.open) {
    dialog.showModal();
    dialog.focus(); // the dialog itself, not its close button (no focus ring on open, as the mockups)
  }
});

// After a save the server sends HX-Trigger-After-Swap: {"closeDialog": true} with the refreshed page.
document.body.addEventListener("closeDialog", () => {
  const dialog = document.getElementById("dialog");
  if (dialog.open) dialog.close();
  dialog.innerHTML = "";
});
// A closed dialog is emptied, so a key shown once does not stay in the page.
document.getElementById("dialog")?.addEventListener("close", (event) => { event.target.innerHTML = ""; });
