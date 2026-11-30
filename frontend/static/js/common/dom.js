export function byId(id, root = document) {
  return root.querySelector(`#${CSS.escape(id)}`);
}

export function qs(selector, root = document) {
  return root.querySelector(selector);
}

export function qsa(selector, root = document) {
  return Array.from(root.querySelectorAll(selector));
}

export function setText(element, text) {
  if (element) {
    element.textContent = String(text);
  }
}

export function setBusy(button, busy, busyText = "") {
  if (!button) {
    return;
  }

  if (busy) {
    if (!button.dataset.idleText) {
      button.dataset.idleText = button.textContent || "";
    }
    button.disabled = true;
    if (busyText) {
      button.textContent = busyText;
    }
    return;
  }

  button.disabled = false;
  if (button.dataset.idleText) {
    button.textContent = button.dataset.idleText;
    delete button.dataset.idleText;
  }
}

export function setFieldError(input, message) {
  if (!input) {
    return;
  }

  const errorElement = document.querySelector(
    `[data-error-for="${input.name}"]`,
  );

  if (message) {
    input.setAttribute("aria-invalid", "true");
    if (errorElement) {
      errorElement.textContent = message;
    }
    return;
  }

  input.removeAttribute("aria-invalid");
  if (errorElement) {
    errorElement.textContent = "";
  }
}

export function clearFieldErrors(form) {
  qsa("[aria-invalid='true']", form).forEach((element) => {
    element.removeAttribute("aria-invalid");
  });

  qsa("[data-error-for]", form).forEach((element) => {
    element.textContent = "";
  });
}

export function setFormError(element, message) {
  if (!element) {
    return;
  }

  if (message) {
    element.textContent = message;
    element.hidden = false;
    return;
  }

  element.textContent = "";
  element.hidden = true;
}

export function isValidEmail(value) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim());
}