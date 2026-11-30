import { ApiError, request } from "../common/api.js";
import { initTheme } from "../common/theme.js";

initTheme();

const nameInput = document.getElementById("profile-name");
const emailValue = document.getElementById("profile-email");
const form = document.getElementById("profile-form");
const statusElement = document.getElementById("profile-status");
const signOutButton = document.getElementById("profile-sign-out");

function setStatus(message, kind) {
  if (!statusElement) return;
  statusElement.textContent = message;
  statusElement.className = "settings-status";
  if (kind) statusElement.classList.add(`is-${kind}`);
}

async function loadUser() {
  try {
    const user = await request("GET", "/api/auth/me");
    if (nameInput) nameInput.value = user.name || "";
    if (emailValue) emailValue.textContent = user.email || "";
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      window.location.assign("/login");
    }
  }
}

if (form) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = (nameInput.value || "").trim();
    if (!name) {
      setStatus("Enter a name.", "error");
      return;
    }
    try {
      await request("PATCH", "/api/account/profile", { name });
      setStatus("Name saved.", "ok");
    } catch (error) {
      const message = error instanceof ApiError
        ? (error.detail?.message || "Could not save your name.")
        : "Could not save your name.";
      setStatus(message, "error");
    }
  });
}

if (signOutButton) {
  signOutButton.addEventListener("click", async () => {
    signOutButton.disabled = true;
    try {
      await request("POST", "/api/auth/logout");
      window.location.assign("/login");
    } catch (error) {
      signOutButton.disabled = false;
      setStatus("Could not sign out. Try again.", "error");
    }
  });
}

loadUser();