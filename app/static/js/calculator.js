/* Cost & budget planner: dependent country > university > program menus and live results. The arithmetic lives on the
   server only (services/budget.py); this script asks for the same results the form would show. Without JavaScript the
   form still works with the Calculate button. */
(function () {
  "use strict";
  const form = document.querySelector("[data-calculator]");
  if (!form) return;
  const { country, university, program, currency, duration } = form.elements;
  const status = document.querySelector("[data-budget-status]");
  const loginLink = document.querySelector("[data-login-link]");
  let timer = null;
  let request = null;

  function query() {
    const params = new URLSearchParams();
    new FormData(form).forEach((value, key) => { if (value !== "" && key !== "csrf_token") params.append(key, value); });
    return params;
  }

  async function refresh() {
    request?.abort();
    request = new AbortController();
    const params = query();
    if (loginLink) {
      const next = `${form.getAttribute("action")}?${params}`;
      loginLink.href = `${loginLink.getAttribute("href").split("?")[0]}?${new URLSearchParams({ next })}`;
    }
    params.set("partial", "1");
    try {
      const response = await fetch(`${form.action}?${params}`, { signal: request.signal, credentials: "same-origin" });
      if (!response.ok) throw new Error(String(response.status));
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      ["budget-summary", "budget-details"].forEach((id) => {
        const fresh = page.getElementById(id);
        if (fresh) document.getElementById(id).replaceChildren(...fresh.childNodes);
      });
      status.textContent = Array.from(document.querySelectorAll("#budget-summary .verdict strong")).map((el) => el.textContent).join(". ");
    } catch (error) {
      if (error.name !== "AbortError") status.textContent = "The estimate could not be updated. Press Calculate to try again.";
    }
  }

  function schedule(delay) {
    clearTimeout(timer);
    timer = setTimeout(refresh, delay);
  }

  function fill(select, items, emptyLabel) {
    select.replaceChildren(new Option(emptyLabel, ""));
    items.forEach((item) => {
      const option = new Option(item.label, item.id);
      if (item.months) option.dataset.months = item.months;
      select.add(option);
    });
  }

  async function loadOptions(level) {
    fill(program, [], university.value ? "Any program" : "Choose a university first");
    if (level === "country") fill(university, [], country.value ? "Any university" : "Choose a country first");
    const params = new URLSearchParams({ country: country.value, university: university.value });
    const asked = params.toString();
    try {
      const response = await fetch(`${form.dataset.optionsUrl}?${asked}`, { credentials: "same-origin" });
      if (!response.ok) throw new Error(String(response.status));
      const data = await response.json();
      if (asked !== new URLSearchParams({ country: country.value, university: university.value }).toString()) return;
      if (level === "country") {
        fill(university, data.universities, country.value ? "Any university" : "Choose a country first");
        currency.options[0].textContent = `Destination currency (${data.currency || "EUR"})`;
      }
      fill(program, data.programs, university.value ? "Any program" : "Choose a university first");
    } catch (error) {
      status.textContent = "The list could not be loaded. Press Calculate to load it.";
    }
  }

  /* A slider under an amount, once there is an amount to start from: what the student typed, or the listed figure in the
     placeholder. It only writes into the number field, so the server still does the arithmetic. No figure, no slider:
     a scale from nowhere would suggest a cost. */
  function slider(input) {
    const start = Number(input.value || input.placeholder);
    let range = input.parentElement.querySelector(".amount-slider");
    if (!(start > 0)) { range?.remove(); return; }
    if (!range) {
      range = document.createElement("input");
      range.type = "range";
      range.className = "amount-slider";
      range.min = "0";
      range.setAttribute("aria-label", `Adjust: ${form.querySelector(`label[for="${input.id}"]`).textContent.trim().replace(/\s+/g, " ")}`);
      range.addEventListener("input", () => {
        input.value = range.value;
        input.dispatchEvent(new Event("input", { bubbles: true }));
      });
      input.after(range);
    }
    if (document.activeElement === range) return;
    const size = 10 ** Math.max(0, Math.floor(Math.log10(start)));
    range.max = String(Math.ceil((start * 2) / size) * size);
    range.step = String(Math.max(1, size / 20));
    range.value = String(start);
  }
  const amounts = Array.from(form.querySelectorAll('[id^="calc-"][type="number"], #plan-budget'));
  amounts.forEach(slider);

  form.addEventListener("input", (event) => { if (event.target.tagName !== "INPUT") return; if (amounts.includes(event.target)) slider(event.target); schedule(350); });
  form.addEventListener("change", async (event) => {
    const target = event.target;
    if (target === country || target === university) {
      duration.placeholder = "";
      await loadOptions(target === country ? "country" : "university");
    } else if (target === program) {
      duration.placeholder = program.selectedOptions[0]?.dataset.months || "";
    }
    if (target.tagName !== "SELECT") return;
    schedule(0);
    // A new place, currency or housing type also changes the listed figures shown next to each field.
    if ([country, university, program, currency, form.elements.accommodation].includes(target)) hints();
  });

  /* Field hints and placeholders come from the server too: take them from a fresh copy of the form. */
  async function hints() {
    try {
      const response = await fetch(`${form.action}?${query()}`, { credentials: "same-origin" });
      if (!response.ok) return;
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      form.querySelectorAll("input.input").forEach((input) => {
        const fresh = input.id && page.getElementById(input.id);
        if (!fresh) return;
        input.placeholder = fresh.placeholder;
        if (amounts.includes(input)) slider(input);
        const help = document.getElementById(`${input.id}-help`);
        const freshHelp = page.getElementById(`${input.id}-help`);
        if (help && freshHelp) help.textContent = freshHelp.textContent;
        else if (help) help.remove();
        else if (freshHelp) { input.after(freshHelp); input.setAttribute("aria-describedby", freshHelp.id); }
      });
    } catch (error) { /* the hints stay as they are; the results are updated separately */ }
  }
})();
