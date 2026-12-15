/* Discovery pages (universities, programs, scholarships, destinations), vanilla JS.
   - live results: filters, search, sorting, chips, pages and grid/list update without a page reload
   - the filter drawer on small screens
   - the compare tray (a selection of up to four, kept in this browser)
   Everything is progressive enhancement. The server does all filtering and renders every result, so the same
   links and forms work without this file, and every address can be bookmarked or shared. */
(function () {
  "use strict";
  const Globify = window.Globify || {};
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const count = (n) => Number(n).toLocaleString("en-US");

  /* ---------- Filter drawer (small screens) ---------- */
  const drawer = document.querySelector("[data-filter-drawer]");
  const drawerForm = drawer && drawer.querySelector("form");
  let backdrop = null;

  const isOpen = () => Boolean(drawer && drawer.classList.contains("is-open"));
  function openDrawer() {
    if (!drawer || isOpen()) return;
    backdrop = document.createElement("div");
    backdrop.className = "filters-backdrop";
    backdrop.addEventListener("click", closeDrawer);
    document.body.appendChild(backdrop);
    requestAnimationFrame(() => backdrop && backdrop.classList.add("is-visible"));
    drawerForm.setAttribute("role", "dialog");
    drawerForm.setAttribute("aria-modal", "true");
    drawerForm.setAttribute("aria-labelledby", "filters-title");
    drawer.classList.add("is-open");
    document.body.classList.add("has-drawer");
    document.querySelector("[data-drawer-open]")?.setAttribute("aria-expanded", "true");
    labelApply();
    drawer.querySelector("[data-drawer-close]")?.focus();
  }
  function closeDrawer() {
    if (!isOpen()) return;
    drawer.classList.remove("is-open");
    document.body.classList.remove("has-drawer");
    ["role", "aria-modal", "aria-labelledby"].forEach((name) => drawerForm.removeAttribute(name));
    backdrop?.remove();
    backdrop = null;
    const opener = document.querySelector("[data-drawer-open]");
    if (opener) { opener.setAttribute("aria-expanded", "false"); opener.focus({ preventScroll: true }); }
  }
  // In the drawer the results are out of sight, so the button says how many there are.
  function labelApply() {
    const button = drawer && drawer.querySelector("[data-drawer-apply]");
    const total = document.querySelector("[data-total]");
    if (button && total) button.textContent = isOpen() ? `Show ${count(total.dataset.total)} ${total.dataset.noun}` : "Apply filters";
  }
  if (drawer) {
    document.addEventListener("click", (e) => {
      if (e.target.closest("[data-drawer-open]")) openDrawer();
      if (e.target.closest("[data-drawer-close]")) closeDrawer();
    });
    document.addEventListener("keydown", (e) => {
      if (!isOpen()) return;
      if (e.key === "Escape") { closeDrawer(); return; }
      if (e.key !== "Tab") return;
      const items = [...drawerForm.querySelectorAll("a[href], button, input:not([type=hidden]), select, summary")].filter((el) => !el.disabled && el.offsetParent !== null);
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    });
    window.matchMedia("(max-width: 1024px)").addEventListener("change", (e) => { if (!e.matches) closeDrawer(); });
  }

  /* ---------- Live results ---------- */
  const root = document.querySelector("[data-live-root]");
  const form = root && root.querySelector("form[data-live-form]");
  const results = root && root.querySelector("[data-live-results]");
  if (form && results && window.fetch && window.DOMParser && window.AbortController) initLive();

  function initLive() {
    const status = document.createElement("p");
    status.className = "visually-hidden";
    status.setAttribute("role", "status");
    root.appendChild(status);
    const bar = document.createElement("span");
    bar.className = "results-bar";
    bar.setAttribute("aria-hidden", "true");
    results.prepend(bar);

    let controller = null;
    let typingTimer = null;
    let lastWasTyping = false;

    function formUrl() {
      const url = new URL(form.action, location.href);
      url.search = "";
      // form.elements includes the search box and the sort menu, which sit outside the form (form="filter-form").
      [...form.elements].forEach((el) => {
        if (!el.name || (el.type === "checkbox" && !el.checked)) return;
        const value = el.value.trim();
        if (value === "" || value === el.dataset.default) return;
        url.searchParams.append(el.name, value);
      });
      return url;
    }

    async function load(url, { address = "push", focusCount = false, scroll = false } = {}) {
      clearTimeout(typingTimer);
      controller?.abort();
      const mine = controller = new AbortController();
      const slow = setTimeout(() => results.classList.add("is-loading"), 120);
      results.setAttribute("aria-busy", "true");
      try {
        const response = await fetch(url, { signal: mine.signal, credentials: "same-origin", headers: { Accept: "text/html" } });
        if (!response.ok || new URL(response.url).pathname !== url.pathname) throw new Error("unexpected response");
        const fresh = new DOMParser().parseFromString(await response.text(), "text/html").querySelector("[data-live-root]");
        if (!fresh) throw new Error("no results in the response");
        if (mine !== controller) return;
        swap(fresh);
        if (address === "push") history.pushState({ live: true }, "", url);
        if (address === "replace") history.replaceState({ live: true }, "", url);
        const total = root.querySelector("[data-total]");
        if (total) status.textContent = `${count(total.dataset.total)} ${total.dataset.noun} found`;
        labelApply();
        if (scroll) results.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
        if (focusCount && total) total.focus({ preventScroll: true });
        document.dispatchEvent(new CustomEvent("globify:results"));
      } catch (error) {
        if (error.name === "AbortError") return;
        location.assign(url);                        // the normal page load always works
      } finally {
        clearTimeout(slow);
        if (mine === controller) { results.classList.remove("is-loading"); results.removeAttribute("aria-busy"); }
      }
    }

    /* Replace only what changes, and keep the focus, the typed text and the opened filter groups. */
    function swap(fresh) {
      const active = document.activeElement;
      const keep = active && active.id && root.contains(active) ? { id: active.id, value: active.value, caret: active.selectionStart } : null;
      const open = [...root.querySelectorAll("details[data-group][open]")].map((d) => d.dataset.group);
      root.querySelectorAll("[data-live]").forEach((old) => {
        const next = fresh.querySelector(`[data-live="${old.dataset.live}"]`);
        if (!next) return;
        old.innerHTML = next.innerHTML;
        if (old.classList.contains("results-swap")) {
          old.classList.remove("is-fresh");
          void old.offsetWidth;                      // restart the entrance animation
          old.classList.add("is-fresh");
        }
      });
      root.querySelectorAll("details[data-group]").forEach((d) => { if (open.includes(d.dataset.group)) d.open = true; });
      root.querySelectorAll("[data-live-value]").forEach((el) => {
        const next = fresh.querySelector(`#${el.id}`);
        if (next && el !== active) el.value = next.value;
      });
      const el = keep && document.getElementById(keep.id);
      if (!el) return;
      if (el !== document.activeElement) el.focus({ preventScroll: true });
      if (el.matches("input[type=text], input[type=search], input[type=number]") && el.value !== keep.value) el.value = keep.value;
      if (typeof keep.caret === "number" && /^(text|search)$/.test(el.type)) el.setSelectionRange(keep.caret, keep.caret);
    }

    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const url = formUrl();
      lastWasTyping = false;
      load(url, { address: url.href === location.href ? "none" : "push" });
      if (event.submitter && event.submitter.hasAttribute("data-drawer-apply")) closeDrawer();
    });

    // A new country makes the chosen city or university meaningless (runs before the form is submitted).
    form.addEventListener("change", (event) => {
      (event.target.dataset.clears || "").split(" ").filter(Boolean).forEach((name) => {
        if (form.elements[name]) form.elements[name].value = "";
      });
    });

    root.addEventListener("input", (event) => {
      if (!event.target.matches("[data-live-typing]")) return;
      clearTimeout(typingTimer);
      typingTimer = setTimeout(() => {
        const url = formUrl();
        if (url.href === location.href) return;
        load(url, { address: lastWasTyping ? "replace" : "push" });   // one history entry per search, not per letter
        lastWasTyping = true;
      }, 420);
    });

    // Chips, "Clear all", pages, grid/list and regions are ordinary links to this same page.
    root.addEventListener("click", (event) => {
      const link = event.target.closest("a[href]");
      if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || link.target) return;
      const url = new URL(link.href);
      if (url.origin !== location.origin || url.pathname !== location.pathname || url.hash) return;
      event.preventDefault();
      lastWasTyping = false;
      // Removing a filter keeps the chosen layout.
      if (!url.searchParams.has("view") && new URLSearchParams(location.search).get("view") === "list") url.searchParams.set("view", "list");
      load(url, { focusCount: !isOpen(), scroll: link.matches(".page-link") });
    });

    history.replaceState({ live: true }, "", location.href);
    window.addEventListener("popstate", () => { lastWasTyping = false; load(new URL(location.href), { address: "none" }); });
  }

  /* ---------- Compare tray ---------- */
  const COMPARE_KEY = "globify:compare";
  const MAX = 4;                                     // the same limit as the comparison page
  const PLURAL = { university: "universities", program: "programs", scholarship: "scholarships" };
  const firstToggle = document.querySelector("[data-compare]");
  if (firstToggle) initCompare();

  function initCompare() {
    const comparePath = new URL(firstToggle.href).pathname;
    let kind = firstToggle.dataset.compare;
    let picked = read();
    // Elsewhere (a country, search, the homepage) a stored selection waits until something is added.
    let active = Boolean(document.querySelector("[data-live-root] [data-compare], .hub-hero [data-compare]"));
    const tray = document.createElement("section");
    tray.className = "compare-tray";
    tray.hidden = true;
    tray.innerHTML = '<div class="container compare-tray-inner"><p class="compare-tray-title" role="status"></p><ul class="compare-slots"></ul>' +
      '<div class="compare-tray-actions"><button class="btn btn-ghost btn-sm" type="button" data-compare-clear>Clear</button>' +
      '<a class="btn btn-accent btn-sm" data-compare-go></a></div></div>';
    document.body.appendChild(tray);

    function read() {
      const clean = {};
      try {
        const data = JSON.parse(localStorage.getItem(COMPARE_KEY) || "{}");
        Object.keys(PLURAL).forEach((k) => {
          clean[k] = (Array.isArray(data[k]) ? data[k] : []).filter((i) => i && /^\d+$/.test(i.id) && i.name).slice(0, MAX);
        });
      } catch (e) { Object.keys(PLURAL).forEach((k) => { clean[k] = []; }); }
      return clean;
    }
    function write() { try { localStorage.setItem(COMPARE_KEY, JSON.stringify(picked)); } catch (e) { /* works for this visit */ } }

    function render() {
      document.querySelectorAll("[data-compare]").forEach((link) => {
        const on = picked[link.dataset.compare].some((item) => item.id === link.dataset.id);
        link.classList.toggle("is-on", on);
        link.setAttribute("role", "button");
        link.setAttribute("aria-pressed", String(on));
        const text = link.querySelector("[data-compare-text]");
        if (text) text.textContent = on ? "Added" : "Compare";
      });
      const items = picked[kind];
      const show = active && items.length > 0;
      tray.hidden = !show;
      document.body.classList.toggle("has-compare", show);
      if (!show) return;
      tray.setAttribute("aria-label", `Compare ${PLURAL[kind]}`);
      const note = document.createElement("span");
      note.textContent = items.length < 2 ? "Pick at least one more" : `${items.length} of ${MAX} selected`;
      tray.querySelector(".compare-tray-title").replaceChildren(`Compare ${PLURAL[kind]}`, note);
      const slots = items.map((item) => {
        const li = document.createElement("li");
        const name = document.createElement("span");
        name.textContent = item.name;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.setAttribute("aria-label", `Remove ${item.name} from the comparison`);
        remove.innerHTML = '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';
        remove.addEventListener("click", () => {
          toggle(kind, item.id, item.name);
          (tray.querySelector(".compare-slots button") || document.querySelector("[data-compare]"))?.focus({ preventScroll: true });
        });
        li.append(name, remove);
        return li;
      });
      while (slots.length < MAX) {
        const li = document.createElement("li");
        li.className = "is-empty";
        li.setAttribute("aria-hidden", "true");
        li.textContent = "Add another";
        slots.push(li);
      }
      tray.querySelector(".compare-slots").replaceChildren(...slots);
      const go = tray.querySelector("[data-compare-go]");
      const ready = items.length > 1;
      go.textContent = ready ? `Compare ${items.length}` : "Compare";
      if (ready) {
        go.href = `${comparePath}?${new URLSearchParams([["type", kind], ...items.map((item) => ["ids", item.id])])}`;
        go.removeAttribute("aria-disabled");
        go.removeAttribute("role");
      } else {
        go.removeAttribute("href");
        go.setAttribute("role", "link");
        go.setAttribute("aria-disabled", "true");
      }
    }

    function toggle(k, id, name) {
      kind = k;
      active = true;
      const items = picked[kind];
      const index = items.findIndex((item) => item.id === id);
      if (index >= 0) {
        items.splice(index, 1);
      } else if (items.length >= MAX) {
        Globify.toast?.(`You can compare up to ${MAX} ${PLURAL[kind]}. Remove one first.`, "warning");
      } else {
        items.push({ id, name });
      }
      write();
      render();
    }

    document.addEventListener("click", (event) => {
      const link = event.target.closest("[data-compare]");
      if (link && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
        event.preventDefault();
        toggle(link.dataset.compare, link.dataset.id, link.dataset.name);
      } else if (event.target.closest("[data-compare-clear]")) {
        picked[kind] = [];
        write();
        render();
        document.querySelector("[data-compare]")?.focus({ preventScroll: true });
      }
    });
    // The links act as toggle buttons here, so the space bar works too.
    document.addEventListener("keydown", (event) => {
      if (event.key === " " && event.target.matches?.("[data-compare]")) { event.preventDefault(); event.target.click(); }
    });
    document.addEventListener("globify:results", render);
    window.addEventListener("storage", (event) => { if (event.key === COMPARE_KEY) { picked = read(); render(); } });
    render();
  }
})();
