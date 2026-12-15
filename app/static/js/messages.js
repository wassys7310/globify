/* Messaging: send without reloading, poll for new messages, keep the thread scrolled to the latest. */
(function () {
  "use strict";
  const SP = window.Globify;
  const thread = document.querySelector("[data-thread]");
  const form = document.querySelector("[data-composer]");
  if (!thread || !SP) return;
  const POLL_MS = 10000;
  const input = form && form.querySelector("[data-composer-input]");
  const clock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });

  const escapeHtml = (text) => { const d = document.createElement("div"); d.textContent = text ?? ""; return d.innerHTML; };
  const scrollToEnd = () => { thread.scrollTop = thread.scrollHeight; };

  function localClocks(root) {
    root.querySelectorAll("time[data-local-clock]").forEach((el) => {
      const d = new Date(el.getAttribute("datetime"));
      if (!Number.isNaN(d.getTime())) el.textContent = clock.format(d);
    });
  }

  // Day dividers are rebuilt from local dates so they agree with the local times on each bubble.
  const dayFmt = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });
  function rebuildDays() {
    thread.querySelectorAll(".thread-day").forEach((el) => el.remove());
    let last = "";
    thread.querySelectorAll(".bubble").forEach((bubble) => {
      const d = new Date(bubble.querySelector("time").getAttribute("datetime"));
      if (Number.isNaN(d.getTime())) return;
      const key = d.toDateString();
      if (key !== last) {
        const li = document.createElement("li");
        li.className = "thread-day";
        li.textContent = dayFmt.format(d);
        bubble.before(li);
        last = key;
      }
    });
  }

  function append(message) {
    if (thread.querySelector(`[data-message-id="${message.id}"]`)) return;
    thread.querySelector(".thread-empty")?.remove();
    const li = document.createElement("li");
    li.className = `bubble ${message.mine ? "is-mine" : "is-theirs"}`;
    li.dataset.messageId = message.id;
    li.innerHTML = `<span class="visually-hidden">${message.mine ? "You" : "They"} said:</span>
      <p>${escapeHtml(message.body).replace(/\n/g, "<br>")}</p>
      <time class="bubble-time" datetime="${message.created_at}" data-local-clock></time>`;
    thread.appendChild(li);
    localClocks(li);
    rebuildDays();
    thread.dataset.after = Math.max(Number(thread.dataset.after) || 0, message.id);
  }

  async function poll() {
    if (document.visibilityState !== "visible") return;
    try {
      const url = `${thread.dataset.pollUrl}&after=${thread.dataset.after || 0}`;
      const data = await SP.api(url);
      const nearBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 80;
      data.messages.forEach(append);
      if (data.messages.length && nearBottom) scrollToEnd();
    } catch (e) { /* keep quiet; the next poll retries */ }
  }

  if (form && input) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const body = input.value.trim();
      if (!body) { input.focus(); return; }
      const button = form.querySelector('button[type="submit"]');
      button.disabled = true;
      try {
        const response = await fetch(form.action, {
          method: "POST",
          headers: { Accept: "application/json", "X-CSRFToken": form.elements.csrf_token.value },
          body: new FormData(form),
          credentials: "same-origin",
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Message not sent.");
        append(data.message);
        input.value = "";
        scrollToEnd();
      } catch (error) {
        SP.toast(error.message || "Message not sent.", "danger");
      } finally {
        button.disabled = false;
        input.focus();
      }
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        form.requestSubmit();
      }
    });
  }

  localClocks(thread);
  rebuildDays();
  scrollToEnd();
  setInterval(poll, POLL_MS);
})();
