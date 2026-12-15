/* Search boxes with live suggestions (combobox pattern). Falls back to the /search page without JS. */
(function () {
  "use strict";
  const MIN_CHARS = 2;
  const DELAY = 180;

  function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text == null ? "" : String(text);
    return div.innerHTML;
  }

  document.querySelectorAll("[data-search-box]").forEach((form, index) => {
    const input = form.querySelector("[data-search-input]");
    if (!input) return;
    const listId = "search-suggest-" + index;
    const list = document.createElement("ul");
    list.id = listId;
    list.className = "suggest-list";
    list.setAttribute("role", "listbox");
    list.hidden = true;
    form.classList.add("has-suggest");
    form.appendChild(list);
    // Polite status message so screen readers hear how many suggestions appeared.
    const status = document.createElement("span");
    status.className = "visually-hidden";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    form.appendChild(status);
    const announce = (text) => { status.textContent = text; };

    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", listId);
    input.setAttribute("aria-expanded", "false");

    let items = [];
    let active = -1;
    let timer = null;
    let controller = null;

    function close() {
      announce("");
      list.hidden = true;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
      active = -1;
    }

    function setActive(i) {
      const options = list.querySelectorAll('[role="option"]');
      options.forEach((o) => o.setAttribute("aria-selected", "false"));
      active = i;
      if (i >= 0 && options[i]) {
        options[i].setAttribute("aria-selected", "true");
        input.setAttribute("aria-activedescendant", options[i].id);
        options[i].scrollIntoView({ block: "nearest" });
      } else {
        input.removeAttribute("aria-activedescendant");
      }
    }

    function render(query) {
      if (!items.length) {
        list.innerHTML = '<li class="suggest-empty" role="presentation">No quick matches. Press Enter to search everything.</li>';
      } else {
        list.innerHTML = items.map((item, i) =>
          `<li id="${listId}-opt-${i}" role="option" aria-selected="false" class="suggest-item" data-url="${escapeHtml(item.url)}">
             <span class="suggest-type">${escapeHtml(item.type_label)}</span>
             <span class="suggest-text"><span class="suggest-label">${escapeHtml(item.label)}</span><span class="suggest-detail">${escapeHtml(item.detail)}</span></span>
           </li>`).join("") +
          `<li role="presentation" class="suggest-all"><a href="${form.action}?q=${encodeURIComponent(query)}">See all results for “${escapeHtml(query)}”</a></li>`;
      }
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      active = -1;
      announce(items.length
        ? `${items.length} suggestion${items.length === 1 ? "" : "s"} available. Use the arrow keys to choose.`
        : "No quick matches. Press Enter to search everything.");
    }

    function showLoading() {
      if (!list.hidden && list.querySelector('[role="option"]')) return;  // keep current results while typing
      list.innerHTML = '<li class="suggest-loading" role="presentation">Searching…</li>';
      list.hidden = false;
      input.setAttribute("aria-busy", "true");
    }

    async function fetchSuggestions() {
      const query = input.value.trim();
      if (query.length < MIN_CHARS) { close(); return; }
      if (controller) controller.abort();
      controller = new AbortController();
      showLoading();
      try {
        const response = await fetch("/api/search/suggest?q=" + encodeURIComponent(query), {
          headers: { Accept: "application/json" }, signal: controller.signal, credentials: "same-origin",
        });
        if (!response.ok) throw new Error("Search failed");
        const data = await response.json();
        if (input.value.trim() !== query) return;
        items = data.results || [];
        render(query);
      } catch (error) {
        if (error.name !== "AbortError") close();
      } finally {
        input.removeAttribute("aria-busy");
      }
    }

    // Optional clear button for inputs marked data-clearable.
    if (input.hasAttribute("data-clearable")) {
      const clear = document.createElement("button");
      clear.type = "button";
      clear.className = "search-clear";
      clear.setAttribute("aria-label", "Clear search");
      clear.hidden = true;
      clear.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';
      input.insertAdjacentElement("afterend", clear);
      const submit = form.querySelector('button[type="submit"]');
      const place = () => { if (submit && getComputedStyle(form).flexDirection === "row") form.style.setProperty("--search-btn-w", submit.offsetWidth + 8 + "px"); else form.style.removeProperty("--search-btn-w"); };
      place();
      window.addEventListener("resize", place);
      const sync = () => { clear.hidden = input.value === ""; };
      input.addEventListener("input", sync);
      clear.addEventListener("click", () => { input.value = ""; sync(); close(); items = []; input.focus(); });
      sync();
    }

    input.addEventListener("input", () => {
      clearTimeout(timer);
      timer = setTimeout(fetchSuggestions, DELAY);
    });

    input.addEventListener("keydown", (event) => {
      if (list.hidden) return;
      const count = items.length;
      if (event.key === "ArrowDown" && count) { event.preventDefault(); setActive((active + 1) % count); }
      else if (event.key === "ArrowUp" && count) { event.preventDefault(); setActive(active <= 0 ? count - 1 : active - 1); }
      else if (event.key === "Enter" && active >= 0) { event.preventDefault(); window.location.href = items[active].url; }
      else if (event.key === "Escape") { event.preventDefault(); close(); }  // keep the typed text
    });

    list.addEventListener("mousedown", (event) => {
      const option = event.target.closest('[role="option"]');
      if (option) { event.preventDefault(); window.location.href = option.dataset.url; }
    });

    input.addEventListener("blur", () => setTimeout(close, 120));
    input.addEventListener("focus", () => { if (input.value.trim().length >= MIN_CHARS && items.length) render(input.value.trim()); });
  });
})();
