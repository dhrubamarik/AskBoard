import { ApiError, request } from "./common/api.js";
import {
  clearFieldErrors,
  isValidEmail,
  setBusy,
  setFieldError,
  setFormError,
} from "./common/dom.js";

const page = document.body.dataset.authPage;
const form = document.querySelector("[data-auth-form]");

if (form && (page === "login" || page === "register")) {
  const formError = form.querySelector("[data-form-error]");
  const submitButton = form.querySelector("[data-submit]");
  const passwordInput = form.querySelector('input[name="password"]');
  const passwordToggle = form.querySelector("[data-password-toggle]");

  let submitting = false;

  if (passwordToggle && passwordInput) {
    passwordToggle.addEventListener("click", () => {
      const isVisible = passwordInput.type === "text";
      passwordInput.type = isVisible ? "password" : "text";
      passwordToggle.textContent = isVisible
        ? "Show password"
        : "Hide password";
      passwordToggle.setAttribute(
        "aria-pressed",
        String(!isVisible),
      );
      passwordInput.focus();
    });
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    if (submitting) {
      return;
    }

    clearFieldErrors(form);
    setFormError(formError, "");

    const nameInput = form.querySelector('input[name="name"]');
    const emailInput = form.querySelector('input[name="email"]');

    const nameValue = nameInput ? nameInput.value.trim() : "";
    const emailValue = emailInput ? emailInput.value.trim() : "";
    const passwordValue = passwordInput ? passwordInput.value : "";

    let hasError = false;

    if (page === "register") {
      if (!nameValue) {
        setFieldError(nameInput, "Enter your name.");
        hasError = true;
      } else if (nameValue.length > 80) {
        setFieldError(
          nameInput,
          "Use a name of 80 characters or fewer.",
        );
        hasError = true;
      }
    }

    if (!emailValue) {
      setFieldError(emailInput, "Enter your email address.");
      hasError = true;
    } else if (!isValidEmail(emailValue)) {
      setFieldError(emailInput, "Enter a valid email address.");
      hasError = true;
    }

    if (!passwordValue) {
      setFieldError(passwordInput, "Enter your password.");
      hasError = true;
    } else if (
      page === "register" &&
      (passwordValue.length < 8 || passwordValue.length > 128)
    ) {
      setFieldError(
        passwordInput,
        "Use between 8 and 128 characters.",
      );
      hasError = true;
    }

    if (hasError) {
      return;
    }

    const endpoint =
      page === "login" ? "/api/auth/login" : "/api/auth/register";

    const payload =
      page === "login"
        ? {
            email: emailValue,
            password: passwordValue,
          }
        : {
            name: nameValue,
            email: emailValue,
            password: passwordValue,
          };

    submitting = true;
    setBusy(
      submitButton,
      true,
      page === "login" ? "Signing in" : "Creating account",
    );

    try {
      await request("POST", endpoint, payload);
      window.location.assign("/");
    } catch (error) {
      if (!(error instanceof ApiError)) {
        setFormError(
          formError,
          "Could not reach the server. Try again.",
        );
        return;
      }

      if (error.code === "email_taken") {
        setFieldError(
          emailInput,
          "An account with this email already exists.",
        );
      } else if (error.code === "invalid_password") {
        setFieldError(passwordInput, error.message);
      } else if (error.code === "invalid_name") {
        setFieldError(nameInput, error.message);
      } else if (error.code === "invalid_credentials") {
        setFormError(formError, error.message);
      } else if (error.code === "too_many_attempts") {
        setFormError(formError, error.message);
      } else if (error.code === "invalid_request") {
        setFormError(
          formError,
          "Check the form and try again.",
        );
      } else {
        setFormError(formError, error.message);
      }
    } finally {
      submitting = false;
      setBusy(submitButton, false);
    }
  });
}