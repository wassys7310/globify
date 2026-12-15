/* Public catalogue helpers: filter panel, auto-submitting filters, saved checklist. */
(function () {
  "use strict";

  /* ---------- Main navigation: disclosure menus ---------- */
  const menus = Array.from(document.querySelectorAll("[data-menu]"));
  function closeMenu(item, returnFocus) {
    const trigger = item.querySelector("[data-menu-trigger]");
    const panel = document.getElementById(trigger.getAttribute("aria-controls"));
    if (trigger.getAttribute("aria-expanded") !== "true") return;
    trigger.setAttribute("aria-expanded", "false");
    panel.hidden = true;
    item.classList.remove("is-open");
    if (returnFocus) trigger.focus();
  }
  function openMenu(item) {
    menus.forEach((other) => { if (other !== item) closeMenu(other, false); });
    closeNavSearch(false);
    const trigger = item.querySelector("[data-menu-trigger]");
    trigger.setAttribute("aria-expanded", "true");
    document.getElementById(trigger.getAttribute("aria-controls")).hidden = false;
    item.classList.add("is-open");
  }
  menus.forEach((item) => {
    const trigger = item.querySelector("[data-menu-trigger]");
    const panel = document.getElementById(trigger.getAttribute("aria-controls"));
    const links = () => Array.from(panel.querySelectorAll("a.menu-link"));
    trigger.addEventListener("click", () => {
      trigger.getAttribute("aria-expanded") === "true" ? closeMenu(item, false) : openMenu(item);
    });
    trigger.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); openMenu(item); links()[0]?.focus(); }
    });
    panel.addEventListener("keydown", (e) => {
      const list = links();
      const i = list.indexOf(document.activeElement);
      if (e.key === "ArrowDown") { e.preventDefault(); list[(i + 1) % list.length]?.focus(); }
      if (e.key === "ArrowUp") { e.preventDefault(); list[(i - 1 + list.length) % list.length]?.focus(); }
    });
    item.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(item, true); });
    // Tabbing out of the menu closes it.
    item.addEventListener("focusout", (e) => { if (!item.contains(e.relatedTarget)) closeMenu(item, false); });
  });
  document.addEventListener("click", (e) => {
    menus.forEach((item) => { if (!item.contains(e.target)) closeMenu(item, false); });
    const box = document.querySelector("[data-nav-search]");
    if (box && !box.contains(e.target)) closeNavSearch(false);
  });

  /* ---------- Navbar search panel (the icon is a plain link to /search without JavaScript) ---------- */
  const searchBox = document.querySelector("[data-nav-search]");
  function closeNavSearch(returnFocus) {
    if (!searchBox) return;
    const toggle = searchBox.querySelector("[data-nav-search-toggle]");
    if (toggle.getAttribute("aria-expanded") !== "true") return;
    toggle.setAttribute("aria-expanded", "false");
    searchBox.querySelector(".nav-search-panel").hidden = true;
    if (returnFocus) toggle.focus();
  }
  if (searchBox) {
    const toggle = searchBox.querySelector("[data-nav-search-toggle]");
    const panel = searchBox.querySelector(".nav-search-panel");
    toggle.setAttribute("role", "button");
    toggle.addEventListener("click", (e) => {
      e.preventDefault();
      if (toggle.getAttribute("aria-expanded") === "true") { closeNavSearch(false); return; }
      menus.forEach((item) => closeMenu(item, false));
      toggle.setAttribute("aria-expanded", "true");
      panel.hidden = false;
      panel.querySelector("input")?.focus();
    });
    searchBox.addEventListener("keydown", (e) => {
      // The suggestion list handles its own Escape first; a second Escape closes the panel.
      if (e.key === "Escape" && !searchBox.querySelector(".suggest-list:not([hidden])")) closeNavSearch(true);
    });
  }

  /* ---------- Tabs (ARIA tabs pattern; without JavaScript every panel is simply shown) ---------- */
  document.querySelectorAll("[data-tabs]").forEach((root) => {
    const tabs = Array.from(root.querySelectorAll('[role="tab"]'));
    const select = (tab, focus) => {
      tabs.forEach((t) => {
        const on = t === tab;
        t.setAttribute("aria-selected", String(on));
        t.tabIndex = on ? 0 : -1;
        document.getElementById(t.getAttribute("aria-controls")).hidden = !on;
      });
      root.style.setProperty("--tab-index", tabs.indexOf(tab));   // lets CSS move an indicator (homepage journey)
      if (focus) tab.focus();
    };
    tabs.forEach((tab, i) => {
      tab.addEventListener("click", () => select(tab, false));
      tab.addEventListener("keydown", (e) => {
        const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
        if (next === undefined) return;
        e.preventDefault();
        select(tabs[(next + tabs.length) % tabs.length], true);
      });
    });
    select(tabs.find((t) => t.getAttribute("aria-selected") === "true") || tabs[0], false);
  });

  /* ---------- Forms that should not send empty fields (keeps result URLs short) ---------- */
  document.querySelectorAll("form[data-drop-empty]").forEach((form) => {
    form.addEventListener("submit", () => {
      Array.from(form.elements).forEach((el) => {
        if (el.name && el.value === "") {
          el.disabled = true;
          setTimeout(() => { el.disabled = false; }, 0);
        }
      });
    });
  });

  /* ---------- Open the FAQ an address points to (e.g. /faqs#faq-item-4 from search) ---------- */
  function openTargetedDetails() {
    const id = decodeURIComponent(location.hash.slice(1));
    const el = id && document.getElementById(id);
    if (el && el.tagName === "DETAILS") { el.open = true; el.querySelector("summary")?.focus(); }
  }
  openTargetedDetails();
  window.addEventListener("hashchange", openTargetedDetails);

  /* ---------- Filter panel (collapsible on small screens) ---------- */
  document.querySelectorAll("[data-filters-toggle]").forEach((button) => {
    const panel = document.getElementById(button.getAttribute("aria-controls"));
    if (!panel) return;
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(open));
      panel.classList.toggle("is-open", open);
    });
  });

  /* ---------- Keep filter URLs short: drop empty fields on submit ---------- */
  document.querySelectorAll("form[data-autosubmit-form]").forEach((form) => {
    form.addEventListener("submit", () => {
      const controls = Array.from(form.elements).concat(Array.from(document.querySelectorAll(`[form="${form.id}"]`)));
      controls.forEach((el) => {
        if (el.name && !el.disabled && el.value === "") {
          el.disabled = true;
          setTimeout(() => { el.disabled = false; }, 0); // re-enable for back/forward cache
        }
      });
    });
  });

  /* ---------- Submit filter forms when a select changes ---------- */
  function submitForm(form) {
    const page = form.querySelector('input[name="page"]');
    if (page) page.remove();
    if (typeof form.requestSubmit === "function") form.requestSubmit();
    else form.submit();
  }
  // Delegated, so controls that catalog.js replaces keep working. Controls placed outside the form
  // (e.g. the sort menu) reference it with the form attribute.
  document.addEventListener("change", (event) => {
    const el = event.target;
    if (el.form && el.matches("form[data-autosubmit-form] select, form[data-autosubmit-form] input[data-autosubmit-check], select[data-autosubmit]")) submitForm(el.form);
  });

  /* ---------- Shortlist save buttons (progressive enhancement of a POST form) ---------- */
  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-save-form]");
    if (!form || !window.Globify || !Globify.api) return;
    event.preventDefault();
    const button = form.querySelector("button");
    if (button.disabled) return;
    button.disabled = true;
    try {
      const data = await Globify.api(form.action, {
        method: "POST",
        body: { type: form.elements.type.value, id: Number(form.elements.id.value) },
      });
      // Update every button for the same item on the page (cards and headers).
      document.querySelectorAll("form[data-save-form]").forEach((other) => {
        if (other.elements.type.value !== form.elements.type.value || other.elements.id.value !== form.elements.id.value) return;
        const b = other.querySelector("button");
        b.classList.toggle("is-saved", data.saved);
        b.setAttribute("aria-pressed", String(data.saved));
        const name = b.dataset.itemName;
        b.setAttribute("aria-label", name
          ? (data.saved ? `Remove ${name} from shortlist` : `Save ${name} to shortlist`)
          : (data.saved ? "Remove from shortlist" : "Save to shortlist"));
        b.title = data.saved ? "Saved to your shortlist" : "Save to shortlist";
        const label = b.querySelector("[data-save-label]");
        if (label) label.textContent = data.saved ? "Saved" : "Save";
      });
      Globify.toast(data.message, "success");
      if (form.hasAttribute("data-remove-on-unsave") && !data.saved) {
        form.closest("[data-shortlist-row]")?.remove();
      }
    } catch (error) {
      Globify.toast(error.message || "Could not update your shortlist.", "danger");
    } finally {
      button.disabled = false;
      delete form.dataset.confirmed; // ask again next time
    }
  });

  /* ---------- Checklist saved in this browser ---------- */
  document.querySelectorAll("[data-checklist]").forEach((root) => {
    const key = "globify:" + root.dataset.checklist;
    const boxes = Array.from(root.querySelectorAll('input[type="checkbox"]'));
    const countEl = root.querySelector("[data-checklist-count]");
    const totalEl = root.querySelector("[data-checklist-total]");
    const bar = root.querySelector("[data-checklist-bar]");
    const progress = bar ? bar.parentElement : null;

    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(key) || localStorage.getItem("studypath:" + root.dataset.checklist) || "{}"); } catch (e) { saved = {}; }
    boxes.forEach((box) => { box.checked = Boolean(saved[box.name]); });

    function update(persist) {
      const done = boxes.filter((b) => b.checked).length;
      const pct = boxes.length ? Math.round((done / boxes.length) * 100) : 0;
      if (countEl) countEl.textContent = done;
      if (totalEl) totalEl.textContent = boxes.length;
      if (bar) bar.style.width = pct + "%";
      if (progress) progress.setAttribute("aria-valuenow", pct);
      if (persist) {
        const state = {};
        boxes.forEach((b) => { if (b.checked) state[b.name] = true; });
        try { localStorage.setItem(key, JSON.stringify(state)); } catch (e) { /* storage unavailable: still works for this visit */ }
      }
    }
    boxes.forEach((box) => box.addEventListener("change", () => update(true)));
    root.querySelector("[data-checklist-reset]")?.addEventListener("click", () => {
      boxes.forEach((b) => { b.checked = false; });
      update(true);
    });
    update(false);
  });
})();
