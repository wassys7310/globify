/* Student workspace (Design phase 3). Progressive enhancement only: without it every panel is simply visible.
   - panels that become tabs (data-su-tabs) or a two-way switch (data-su-scopes)
   - linked highlighting between the cost chart and its table (data-su-slice) */
(function () {
  "use strict";

  /* One set of buttons for a group of panels, following the ARIA tabs pattern (arrow keys, Home, End). */
  function makeTabs(root, panels, label, cls, name) {
    if (panels.length < 2) return;
    const list = document.createElement("div");
    list.className = cls;
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-label", label);
    const tabs = panels.map((panel, i) => {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.setAttribute("role", "tab");
      const heading = panel.querySelector(".su-group");
      const count = heading?.querySelector(".tag-count");
      tab.textContent = name(panel, heading);
      if (count) tab.append(" ", count.cloneNode(true));
      if (heading) heading.hidden = true;
      panel.id = panel.id || `su-panel-${Math.random().toString(36).slice(2, 8)}`;
      tab.id = `${panel.id}-tab`;
      tab.setAttribute("aria-controls", panel.id);
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", tab.id);
      tab.addEventListener("click", () => show(i));
      list.append(tab);
      return tab;
    });
    function show(index, focus) {
      tabs.forEach((tab, i) => {
        tab.setAttribute("aria-selected", String(i === index));
        tab.tabIndex = i === index ? 0 : -1;
        panels[i].hidden = i !== index;
      });
      if (focus) tabs[index].focus();
    }
    list.addEventListener("keydown", (event) => {
      const at = tabs.indexOf(document.activeElement);
      const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tabs.length - 1 }[event.key];
      if (at < 0 || to === undefined) return;
      event.preventDefault();
      show((to + tabs.length) % tabs.length, true);
    });
    root.prepend(list);
    show(0);
  }

  document.querySelectorAll("[data-su-tabs]").forEach((root) => {
    makeTabs(root, Array.from(root.querySelectorAll("[data-su-panel]")), root.dataset.suTabs, "su-tabs",
      (panel, heading) => (heading.firstChild.textContent || "").trim());
  });

  document.querySelectorAll("[data-su-scopes]").forEach((root) => {
    makeTabs(root, Array.from(root.querySelectorAll("[data-su-scope]")), root.getAttribute("aria-label") || "Period", "su-tabs",
      (panel) => panel.dataset.suScope);
    const mark = (key) => {
      root.classList.toggle("is-marking", Boolean(key));
      root.querySelectorAll("[data-su-slice]").forEach((el) => el.classList.toggle("is-marked", el.dataset.suSlice === key));
    };
    root.addEventListener("pointerover", (event) => mark(event.target.closest("[data-su-slice]")?.dataset.suSlice));
    root.addEventListener("pointerleave", () => mark(null));
  });
})();
