let toastRegion = null;

function ensureToastRegion() {
  if (toastRegion) {
    return toastRegion;
  }

  toastRegion = document.createElement("div");
  toastRegion.className = "ui-toast-region";
  toastRegion.setAttribute("aria-live", "polite");
  toastRegion.setAttribute("aria-atomic", "true");
  document.body.appendChild(toastRegion);

  return toastRegion;
}

export function showToast(message, type = "success", timeout = 4000) {
  const region = ensureToastRegion();
  const toast = document.createElement("div");
  const variant = type === "error" ? "error" : "success";

  toast.className = `ui-toast ui-toast--${variant}`;
  toast.setAttribute("role", variant === "error" ? "alert" : "status");
  toast.textContent = message;

  region.appendChild(toast);
  window.setTimeout(() => {
    toast.remove();
  }, timeout);
}