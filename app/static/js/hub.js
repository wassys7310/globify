/* Detail pages (university, program, country, scholarship): the section links become tabs.
   Without JavaScript every panel is shown and the links jump to it.
   The address keeps working both ways: #panel-fees opens a tab, #costs-title opens the tab that holds that heading. */
(function () {
  "use strict";
  const nav = document.querySelector("[data-tabs]");
  if (!nav) return;
  const tabs = [...nav.querySelectorAll("a[href^='#']")];
  const panels = tabs.map((tab) => document.getElementById(tab.hash.slice(1)));
  if (!tabs.length || panels.includes(null)) return;
  const bar = nav.closest(".hub-tabs-bar");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // The landmark keeps its name; the list of tabs inside it gets the tab roles.
  const list = document.createElement("div");
  list.className = "hub-tab-list";
  list.setAttribute("role", "tablist");
  list.setAttribute("aria-label", "Sections");
  list.append(...tabs);
  nav.append(list);
  tabs.forEach((tab, i) => {
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", panels[i].id);
    panels[i].setAttribute("role", "tabpanel");
    panels[i].setAttribute("aria-labelledby", tab.id);
  });
  document.documentElement.classList.add("has-tabs");

  function select(index, focus) {
    tabs.forEach((tab, i) => {
      const on = i === index;
      tab.setAttribute("aria-selected", String(on));
      tab.tabIndex = on ? 0 : -1;
      panels[i].hidden = !on;
    });
    const tab = tabs[index];
    if (focus) tab.focus({ preventScroll: true });
    list.scrollTo({ left: tab.offsetLeft - (list.clientWidth - tab.offsetWidth) / 2, behavior: calm ? "auto" : "smooth" });
    edges();
  }

  // Fades at the ends show that more tabs can be scrolled into view.
  function edges() {
    nav.classList.toggle("more-left", list.scrollLeft > 4);
    nav.classList.toggle("more-right", list.scrollLeft + list.clientWidth < list.scrollWidth - 4);
  }
  list.addEventListener("scroll", edges, { passive: true });
  window.addEventListener("resize", edges);

  // Scrolls an element to just below the sticky header and tabs. `up` only ever scrolls back up.
  function reach(el, gap, up) {
    const top = el.getBoundingClientRect().top + window.scrollY - (parseFloat(getComputedStyle(bar).top) || 0) - bar.offsetHeight - gap;
    if (!up || window.scrollY > top) window.scrollTo({ top, behavior: "instant" });
  }
  const layout = panels[0].closest(".hub-layout") || panels[0].parentElement;
  const toTop = () => reach(layout, 0, true);

  // Opens the tab for an address. Returns false when the address is not part of this page's panels.
  function open(hash, options = {}) {
    let target = null;
    try { target = hash && document.getElementById(decodeURIComponent(hash.slice(1))); } catch (e) { return false; }
    if (!target) return false;
    const index = panels.findIndex((panel) => panel === target || panel.contains(target));
    if (index < 0) return false;
    select(index);
    if (target === panels[index]) {
      reach(layout, 0, !options.jump);
      if (options.focus) focusPanel(panels[index]);
    } else {
      reach(target, 50);
      if (options.focus) focusOn(target);
    }
    return true;
  }
  function focusOn(el) { el.tabIndex = -1; el.focus({ preventScroll: true }); }
  function focusPanel(panel) { const title = panel.querySelector("h2"); if (title) focusOn(title); }
  const remember = (hash) => history.replaceState(history.state, "", hash);

  list.addEventListener("click", (event) => {
    const tab = event.target.closest("[role=tab]");
    if (!tab || event.metaKey || event.ctrlKey || event.shiftKey || event.button) return;
    event.preventDefault();
    select(tabs.indexOf(tab), true);
    remember(tab.hash);
    toTop();
  });
  list.addEventListener("keydown", (event) => {
    const now = tabs.indexOf(document.activeElement);
    if (now < 0) return;
    const go = { ArrowRight: (now + 1) % tabs.length, ArrowLeft: (now - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[event.key];
    if (event.key === " " || event.key === "Enter") { event.preventDefault(); tabs[now].click(); return; }
    if (go === undefined) return;
    event.preventDefault();
    select(go, true);
    remember(tabs[go].hash);
    toTop();
  });
  // "Next", the record list, "Check requirements" and any other link into a panel.
  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href^='#']");
    if (!link || list.contains(link) || event.metaKey || event.ctrlKey || event.shiftKey) return;
    if (open(link.hash, { focus: true, jump: true })) { event.preventDefault(); remember(link.hash); }
  });
  window.addEventListener("hashchange", () => open(location.hash, { jump: true }));

  select(0);
  if (location.hash) window.requestAnimationFrame(() => open(location.hash, { jump: true }));
})();
