/* Topbar notification bell: dropdown with the latest items, plus a light unread-count poll. */
(function () {
  "use strict";
  const root = document.querySelector("[data-notif]");
  if (!root || !window.Globify) return;
  const SP = window.Globify;
  const toggle = root.querySelector("[data-notif-toggle]");
  const panel = root.querySelector(".notif-panel");
  const list = root.querySelector("[data-notif-list]");
  const count = root.querySelector("[data-notif-count]");
  const SUMMARY_URL = "/notifications/api/summary";
  const POLL_MS = 60000;

  const escapeHtml = (text) => { const d = document.createElement("div"); d.textContent = text ?? ""; return d.innerHTML; };

  function setCount(n) {
    count.hidden = !n;
    count.textContent = n > 9 ? "9+" : String(n);
    toggle.setAttribute("aria-label", n ? `Notifications, ${n} unread` : "Notifications");
  }

  function render(items) {
    if (!items.length) {
      list.innerHTML = '<li class="notif-empty">No notifications yet.</li>';
      return;
    }
    const ago = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
    list.innerHTML = items.map((n) => {
      const mins = Math.round((new Date(n.created_at) - Date.now()) / 60000);
      const when = Math.abs(mins) < 60 ? ago.format(mins, "minute")
        : Math.abs(mins) < 1440 ? ago.format(Math.round(mins / 60), "hour") : ago.format(Math.round(mins / 1440), "day");
      return `<li class="notif-item${n.is_read ? "" : " is-unread"}">
        <a href="${escapeHtml(n.url)}"><span class="notif-title">${n.is_read ? "" : '<span class="visually-hidden">Unread: </span>'}${escapeHtml(n.title)}</span>
        <span class="notif-when">${escapeHtml(when)}</span></a></li>`;
    }).join("");
  }

  async function refresh(withItems) {
    try {
      const data = await SP.api(SUMMARY_URL);
      setCount(data.unread);
      if (withItems) render(data.items);
    } catch (e) { /* offline or signed out: keep the server-rendered state */ }
  }

  function open() {
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    refresh(true);
    document.addEventListener("click", outside, true);
    document.addEventListener("keydown", onKey);
  }
  function close() {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    document.removeEventListener("click", outside, true);
    document.removeEventListener("keydown", onKey);
  }
  function outside(e) { if (!root.contains(e.target)) close(); }
  function onKey(e) { if (e.key === "Escape") { close(); toggle.focus(); } }

  toggle.addEventListener("click", (e) => {
    e.preventDefault();
    panel.hidden ? open() : close();
  });

  root.querySelector("[data-notif-read-all]")?.addEventListener("click", async (e) => {
    try {
      await SP.api(e.currentTarget.dataset.url, { method: "POST", body: {} });
      setCount(0);
      list.querySelectorAll(".is-unread").forEach((li) => li.classList.remove("is-unread"));
    } catch (err) { SP.toast(err.message || "Could not update notifications.", "danger"); }
  });

  setInterval(() => { if (document.visibilityState === "visible") refresh(false); }, POLL_MS);
})();
