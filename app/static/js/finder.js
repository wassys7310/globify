/* Study Abroad Finder: one step at a time with progress. Without JavaScript every step is shown
   in one form and still works; this only adds the guided experience. */
(function () {
  "use strict";

  /* ---------- Filter a list of checkboxes (e.g. fields of study) ---------- */
  document.querySelectorAll("[data-choice-filter]").forEach((input) => {
    const grid = document.getElementById(input.dataset.choiceFilter);
    if (!grid) return;
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      grid.querySelectorAll("[data-choice-label]").forEach((label) => {
        label.hidden = q !== "" && !label.dataset.choiceLabel.includes(q) && !label.querySelector("input").checked;
      });
    });
  });

  /* ---------- Sort selects that submit their own form ---------- */
  document.querySelectorAll("[data-autosubmit-self]").forEach((select) => {
    select.addEventListener("change", () => select.form.requestSubmit());
  });

  /* ---------- Results: keep long explanations out of the way on narrow screens ---------- */
  if (window.matchMedia("(max-width: 1024px)").matches) {
    document.querySelectorAll("details[data-collapse-narrow]").forEach((d) => { d.open = false; });
  }

  /* ---------- Wizard ---------- */
  const form = document.querySelector("[data-finder]");
  if (!form) return;
  const steps = Array.from(form.querySelectorAll("[data-step]"));
  const progress = document.querySelector("[data-finder-progress]");
  const back = form.querySelector("[data-step-back]");
  const skip = form.querySelector("[data-step-skip]");
  const next = form.querySelector("[data-step-next]");
  const submit = form.querySelector("[data-step-submit]");
  if (!steps.length || !progress) return;

  form.classList.add("is-stepped");
  progress.hidden = false;
  let current = 0;

  const hasAnswer = (step) => Array.from(step.querySelectorAll("input, select")).some((el) => {
    if (el.type === "checkbox" || el.type === "radio") return el.checked && el.value !== "";
    if (el.type === "search") return false;
    return el.value.trim() !== "" && el.value !== "EUR";
  });

  function show(index, focus) {
    current = Math.max(0, Math.min(index, steps.length - 1));
    steps.forEach((step, i) => { step.hidden = i !== current; });
    const last = current === steps.length - 1;
    const percent = Math.round(((current + 1) / steps.length) * 100);
    progress.querySelector("[data-step-label]").textContent = `Step ${current + 1} of ${steps.length}`;
    progress.querySelector("[data-step-name]").textContent = steps[current].dataset.stepTitle || "";
    progress.querySelector("[data-step-bar]").style.width = `${percent}%`;
    const bar = progress.querySelector('[role="progressbar"]');
    bar.setAttribute("aria-valuenow", String(percent));
    bar.setAttribute("aria-valuetext", `Step ${current + 1} of ${steps.length}: ${steps[current].dataset.stepTitle || ""}`);
    back.hidden = current === 0;
    next.hidden = last;
    skip.hidden = last || hasAnswer(steps[current]);
    submit.hidden = !last;
    if (focus) {
      const legend = steps[current].querySelector("legend");
      legend.setAttribute("tabindex", "-1");
      legend.focus({ preventScroll: true });
      form.scrollIntoView({ block: "start", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }
  }

  back.addEventListener("click", () => show(current - 1, true));
  next.addEventListener("click", () => show(current + 1, true));
  skip.addEventListener("click", () => show(current + 1, true));
  form.addEventListener("change", () => { skip.hidden = current === steps.length - 1 || hasAnswer(steps[current]); });

  // Enter in a text field moves to the next step instead of submitting the whole form early.
  form.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.isComposing) return;
    const el = event.target;
    if (el.tagName === "INPUT" && !["checkbox", "radio", "submit"].includes(el.type) && current < steps.length - 1) {
      event.preventDefault();
      show(current + 1, true);
    }
  });

  // After a server-side validation error (the summary is present), open the step with the first
  // real error. Empty ".form-error" placeholders rendered for every field are ignored.
  const summary = document.getElementById("finder-errors");
  const firstError = summary
    ? Array.from(form.querySelectorAll(".has-error, .form-error")).find((el) => el.classList.contains("has-error") || el.textContent.trim())
    : null;
  const errorStep = firstError ? steps.findIndex((s) => s.contains(firstError)) : -1;
  show(errorStep >= 0 ? errorStep : 0, false);
  if (summary) {
    summary.focus();
    summary.querySelectorAll("a[href^='#']").forEach((link) => {
      link.addEventListener("click", (event) => {
        const target = document.getElementById(link.getAttribute("href").slice(1));
        const index = target ? steps.findIndex((s) => s.contains(target)) : -1;
        if (index >= 0) { event.preventDefault(); show(index, false); target.focus(); }
      });
    });
  }
})();
