/* Client-side validation and submit loading states.
   Server-side validation (WTForms) always runs too; this only improves feedback. */
(function () {
  "use strict";

  function errorSlot(input) {
    return document.getElementById(`${input.id}-error`);
  }

  function messageFor(input) {
    const v = input.validity;
    const label = input.closest(".form-group")?.querySelector(".form-label")?.textContent.replace("*", "").trim() || "This field";
    if (v.valueMissing) return input.type === "checkbox" ? "Please confirm to continue." : `${label} is required.`;
    if (v.typeMismatch && input.type === "email") return "Enter a valid email address.";
    if (v.tooShort) return `Use at least ${input.minLength} characters.`;
    if (v.tooLong) return `Use at most ${input.maxLength} characters.`;
    if (v.rangeUnderflow || v.rangeOverflow || v.badInput) return `Enter a valid ${label.toLowerCase()}.`;
    if (v.patternMismatch) return `Check the format of ${label.toLowerCase()}.`;
    if (v.customError) return input.validationMessage;
    return "";
  }

  function validateField(input) {
    if (!input.id || input.type === "hidden") return true;
    input.setCustomValidity("");
    if (input.dataset.match) {
      const other = document.querySelector(input.dataset.match);
      if (other && input.value && input.value !== other.value) input.setCustomValidity("Passwords do not match.");
    }
    const message = input.checkValidity() ? "" : messageFor(input);
    const slot = errorSlot(input);
    input.setAttribute("aria-invalid", message ? "true" : "false");
    input.closest(".form-group")?.classList.toggle("has-error", Boolean(message));
    if (slot) { slot.textContent = message; slot.hidden = !message; }
    return !message;
  }

  function setLoading(button, loading) {
    if (!button) return;
    button.disabled = loading;
    button.classList.toggle("is-loading", loading);
    button.setAttribute("aria-busy", String(loading));
  }
  window.Globify = window.Globify || {};
  window.Globify.setLoading = setLoading;

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("form[data-validate]").forEach((form) => {
      const fields = [...form.querySelectorAll("input, select, textarea")].filter((f) => f.type !== "hidden");

      fields.forEach((field) => {
        field.addEventListener("blur", () => { if (field.value) validateField(field); });
        field.addEventListener("input", () => { if (field.getAttribute("aria-invalid") === "true") validateField(field); });
        field.addEventListener("change", () => { if (field.type === "checkbox") validateField(field); });
      });

      form.addEventListener("submit", (event) => {
        const invalid = fields.filter((f) => !validateField(f));
        if (invalid.length) {
          event.preventDefault();
          invalid[0].focus();
          return;
        }
        setLoading(form.querySelector('[type="submit"]'), true);
      });
    });

    // Re-enable buttons if the user navigates back to a cached page.
    window.addEventListener("pageshow", () => document.querySelectorAll(".btn.is-loading").forEach((b) => setLoading(b, false)));
  });
})();
