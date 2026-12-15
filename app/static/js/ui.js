/* Globify interface effects (vanilla JS, no dependencies).
   Everything here is progressive enhancement: pages work the same without it.
   - light/dark theme toggle (remembered in localStorage)
   - navbar shadow on scroll, reading-progress bar, back-to-top button
   - scroll-reveal entrance animations with a gentle stagger
   - cursor spotlight on cards, ripple on buttons
   - count-up animation for numeric stat values (the final number is the real value)
   All motion is skipped when the user prefers reduced motion. */
(function () {
  "use strict";
  const doc = document.documentElement;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const THEME_KEY = "globify-theme";

  /* ---------- Theme ---------- */
  function setTheme(theme) {
    doc.setAttribute("data-theme", theme);
    try { localStorage.setItem(THEME_KEY, theme); } catch (e) { /* private mode */ }
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(theme === "dark"));
      btn.setAttribute("aria-label", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
      btn.title = btn.getAttribute("aria-label");
    });
  }
  function initTheme() {
    setTheme(doc.getAttribute("data-theme") === "dark" ? "dark" : "light");
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => setTheme(doc.getAttribute("data-theme") === "dark" ? "light" : "dark"));
    });
  }

  /* ---------- Scroll: navbar state, progress bar, back to top ---------- */
  function initScroll() {
    const navbar = document.querySelector(".navbar");
    const bar = document.createElement("div");
    bar.className = "scroll-progress";
    bar.setAttribute("aria-hidden", "true");
    document.body.appendChild(bar);

    const top = document.createElement("button");
    top.type = "button";
    top.className = "to-top";
    top.setAttribute("aria-label", "Back to top");
    top.innerHTML = '<svg class="icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg>';
    top.addEventListener("click", () => window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" }));
    document.body.appendChild(top);

    let ticking = false;
    function update() {
      const y = window.scrollY;
      const max = Math.max(1, doc.scrollHeight - window.innerHeight);
      bar.style.setProperty("--scroll", Math.min(1, y / max).toFixed(4));
      if (navbar) navbar.classList.toggle("is-scrolled", y > 8);
      top.classList.toggle("is-visible", y > 600);
      ticking = false;
    }
    window.addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(update); } }, { passive: true });
    window.addEventListener("resize", update, { passive: true });
    update();
  }

  /* ---------- Reveal on scroll ---------- */
  const REVEAL = [
    ".home-section-head", ".dest-item", ".award", ".feature", ".tool-panel",
    ".results-grid > *", ".entity-card", ".hub-section", ".stat-grid > *", ".dashboard-grid > *",
    ".app-content > .dashboard-card", ".cc-grid > *", ".footer-grid > *",
  ].join(",");
  function initReveal() {
    if (reduceMotion || !("IntersectionObserver" in window)) return;
    const items = [...document.querySelectorAll(REVEAL)].filter((el) => !el.closest("[hidden], .menu-panel, .mobile-nav"));
    if (!items.length) return;
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("is-visible");
        io.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });
    items.forEach((el) => {
      const siblings = el.parentElement ? [...el.parentElement.children] : [el];
      const index = Math.max(0, siblings.indexOf(el));
      el.style.setProperty("--reveal-delay", Math.min(index, 8) * 60 + "ms");
      el.classList.add("reveal");
      io.observe(el);
    });
    // Safety net: never leave content hidden (e.g. printing, odd layouts).
    setTimeout(() => items.forEach((el) => el.classList.add("is-visible")), 2500);
  }

  /* ---------- Cursor spotlight on cards ---------- */
  function initSpotlight() {
    if (window.matchMedia("(hover: none)").matches) return;
    const cards = document.querySelectorAll(".dashboard-card, .stat-card, .entity-card, .tool-card, .tool-panel, .card, .hub-card, .dest-card, .feature");
    cards.forEach((card) => {
      card.classList.add("spotlight");
      card.addEventListener("pointermove", (e) => {
        const r = card.getBoundingClientRect();
        card.style.setProperty("--mx", (e.clientX - r.left) + "px");
        card.style.setProperty("--my", (e.clientY - r.top) + "px");
      });
    });
  }

  /* ---------- Ripple on buttons ---------- */
  function initRipple() {
    if (reduceMotion) return;
    document.addEventListener("pointerdown", (e) => {
      const btn = e.target.closest(".btn, .to-top");
      if (!btn || btn.disabled) return;
      const r = btn.getBoundingClientRect();
      const size = Math.max(r.width, r.height);
      const dot = document.createElement("span");
      dot.className = "ripple";
      dot.style.width = dot.style.height = size + "px";
      dot.style.left = (e.clientX - r.left - size / 2) + "px";
      dot.style.top = (e.clientY - r.top - size / 2) + "px";
      btn.appendChild(dot);
      dot.addEventListener("animationend", () => dot.remove());
    });
  }

  /* ---------- Count-up for whole-number stats ---------- */
  function initCounters() {
    if (reduceMotion || !("IntersectionObserver" in window)) return;
    const els = [...document.querySelectorAll(".stat-value, .hero-stats strong, [data-count-up]")].filter((el) => {
      return el.children.length === 0 && /^\d{1,3}(,\d{3})*$|^\d+$/.test(el.textContent.trim());
    });
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        io.unobserve(entry.target);
        const el = entry.target;
        const finalText = el.textContent.trim();
        const target = parseInt(finalText.replace(/,/g, ""), 10);
        if (!target) return;
        const useComma = finalText.includes(",");
        const start = performance.now();
        const duration = Math.min(1400, 500 + target * 8);
        function frame(now) {
          const t = Math.min(1, (now - start) / duration);
          const eased = 1 - Math.pow(1 - t, 3);
          const value = Math.round(target * eased);
          el.textContent = useComma ? value.toLocaleString("en-US") : String(value);
          if (t < 1) requestAnimationFrame(frame); else el.textContent = finalText;
        }
        requestAnimationFrame(frame);
      });
    }, { threshold: 0.4 });
    els.forEach((el) => io.observe(el));
  }

  function init() {
    initTheme();
    initScroll();
    initReveal();
    initSpotlight();
    initRipple();
    initCounters();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
