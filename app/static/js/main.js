/* Globify core UI behaviour: navigation, dropdowns, modals, toasts, fetch helper. */
(function () {
  "use strict";

  const Globify = (window.Globify = window.Globify || {});
  const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

  /* ---------- Fetch helper (sends CSRF token) ---------- */
  Globify.csrfToken = () => document.querySelector('meta[name="csrf-token"]')?.content || "";

  Globify.api = async function (url, { method = "GET", body, headers = {} } = {}) {
    const options = { method, headers: { Accept: "application/json", "X-CSRFToken": Globify.csrfToken(), ...headers }, credentials: "same-origin" };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Object.assign(new Error(data.error || "Request failed"), { status: response.status, data });
    return data;
  };

  /* ---------- Toasts ---------- */
  const ICONS = {
    success: '<path d="m5 12 5 5L20 7"/>',
    danger: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
    warning: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  };
  const svg = (paths, size = 18) => `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;

  function dismissToast(toast) {
    if (!toast || toast.classList.contains("is-leaving")) return;
    toast.classList.add("is-leaving");
    setTimeout(() => toast.remove(), 220);
  }

  function armToast(toast) {
    toast.querySelector("[data-toast-close]")?.addEventListener("click", () => dismissToast(toast));
    const delay = toast.classList.contains("toast-danger") ? 9000 : 5000;
    let timer = setTimeout(() => dismissToast(toast), delay);
    toast.addEventListener("mouseenter", () => clearTimeout(timer));
    toast.addEventListener("mouseleave", () => (timer = setTimeout(() => dismissToast(toast), 2500)));
  }

  Globify.toast = function (message, tone = "info") {
    const region = document.getElementById("toast-region");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = `toast toast-${ICONS[tone] ? tone : "info"}`;
    toast.innerHTML = `${svg(ICONS[tone] || ICONS.info)}<p class="toast-message"></p><button class="toast-close" type="button" data-toast-close aria-label="Dismiss">${svg('<path d="M18 6 6 18M6 6l12 12"/>', 16)}</button>`;
    toast.querySelector(".toast-message").textContent = message;
    region.appendChild(toast);
    armToast(toast);
  };

  /* ---------- Modals (focus-trapped) ---------- */
  let lastFocus = null;

  Globify.openModal = function (modal) {
    if (!modal) return;
    lastFocus = document.activeElement;
    modal.hidden = false;
    document.body.style.overflow = "hidden";
    (modal.querySelector("[data-autofocus]") || modal.querySelector(FOCUSABLE))?.focus();
  };

  Globify.closeModal = function (modal) {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.style.overflow = "";
    lastFocus?.focus();
  };

  function trapFocus(event, container) {
    const items = [...container.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }

  /* Confirm destructive actions: <form data-confirm="Delete this university?"> */
  Globify.confirm = function (message, { title = "Are you sure?", confirmLabel = "Confirm" } = {}) {
    const modal = document.getElementById("confirm-modal");
    if (!modal) return Promise.resolve(window.confirm(message));
    modal.querySelector("#confirm-modal-title").textContent = title;
    modal.querySelector("#confirm-modal-body").textContent = message;
    const accept = modal.querySelector("[data-confirm-accept]");
    accept.textContent = confirmLabel;
    return new Promise((resolve) => {
      const cleanup = (result) => {
        accept.removeEventListener("click", onAccept);
        modal.removeEventListener("modal:closed", onCancel);
        Globify.closeModal(modal);
        resolve(result);
      };
      const onAccept = () => cleanup(true);
      const onCancel = () => cleanup(false);
      accept.addEventListener("click", onAccept);
      modal.addEventListener("modal:closed", onCancel);
      Globify.openModal(modal);
      accept.focus();
    });
  };

  /* ---------- Times: show UTC timestamps in the viewer's time zone ---------- */
  Globify.timeZone = (function () {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"; } catch (e) { return "UTC"; }
  })();

  function initLocalTimes(root = document) {
    const fmt = new Intl.DateTimeFormat(undefined, {
      weekday: "short", day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
    });
    root.querySelectorAll("time[data-local-time]").forEach((el) => {
      const date = new Date(el.getAttribute("datetime"));
      if (Number.isNaN(date.getTime())) return;
      el.textContent = fmt.format(date);
      el.title = `${date.toUTCString()} (shown in ${Globify.timeZone})`;
    });
    root.querySelectorAll("[data-local-date]").forEach((el) => {
      const date = new Date(el.dataset.localDate);
      if (Number.isNaN(date.getTime())) return;
      const month = el.querySelector('[data-part="month"]');
      const day = el.querySelector('[data-part="day"]');
      if (month) month.textContent = new Intl.DateTimeFormat(undefined, { month: "short" }).format(date);
      if (day) day.textContent = new Intl.DateTimeFormat(undefined, { day: "2-digit" }).format(date);
    });
    // Booking forms send the browser's time zone so the server can convert exactly.
    root.querySelectorAll("input[data-timezone]").forEach((input) => { input.value = Globify.timeZone; });
    root.querySelectorAll("[data-timezone-label]").forEach((el) => { el.textContent = Globify.timeZone.replace(/_/g, " "); });
  }
  Globify.initLocalTimes = initLocalTimes;

  /* ---------- Initialisation ---------- */
  function initNavToggle() {
    document.querySelectorAll("[data-nav-toggle]").forEach((button) => {
      const target = document.getElementById(button.getAttribute("aria-controls"));
      if (!target) return;
      const set = (open, returnFocus) => {
        button.setAttribute("aria-expanded", String(open));
        button.setAttribute("aria-label", open ? "Close menu" : "Open menu");
        target.hidden = !open;
        if (open) target.querySelector("input, a, summary, button")?.focus();
        else if (returnFocus) button.focus();
      };
      button.addEventListener("click", () => set(button.getAttribute("aria-expanded") !== "true", false));
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && button.getAttribute("aria-expanded") === "true") set(false, true);
      });
      // Close the mobile menu if the viewport grows past the breakpoint.
      window.matchMedia("(min-width: 1101px)").addEventListener("change", (e) => { if (e.matches) set(false, false); });
    });
  }

  /* On phones the sidebar is a drawer: out of reach while closed, and it keeps the focus while open. */
  function initSidebar() {
    const toggle = document.querySelector("[data-sidebar-toggle]");
    const backdrop = document.querySelector(".sidebar-backdrop");
    const sidebar = document.querySelector(".sidebar");
    if (!toggle || !sidebar) return;
    const drawer = window.matchMedia("(max-width: 768px)");
    const isOpen = () => document.body.classList.contains("sidebar-open");
    const set = (open) => {
      document.body.classList.toggle("sidebar-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      sidebar.inert = drawer.matches && !open;
      if (backdrop) backdrop.hidden = !open;
      if (open) (sidebar.querySelector(".sidebar-link.is-active") || sidebar.querySelector(".sidebar-link"))?.focus();
    };
    const close = () => { set(false); toggle.focus(); };
    set(false);
    drawer.addEventListener("change", () => set(false));
    toggle.addEventListener("click", () => set(!isOpen()));
    document.querySelectorAll("[data-sidebar-close]").forEach((el) => el.addEventListener("click", close));
    document.addEventListener("keydown", (e) => {
      if (!isOpen()) return;
      if (e.key === "Escape") close();
      if (e.key === "Tab") trapFocus(e, sidebar);
    });
  }

  /* Sidebar groups fold away. The choice is remembered on this device; the group of the current page stays open. */
  function initSidebarGroups() {
    const KEY = "globify-nav-closed";
    let closed = [];
    try { closed = JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { /* private mode */ }
    if (!Array.isArray(closed)) closed = [];
    document.querySelectorAll("[data-nav-group]").forEach((group) => {
      const title = group.querySelector(".sidebar-section-title");
      const list = group.querySelector("ul");
      const key = group.dataset.navGroup;
      const button = document.createElement("button");
      button.type = "button";
      button.className = "sidebar-group-toggle";
      button.setAttribute("aria-controls", list.id);
      button.innerHTML = `<span></span>${svg('<path d="m6 9 6 6 6-6"/>', 14)}`;
      button.firstChild.textContent = title.textContent;
      title.replaceChildren(button);
      const show = (open) => { group.classList.toggle("is-closed", !open); button.setAttribute("aria-expanded", String(open)); };
      show(!closed.includes(key) || Boolean(group.querySelector(".is-active")));
      button.addEventListener("click", () => {
        const open = group.classList.contains("is-closed");
        show(open);
        closed = closed.filter((k) => k !== key).concat(open ? [] : [key]);
        try { localStorage.setItem(KEY, JSON.stringify(closed)); } catch (e) { /* private mode */ }
      });
    });
  }

  function initDropdowns() {
    const dropdowns = [...document.querySelectorAll("[data-dropdown]")];
    const close = (dd) => {
      const trigger = dd.querySelector("[data-dropdown-trigger]");
      dd.querySelector(".dropdown-menu").hidden = true;
      trigger.setAttribute("aria-expanded", "false");
    };
    dropdowns.forEach((dd) => {
      const trigger = dd.querySelector("[data-dropdown-trigger]");
      const menu = dd.querySelector(".dropdown-menu");
      trigger.addEventListener("click", (e) => {
        e.stopPropagation();
        const open = menu.hidden;
        dropdowns.forEach(close);
        menu.hidden = !open;
        trigger.setAttribute("aria-expanded", String(open));
        if (open) menu.querySelector('[role="menuitem"]')?.focus();
      });
      menu.addEventListener("keydown", (e) => {
        const items = [...menu.querySelectorAll('[role="menuitem"]')];
        const index = items.indexOf(document.activeElement);
        if (e.key === "ArrowDown") { e.preventDefault(); items[(index + 1) % items.length].focus(); }
        if (e.key === "ArrowUp") { e.preventDefault(); items[(index - 1 + items.length) % items.length].focus(); }
        if (e.key === "Escape") { close(dd); trigger.focus(); }
      });
    });
    document.addEventListener("click", (e) => dropdowns.forEach((dd) => { if (!dd.contains(e.target)) close(dd); }));
  }

  function initModals() {
    document.addEventListener("click", (e) => {
      const opener = e.target.closest("[data-modal-open]");
      if (opener) { e.preventDefault(); Globify.openModal(document.getElementById(opener.dataset.modalOpen)); return; }
      const closer = e.target.closest("[data-modal-close]");
      if (closer) {
        const modal = closer.closest(".modal");
        Globify.closeModal(modal);
        modal?.dispatchEvent(new Event("modal:closed"));
      }
    });
    document.addEventListener("keydown", (e) => {
      const modal = document.querySelector(".modal:not([hidden])");
      if (!modal) return;
      if (e.key === "Escape") { Globify.closeModal(modal); modal.dispatchEvent(new Event("modal:closed")); }
      if (e.key === "Tab") trapFocus(e, modal);
    });
    document.addEventListener("submit", async (e) => {
      const form = e.target;
      if (!form.dataset.confirm || form.dataset.confirmed === "true") return;
      e.preventDefault();
      e.stopImmediatePropagation();
      const ok = await Globify.confirm(form.dataset.confirm, { title: form.dataset.confirmTitle, confirmLabel: form.dataset.confirmLabel || "Confirm" });
      if (ok) { form.dataset.confirmed = "true"; form.requestSubmit(); }
    }, true);
  }

  function initPasswordToggles() {
    document.querySelectorAll("[data-password-toggle]").forEach((button) => {
      const input = document.getElementById(button.dataset.passwordToggle);
      if (!input) return;
      button.addEventListener("click", () => {
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        button.setAttribute("aria-pressed", String(show));
        button.setAttribute("aria-label", show ? "Hide password" : "Show password");
        button.querySelector("[data-icon-show]").hidden = show;
        button.querySelector("[data-icon-hide]").hidden = !show;
      });
    });
  }

  /* Client-side table filter: <input data-table-filter="#table-id"> */
  function initTableFilters() {
    document.querySelectorAll("[data-table-filter]").forEach((input) => {
      const table = document.querySelector(input.dataset.tableFilter);
      if (!table) return;
      const empty = table.closest(".table-wrap")?.nextElementSibling;
      input.addEventListener("input", () => {
        const term = input.value.trim().toLowerCase();
        let shown = 0;
        table.querySelectorAll("tbody tr").forEach((row) => {
          const match = row.textContent.toLowerCase().includes(term);
          row.hidden = !match;
          shown += match ? 1 : 0;
        });
        if (empty && empty.classList.contains("table-empty")) empty.hidden = shown > 0;
      });
    });
  }

  function initDemoFill() {
    document.querySelectorAll("[data-fill-email]").forEach((button) => {
      button.addEventListener("click", () => {
        const email = document.getElementById("email");
        const password = document.getElementById("password");
        if (email) email.value = button.dataset.fillEmail;
        const role = button.dataset.fillRole && document.querySelector(`input[name="role"][value="${button.dataset.fillRole}"]`);
        if (role) role.checked = true;
        password?.focus();
      });
    });
  }

  /* Tables that scroll sideways (e.g. on narrow phones) must be reachable by keyboard:
     an overflowing .table-wrap becomes a focusable, labelled region. Tables that fit are left alone. */
  function initScrollableTables() {
    const update = () => {
      document.querySelectorAll(".table-wrap").forEach((wrap) => {
        const scrolls = wrap.scrollWidth > wrap.clientWidth + 1;
        if (scrolls) {
          const caption = wrap.querySelector("caption");
          wrap.setAttribute("tabindex", "0");
          wrap.setAttribute("role", "region");
          wrap.setAttribute("aria-label", (caption && caption.textContent.trim()) || "Scrollable table");
        } else if (wrap.getAttribute("role") === "region") {
          wrap.removeAttribute("tabindex");
          wrap.removeAttribute("role");
          wrap.removeAttribute("aria-label");
        }
      });
    };
    update();
    let timer;
    window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(update, 150); });
  }

  /* On narrow screens the tab of the current page can be outside the scrolled strip. */
  function initTabStrips() {
    document.querySelectorAll("nav.tabs").forEach((strip) => {
      const tab = strip.querySelector(".tab.is-active");
      if (tab && strip.scrollWidth > strip.clientWidth) strip.scrollLeft = tab.offsetLeft - 16;
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initScrollableTables();
    initTabStrips();
    document.querySelectorAll("[data-toast]").forEach(armToast);
    initNavToggle();
    initSidebar();
    initSidebarGroups();
    initDropdowns();
    initModals();
    initPasswordToggles();
    initLocalTimes();
    initTableFilters();
    initDemoFill();
  });
})();
