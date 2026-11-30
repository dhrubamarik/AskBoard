export function initProfileMenu() {
  const trigger = document.getElementById("profile-trigger");
  const menu = document.getElementById("profile-menu");
  if (!trigger || !menu) return;

  function close() {
    menu.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
  }

  function open() {
    menu.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
  }

  trigger.addEventListener("click", (event) => {
    event.stopPropagation();
    if (menu.hidden) {
      open();
    } else {
      close();
    }
  });

  document.addEventListener("click", (event) => {
    if (menu.hidden) return;
    if (menu.contains(event.target)) return;
    close();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });

  menu.querySelectorAll(".app-profile-item").forEach((item) => {
    if (item.tagName === "A") {
      item.addEventListener("click", close);
    }
  });
}