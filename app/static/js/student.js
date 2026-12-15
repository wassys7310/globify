/* Student workspace: roadmap ticks without a page reload, and the shortlist compare selection. */
(function () {
  "use strict";
  const SP = window.Globify || {};

  /* ---------- Roadmap ---------- */
  document.querySelectorAll("form[data-roadmap-form]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      if (!SP.api) return;
      event.preventDefault();
      const item = form.closest("[data-roadmap-item]");
      const button = form.querySelector("button");
      const input = form.elements.complete;
      const complete = input.value === "1";
      button.disabled = true;
      try {
        const data = await SP.api(form.action, { method: "POST", body: { complete } });
        const index = Array.from(item.parentElement.children).indexOf(item) + 1;
        const title = item.querySelector(".roadmap-title").textContent;
        item.classList.toggle("is-done", data.complete);
        item.querySelector(".roadmap-marker").innerHTML = data.complete
          ? '<svg class="icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12 5 5L20 7"/></svg>'
          : String(index);
        item.querySelector(".roadmap-hint")?.remove();
        input.value = data.complete ? "0" : "1";
        button.className = "btn btn-sm " + (data.complete ? "btn-ghost" : "btn-secondary");
        button.setAttribute("aria-pressed", String(data.complete));
        button.innerHTML = (data.complete ? "Mark as not done" : "Mark as done") + `<span class="visually-hidden">: ${title}</span>`;
        document.querySelectorAll("[data-roadmap-percent]").forEach((el) => { el.textContent = data.percent; });
        const bar = document.querySelector("[data-roadmap-bar] .progress");
        if (bar) {
          bar.setAttribute("aria-valuenow", data.percent);
          bar.querySelector(".progress-fill").style.width = data.percent + "%";
        }
      } catch (error) {
        SP.toast?.(error.message || "Could not update the roadmap.", "danger");
      } finally {
        button.disabled = false;
      }
    });
  });

  /* ---------- Compare selection on the shortlist ---------- */
  const compareForm = document.querySelector("form[data-compare-form]");
  if (compareForm) {
    const max = Number(compareForm.dataset.max) || 4;
    const checks = Array.from(document.querySelectorAll("[data-compare-check]"));
    const countEl = document.querySelector("[data-compare-count]");
    const submit = document.querySelector("[data-compare-submit]");
    const update = () => {
      const selected = checks.filter((c) => c.checked).length;
      if (countEl) countEl.textContent = `${selected} selected`;
      checks.forEach((c) => { c.disabled = !c.checked && selected >= max; });
      if (submit) submit.disabled = selected < 2;
    };
    checks.forEach((c) => c.addEventListener("change", update));
    update();
  }

  /* ---------- Tasks: tick without reloading ---------- */
  document.querySelectorAll("form[data-task-toggle]").forEach((form) => {
    form.addEventListener("submit", async (event) => {
      if (!SP.api) return;
      event.preventDefault();
      const row = form.closest("[data-task-row]");
      const button = form.querySelector("button");
      const input = form.elements.status;
      button.disabled = true;
      try {
        const data = await SP.api(form.action, { method: "POST", body: { status: input.value } });
        row.classList.toggle("is-done", data.done);
        if (data.done) row.classList.remove("is-overdue");
        input.value = data.done ? "todo" : "done";
        const title = row.querySelector(".task-title").textContent;
        button.setAttribute("aria-pressed", String(data.done));
        button.setAttribute("aria-label", `${data.done ? "Mark as not done" : "Mark as done"}: ${title}`);
        SP.toast(data.done ? "Task completed." : "Task reopened.", "success");
      } catch (error) {
        SP.toast?.(error.message || "Could not update the task.", "danger");
      } finally {
        button.disabled = false;
      }
    });
  });

  /* ---------- Upload dropzone and client-side file checks ---------- */
  const ALLOWED = ["pdf", "jpg", "jpeg", "png", "doc", "docx"];
  function checkFile(input) {
    const file = input.files && input.files[0];
    if (!file) return "";
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    const maxMb = Number(input.dataset.maxMb) || 10;
    if (!ALLOWED.includes(ext)) return "Upload a PDF, JPG, PNG, DOC or DOCX file.";
    if (file.size === 0) return "That file is empty.";
    if (file.size > maxMb * 1024 * 1024) return `Files can be up to ${maxMb} MB.`;
    return "";
  }

  document.querySelectorAll('input[type="file"][data-max-mb]').forEach((input) => {
    input.addEventListener("change", () => {
      const message = checkFile(input);
      input.setCustomValidity(message);
      const zone = input.closest("[data-dropzone]");
      if (zone) {
        const name = zone.querySelector("[data-dropzone-name]");
        const error = zone.querySelector(".form-error");
        const file = input.files[0];
        if (name) name.textContent = file ? file.name : "";
        zone.classList.toggle("has-file", Boolean(file) && !message);
        zone.classList.toggle("has-error", Boolean(message));
        if (error) { error.textContent = message; error.hidden = !message; }
        const title = zone.closest("form")?.querySelector('input[name="title"]');
        if (file && title && !title.value) title.value = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
      } else if (message) {
        SP.toast?.(message, "danger");
        input.value = "";
      }
    });
  });

  document.querySelectorAll("[data-dropzone]").forEach((zone) => {
    const input = zone.querySelector('input[type="file"]');
    ["dragenter", "dragover"].forEach((type) => zone.addEventListener(type, (e) => {
      e.preventDefault(); zone.classList.add("is-dragging");
    }));
    ["dragleave", "drop"].forEach((type) => zone.addEventListener(type, (e) => {
      e.preventDefault(); zone.classList.remove("is-dragging");
    }));
    zone.addEventListener("drop", (e) => {
      if (!e.dataTransfer.files.length) return;
      input.files = e.dataTransfer.files;
      input.dispatchEvent(new Event("change"));
    });
  });
})();
