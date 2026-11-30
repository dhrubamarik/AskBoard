import { ApiError, request } from "../common/api.js";
import { setText } from "../common/dom.js";
import { showToast } from "../common/toast.js";
import { initTheme, toggleTheme } from "../common/theme.js";
import { initDatasets } from "./datasets.js";
import { initChat } from "./chat.js";
import { initHistory } from "./history.js";
import { initProfileMenu } from "./profile.js";

initTheme();
initProfileMenu();
initChat();

const userNameElement = document.getElementById("app-user-name");
const signOutButton = document.getElementById("sign-out");
const themeToggle = document.getElementById("theme-toggle");

function updateThemeButton() {
  if (!themeToggle) return;
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  themeToggle.textContent = isDark ? "Light mode" : "Dark mode";
}

if (themeToggle) {
  updateThemeButton();
  themeToggle.addEventListener("click", () => {
    toggleTheme();
    updateThemeButton();
  });
}

async function loadCurrentUser() {
  try {
    const user = await request("GET", "/api/auth/me");
    setText(userNameElement, user.name);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      window.location.assign("/login");
      return;
    }
    showToast("Could not load your account. Refresh the page.", "error");
  }
}

async function handleSignOut() {
  if (!signOutButton) return;

  const idleText = signOutButton.textContent || "Sign out";
  signOutButton.disabled = true;
  signOutButton.textContent = "Signing out";

  try {
    await request("POST", "/api/auth/logout");
    window.location.assign("/login");
  } catch (error) {
    showToast("Could not sign out. Try again.", "error");
    signOutButton.disabled = false;
    signOutButton.textContent = idleText;
  }
}

if (signOutButton) {
  signOutButton.addEventListener("click", handleSignOut);
}

loadCurrentUser();
initDatasets();
initHistory();