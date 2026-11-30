import { ApiError, request } from "../common/api.js";
import { initTheme, toggleTheme } from "../common/theme.js";

initTheme();

const passwordForm = document.getElementById("password-form");
const passwordStatus = document.getElementById("password-status");
const currentPassword = document.getElementById("current-password");
const newPassword = document.getElementById("new-password");
const confirmPassword = document.getElementById("confirm-password");

const themeInputs = document.querySelectorAll('input[name="theme"]');

const deleteForm = document.getElementById("delete-form");
const deletePassword = document.getElementById("delete-password");
const deleteConfirm = document.getElementById("delete-confirm");
const deleteButton = document.getElementById("delete-button");
const deleteStatus = document.getElementById("delete-status");

function setStatus(element, message, kind) {
  if (!element) return;
  element.textContent = message;
  element.className = "settings-status";
  if (kind) element.classList.add(`is-${kind}`);
}

function currentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark"
    ? "dark"
    : "light";
}

function syncThemeInputs() {
  const theme = currentTheme();
  themeInputs.forEach((input) => {
    input.checked = input.value === theme;
  });
}

themeInputs.forEach((input) => {
  input.addEventListener("change", () => {
    if (!input.checked) return;
    if (currentTheme() !== input.value) toggleTheme();
    syncThemeInputs();
  });
});

if (passwordForm) {
  passwordForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const current = currentPassword.value;
    const next = newPassword.value;
    const again = confirmPassword.value;

    if (next.length < 8) {
      setStatus(passwordStatus, "Use at least 8 characters.", "error");
      return;
    }
    if (next !== again) {
      setStatus(passwordStatus, "The new passwords do not match.", "error");
      return;
    }

    try {
      await request("POST", "/api/account/password", {
        current_password: current,
        new_password: next,
      });
      passwordForm.reset();
      setStatus(passwordStatus, "Password changed.", "ok");
    } catch (error) {
      const message = error instanceof ApiError
        ? (error.detail?.message || "Could not change your password.")
        : "Could not change your password.";
      setStatus(passwordStatus, message, "error");
    }
  });
}

if (deleteConfirm && deleteButton) {
  deleteConfirm.addEventListener("change", () => {
    deleteButton.disabled = !deleteConfirm.checked;
  });
}

if (deleteForm) {
  deleteForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!deleteConfirm.checked) return;

    const typed = window.prompt("Type DELETE to confirm account deletion.");
    if (typed !== "DELETE") {
      setStatus(deleteStatus, "Deletion cancelled.", "error");
      return;
    }

    deleteButton.disabled = true;
    try {
      await request("POST", "/api/account/delete", {
        password: deletePassword.value,
      });
      window.location.assign("/login");
    } catch (error) {
      const message = error instanceof ApiError
        ? (error.detail?.message || "Could not delete the account.")
        : "Could not delete the account.";
      setStatus(deleteStatus, message, "error");
      deleteButton.disabled = false;
    }
  });
}

syncThemeInputs();