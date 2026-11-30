export function initTheme() {
  const saved = localStorage.getItem("askboard-theme");
  if (saved === "dark" || (!saved && window.matchMedia("(prefers-color-scheme: dark)").matches)) {
    document.documentElement.setAttribute("data-theme", "dark");
  }
}

export function toggleTheme() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  if (isDark) {
    document.documentElement.removeAttribute("data-theme");
    localStorage.setItem("askboard-theme", "light");
    return "light";
  } else {
    document.documentElement.setAttribute("data-theme", "dark");
    localStorage.setItem("askboard-theme", "dark");
    return "dark";
  }
}