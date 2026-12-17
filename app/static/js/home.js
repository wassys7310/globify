/* Homepage interactions (vanilla JS, no dependencies): the destination globe, the region filter,
   the budget slider and keeping the selected journey stop in view. Everything is progressive
   enhancement: without this file the page shows the same links and numbers.
   Tabs, menus, scroll reveal and count-up live in public.js and ui.js and are not repeated here. */
(function () {
  "use strict";
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- Destination globe ----------
     A dotted world drawn on a canvas. The stops are the links in .globe-stops, so the route, the names and
     the counts all come from the page. The globe turns to each stop in turn while a plane flies the route. */

  // Simplified coastlines as [longitude, latitude, ...], drawn for this site. Precise enough for dots only.
  const LAND = [
    [-17,15,-16,20,-17,21,-13,28,-10,30,-9.5,32,-6,35.5,-2,35,3,37,10,37.3,11,34,15,32.3,20,31,23,32.7,29,31,32.5,31.2,34,27.5,36,23,37.5,19,39.5,15.5,43,12,44.5,10.5,51,12,50.5,8.5,47,4,42,-1,39.5,-5,40.5,-11,40.5,-15,35,-20,35.5,-24,32.7,-26,32,-29,28,-33,22,-34.2,18.5,-34.2,18,-31.5,15,-26.5,13,-21,12,-17,13.7,-11,12,-5.5,9,-1,9.5,4,6,4.3,4,6.4,-2,4.8,-7.5,4.4,-12,7.5,-14,10.5,-16.8,12.5],
    [49.3,-12,50.3,-15.5,47.5,-24.5,45,-25.5,43.3,-22.5,44.3,-17,47,-15],
    [-9.2,37,-9,43,-2,43.5,-1.2,46,-4.5,48.3,-1.5,49.5,2,51,5,53.3,8.5,54,8,57,10.5,57.5,10.5,54.5,14,54,19,54.5,21,57,24,57.2,23.5,59.2,28,59.8,30,60,25,60.2,21.5,61,21.5,63,25.3,65,22,65.8,17.5,62,17.2,60.7,18.8,59.8,16.5,57,14.3,55.5,12.8,55.6,11,59,7,58,5.2,60,5.3,62,10,64,14,67.5,20,70,26,71,31,70,41,67,40,66,34,66.7,38,64.2,44,66,44,68.4,54,68.3,60,69.5,68,68.5,67,71.5,69,73,73,71.5,80,72.8,87,75,100,77,104,77.6,113,74,128,73,140,72.5,160,70,170,69.5,180,68.5,180,65.3,177,64.7,179,62.5,170,60,163.5,59.7,162,56,157,51.2,155.8,56.5,163,61.5,156,61.5,151,59.2,142,59,135.5,54.7,141,53,140.3,48.5,135,43.5,131,42.7,128,40,129.3,37,129,35.2,126.5,34.5,126.5,37.5,125,39.7,121.5,39,122,40.7,118,39.1,119,37.3,122.5,37.2,119.3,35,121.8,31.5,121.7,28.5,118.5,24.7,114,22.3,110,21,108,21.5,105.8,19,109,13,108.8,11.5,106.8,10.2,105,8.8,104.8,10.5,102,12.5,100.5,13.4,99.3,9.8,103.3,4.5,104,1.4,101,3,100.3,6.3,98.3,8.2,98.5,13,97.3,16.8,94.3,16,94.2,19,91.5,22.6,88.5,21.7,86.8,20.5,82.3,16.7,80.2,15,80,11.5,77.6,8.1,76,11,73,17,72.7,21,70,21,69,22.5,66.8,25,61.5,25.2,57,27,54,26.6,51,28,49.5,30,48,30,50,26.5,51.3,25.5,52,24,54.5,24.3,56.3,26,57,24,59.7,22.4,57.7,19,55,17,52,15.6,45,12.8,43.3,12.8,42.7,16.5,39,21.5,35.2,28,34.5,31.3,36,35,36,36.7,31,36.5,27.5,36.8,26.3,39.5,29,41.1,35,42,41,41.3,39,44,37.5,47,35,46.2,33.5,44.5,32.5,46,30.5,46.4,28.5,44,28,42,29,41.2,26,40.7,23.8,40.3,24,38,22.8,36.6,21.3,38,19.4,41,19,42.2,15,44.5,13.7,45.6,12.4,45,13.6,43.5,16,41.8,18.4,40,16.8,40.3,16,38,15.6,40,12.5,41.7,10.3,43.5,8.5,44.3,6,43.1,3.2,43.2,3,41.8,0,39.5,-0.3,38,-2,36.8,-5.5,36.1],
    [-5.5,50,1.3,51.2,1.6,52.7,-0.2,54,-1.8,55.8,-2,57.6,-4,58.6,-6,56.5,-3.2,54.8,-4.8,52.8,-3,51.4],
    [-6.2,52.2,-6,54,-7.5,55.3,-10,54,-10,51.7], [-24,65.5,-22,64,-18.5,63.4,-13.8,65,-16,66.4],
    [12,78,22,77.5,25,80,15,79.8], [52,71,57,71,68,76.5,60,76], [12.5,38,15.5,38.2,15,36.7], [8.3,39,9.7,39.2,9.4,43,8.4,41],
    [131,34.2,135.8,33.6,140,35.2,142,39.5,141.3,41.4,139.8,39,136.8,37,132.5,35.5], [130,31.3,131.8,32.8,131,34,129.7,33],
    [140,42,143.2,42.2,145.4,43.3,141.8,45.4,140.4,43.2], [142,46,143.5,49.3,143,54,142,52], [120.2,23,121,22.2,121.9,25,121,25],
    [120.5,14,122,14,122.2,18.4,120.6,18.4], [122,7,126,6.5,126.2,9.5,124,11.5,122.8,10],
    [109,1.5,110,-2.8,114.5,-4,116.5,-2,119,1,117.5,4.3,117,7,113,3.3], [95.3,5.5,98.5,3.5,103.5,-0.5,106,-3,105.7,-5.8,102,-4,98.7,1.5],
    [105.3,-6.5,108.5,-6.6,114.3,-7.6,114.3,-8.6,106.5,-7.4], [119.5,-5.3,120.5,-3,122.5,-5,121.5,-1.5,123.3,-0.9,125,1.5,120,1,119,-3.2],
    [131,-0.8,134.2,-0.9,137.8,-1.5,144.5,-3.9,147.8,-6,150.6,-10.5,147,-9.5,143,-9.1,138,-8.2,138,-5.5,133,-4], [79.9,8,80.2,9.7,81.8,7.5,80.6,6],
    [114,-22,114,-26.5,115.7,-31.7,115,-34.3,118,-35,123.5,-34,131,-31.5,135.5,-34.8,138,-33.5,140,-37.8,144,-38.3,146.4,-39,150,-37.5,151.5,-33,153.5,-28.5,153,-25,149,-20.5,146,-19,145.3,-15,142.5,-10.8,141,-17,139,-17.5,135.5,-15,136.8,-12.2,132.5,-11.4,130,-14.5,126.5,-14,122.3,-17.5,119,-20],
    [144.8,-40.9,148.2,-40.9,147,-43.5], [173,-34.5,176,-37.6,178.4,-37.7,176.5,-41,174.8,-41.3,174,-39.3], [172.7,-40.6,174.2,-41.7,171,-45,169,-46.6,166.6,-45.8],
    [-168,65.7,-162,66.5,-166,68.5,-156.5,71.3,-141,69.7,-128,70,-115,68.2,-108,68,-96,68.2,-94,71.8,-90,69,-85,69.5,-82,67,-87,64.5,-94,61,-94.5,58.7,-92.5,57,-82.3,55,-82,52.8,-80,51.3,-78.8,54.5,-76.7,57,-78,62.4,-73,62,-69.5,59,-64.5,60.3,-61,56,-56,52.5,-60,50.2,-66,50.2,-70,47.3,-65,48.8,-64.5,46.3,-60.5,46.8,-66,43.6,-70.5,43.3,-70,41.7,-74,40.5,-76,37,-75.6,35.2,-81,31.5,-80.1,26.5,-81.1,25.2,-82.8,28,-84,30,-89.5,30.2,-91,29.2,-97,28,-97.7,22,-95.5,18.5,-91,18.7,-90.3,21,-87,21.4,-88.2,17,-88,15.8,-83.4,15,-83.7,11,-81,8.8,-77.5,8.6,-78,7.3,-80.3,7.4,-83,8.3,-85.8,10,-87.7,13,-94,16.1,-97,15.8,-105.5,20,-106,23,-112.5,30,-114.7,31.5,-109.6,23,-114,28,-117.2,32.7,-120.7,34.6,-124.2,40.2,-124,46.5,-123,49,-128,51.5,-130.5,54.5,-135,58.7,-140,59.8,-148,60.5,-152,59,-158.5,56,-164.5,54.7,-157.5,58.7,-162,59,-165,61.5,-161,64.5],
    [-62,66.5,-68,63,-78,64.8,-73,68,-79,70,-88.5,71,-88,73.5,-80,73.7,-72,71.3], [-116,69,-102,69.5,-105,73,-117,73], [-88,77,-78,76.5,-62,82,-75,83,-92,81],
    [-59,47.7,-53,46.8,-55.6,51.5], [-44,60,-51,64,-54,70,-60,76,-72,78.5,-60,82,-32,83.5,-12,81.5,-20,75,-22.5,70.3,-38,65.5],
    [-84.8,21.9,-80.5,23.1,-74.2,20.2,-77.6,19.9,-80,21.6], [-74.4,18.3,-72.8,19.9,-68.5,18.6,-71.3,17.8],
    [-77.5,8.6,-71.5,12.2,-62,10.7,-57,6,-51,4,-50,0,-44,-2.5,-35.2,-5.5,-35,-9,-39,-13.5,-39.3,-18,-41.5,-22.5,-48,-25.5,-48.7,-28.5,-53.5,-34,-58.2,-34,-57,-36.5,-62,-39,-65,-41,-65.5,-45,-69,-50.5,-68.3,-53,-66,-55,-71,-54,-75,-50,-73.5,-42,-73.3,-37.5,-71.5,-31,-70.2,-20,-75.8,-14.7,-81.2,-6,-80.2,-2.5,-77.5,2.5,-78,7.3],
  ];
  const CASPIAN = [47,45,51,46.5,53,45,51,43,53.5,40.5,54,37,50,37.3,49,40.5,47.5,43];
  const RAD = Math.PI / 180;

  function inside(poly, x, y) {
    let hit = false;
    for (let i = 0, j = poly.length - 2; i < poly.length; j = i, i += 2) {
      if ((poly[i + 1] > y) !== (poly[j + 1] > y) &&
          x < (poly[j] - poly[i]) * (y - poly[i + 1]) / (poly[j + 1] - poly[i + 1]) + poly[i]) hit = !hit;
    }
    return hit;
  }
  const vector = (lat, lng) => {
    const a = lat * RAD, b = lng * RAD;
    return [Math.cos(a) * Math.sin(b), Math.sin(a), Math.cos(a) * Math.cos(b)];
  };
  function landDots(step) {
    const dots = [];
    for (let lat = -56; lat <= 83; lat += step) {
      const gap = step / Math.max(0.12, Math.cos(lat * RAD));
      for (let lng = -180; lng < 180; lng += gap) {
        if (LAND.some((poly) => inside(poly, lng, lat)) && !inside(CASPIAN, lng, lat)) dots.push(vector(lat, lng));
      }
    }
    return dots;
  }

  function initGlobe(root) {
    const canvas = root.querySelector("canvas");
    const ctx = canvas.getContext && canvas.getContext("2d");
    const links = [...root.querySelectorAll(".globe-stop")];
    if (!ctx || !links.length) { canvas.hidden = true; return; }
    const toggle = root.querySelector("[data-globe-toggle]");
    const stops = links.map((link) => {
      const lat = parseFloat(link.dataset.lat), lng = parseFloat(link.dataset.lng);
      return { link, lat, lng, v: vector(lat, lng) };
    });
    const dots = landDots(2.4);
    const HOLD = 3400, FLIGHT = 1900;          // milliseconds at a stop, and flying to the next one
    let size = 0, ratio = 1;
    let lng0 = stops[0].lng, lat0 = 16;        // the point facing the visitor
    let from = 0, to = 0, started = 0, turn = null;
    let playing = !reduceMotion, held = false, visible = true, dragging = null, frame = 0;

    const viewLat = (lat) => Math.max(-28, Math.min(38, lat * 0.62));
    function mark(i) { stops.forEach((s, n) => s.link.classList.toggle("is-current", n === i)); }

    function flyTo(i, now) {
      if (i === to && !turn && started) return;
      from = to; to = i; started = now;
      let d = (stops[i].lng - lng0) % 360;
      if (d > 180) d -= 360;
      if (d < -180) d += 360;
      turn = { lng: lng0, lat: lat0, dLng: d, dLat: viewLat(stops[i].lat) - lat0 };
      mark(i);
      if (reduceMotion) { lng0 += d; lat0 = viewLat(stops[i].lat); turn = null; }
      request();
    }

    function resize() {
      const width = canvas.clientWidth;
      ratio = Math.min(2, window.devicePixelRatio || 1);
      if (width && (width !== size || canvas.width !== Math.round(width * ratio))) {
        size = width;
        canvas.width = canvas.height = Math.round(width * ratio);
      }
      request();
    }

    function draw(now) {
      frame = 0;
      const t = turn ? Math.min(1, (now - started) / FLIGHT) : 1;
      const ease = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      if (turn) {
        lng0 = turn.lng + turn.dLng * ease;
        lat0 = turn.lat + turn.dLat * ease;
        if (t >= 1) turn = null;
      }
      const sinLng = Math.sin(lng0 * RAD), cosLng = Math.cos(lng0 * RAD);
      const sinLat = Math.sin(lat0 * RAD), cosLat = Math.cos(lat0 * RAD);
      const R = size * 0.43, C = size / 2;
      const project = (v, lift) => {
        const x = v[0] * cosLng - v[2] * sinLng, z = v[0] * sinLng + v[2] * cosLng, k = R * (lift || 1);
        return [C + k * x, C - k * (cosLat * v[1] - sinLat * z), sinLat * v[1] + cosLat * z];
      };
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, size, size);

      // The sphere, lit from the upper left, with a thin rim of light.
      const body = ctx.createRadialGradient(C - R * 0.4, C - R * 0.5, R * 0.1, C, C, R);
      body.addColorStop(0, "#2b52c4"); body.addColorStop(0.55, "#17337f"); body.addColorStop(1, "#0d2050");
      ctx.fillStyle = body;
      ctx.beginPath(); ctx.arc(C, C, R, 0, 7); ctx.fill();
      ctx.strokeStyle = "rgba(160,186,255,.4)"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(C, C, R + 0.5, 0, 7); ctx.stroke();

      const r = Math.max(1, size / 400);
      for (const v of dots) {
        const p = project(v);
        if (p[2] <= 0.02) continue;
        ctx.globalAlpha = 0.25 + 0.7 * p[2];
        ctx.fillStyle = "#bcd0ff";
        ctx.beginPath(); ctx.arc(p[0], p[1], r * (0.65 + 0.5 * p[2]), 0, 7); ctx.fill();
      }
      ctx.globalAlpha = 1;

      // The route from the previous stop, drawn as far as the plane has flown.
      if (from !== to) {
        const a = stops[from].v, b = stops[to].v;
        const angle = Math.acos(Math.max(-1, Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))) || 0.001;
        const height = 0.06 + 0.2 * (angle / Math.PI);
        const at = (k) => {
          const p = Math.sin((1 - k) * angle) / Math.sin(angle), q = Math.sin(k * angle) / Math.sin(angle);
          return project([a[0] * p + b[0] * q, a[1] * p + b[1] * q, a[2] * p + b[2] * q], 1 + height * Math.sin(k * Math.PI));
        };
        const seen = (p) => p[2] > 0 || Math.hypot(p[0] - C, p[1] - C) > R;
        ctx.strokeStyle = "#2cc7b4"; ctx.lineWidth = 2; ctx.lineCap = "round";
        ctx.beginPath();
        let pen = false;
        for (let i = 0; i <= 48; i++) {
          const p = at(ease * i / 48);
          if (!seen(p)) { pen = false; continue; }
          pen ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]);
          pen = true;
        }
        ctx.stroke();
        const tip = at(ease), back = at(Math.max(0, ease - 0.02));
        if (t < 1 && seen(tip)) {
          ctx.save();
          ctx.translate(tip[0], tip[1]); ctx.rotate(Math.atan2(tip[1] - back[1], tip[0] - back[0]));
          ctx.fillStyle = "#fff";
          ctx.beginPath(); ctx.moveTo(10, 0); ctx.lineTo(-6, 6); ctx.lineTo(-3, 0); ctx.lineTo(-6, -6); ctx.closePath(); ctx.fill();
          ctx.restore();
        }
      }

      stops.forEach((s, i) => {
        const p = project(s.v);
        s.at = p[2] > 0.05 ? p : null;
        if (!s.at) return;
        const here = i === to;
        if (here) {
          const pulse = reduceMotion || !playing ? 0.5 : (now / 1600) % 1;
          ctx.strokeStyle = `rgba(246,181,69,${0.75 * (1 - pulse)})`; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(p[0], p[1], 6 + 14 * pulse, 0, 7); ctx.stroke();
        }
        ctx.fillStyle = "#2cc7b4"; ctx.strokeStyle = "#0b1b3a"; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(p[0], p[1], here ? 6.5 : 4.5, 0, 7); ctx.fill(); ctx.stroke();
      });

      if (playing && !held && !dragging && !turn && now - started > FLIGHT + HOLD) flyTo((to + 1) % stops.length, now);
      if (turn || (playing && visible)) request();
    }
    function request() { if (!frame && visible && size) frame = requestAnimationFrame(draw); }

    // Pointing at or focusing a flag turns the globe to it and holds the tour there.
    stops.forEach((s, i) => {
      s.link.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") { held = true; flyTo(i, performance.now()); } });
      s.link.addEventListener("focus", () => { held = true; flyTo(i, performance.now()); });
      const release = () => { held = false; started = performance.now() - FLIGHT; request(); };
      s.link.addEventListener("pointerleave", release);
      s.link.addEventListener("blur", release);
    });

    // Drag to turn the globe by hand; a tap on a pin flies to that stop.
    canvas.addEventListener("pointerdown", (e) => {
      dragging = { x: e.clientX, y: e.clientY, lng: lng0, lat: lat0 };
      turn = null;
      canvas.setPointerCapture(e.pointerId);
      canvas.classList.add("is-dragging");
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      const k = 180 / (Math.PI * size * 0.43);
      lng0 = dragging.lng - (e.clientX - dragging.x) * k;
      lat0 = Math.max(-60, Math.min(60, dragging.lat + (e.clientY - dragging.y) * k));
      request();
    });
    const drop = () => { dragging = null; started = performance.now() - FLIGHT; canvas.classList.remove("is-dragging"); request(); };
    canvas.addEventListener("pointerup", (e) => {
      const tap = dragging && Math.hypot(e.clientX - dragging.x, e.clientY - dragging.y) < 6;
      drop();
      if (!tap) return;
      const box = canvas.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
      const hit = stops.findIndex((s) => s.at && Math.hypot(s.at[0] - x, s.at[1] - y) < 18);
      if (hit >= 0) flyTo(hit, performance.now());
    });
    canvas.addEventListener("pointercancel", drop);

    if (toggle && !reduceMotion) {
      toggle.hidden = false;
      toggle.addEventListener("click", () => {
        playing = !playing;
        toggle.setAttribute("aria-label", playing ? "Pause the globe" : "Play the globe");
        toggle.querySelector("[data-icon-pause]").hidden = !playing;
        toggle.querySelector("[data-icon-play]").hidden = playing;
        started = performance.now() - FLIGHT;
        request();
      });
    }

    if ("IntersectionObserver" in window) {
      new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; request(); }).observe(canvas);
    }
    lat0 = viewLat(stops[0].lat);
    started = performance.now() - FLIGHT;
    mark(0);
    resize();
    if ("ResizeObserver" in window) new ResizeObserver(resize).observe(canvas);
    else window.addEventListener("resize", resize, { passive: true });
  }

  /* ---------- Destinations by region ---------- */
  function initRegions(root) {
    const buttons = [...root.querySelectorAll("[data-region]")];
    const items = [...root.querySelectorAll("[data-in]")];
    const status = root.querySelector("[data-region-status]");
    const grid = root.querySelector(".dest-grid");
    buttons.forEach((button) => button.addEventListener("click", () => {
      buttons.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
      let shown = 0;
      items.forEach((item) => {
        item.hidden = !item.dataset.in.split(" ").includes(button.dataset.region);
        item.classList.remove("is-entering");
        if (!item.hidden) {
          item.style.setProperty("--enter-delay", Math.min(shown, 8) * 40 + "ms");
          shown += 1;
        }
      });
      void grid.offsetWidth;                   // restart the entrance animation
      items.forEach((item) => { if (!item.hidden) item.classList.add("is-entering"); });
      grid.scrollLeft = 0;
      if (status) status.textContent = `Showing ${shown} destination${shown === 1 ? "" : "s"}`;
    }));
  }

  /* ---------- Budget slider: a month's spending over a year ---------- */
  function initBudget(root) {
    const range = root.querySelector('input[type="range"]');
    const money = (n) => "€" + n.toLocaleString("en-US");
    const update = () => {
      const month = Number(range.value);
      root.querySelector("[data-month]").textContent = money(month);
      root.querySelector("[data-year]").textContent = money(month * 12);
      range.setAttribute("aria-valuetext", `${money(month)} a month, ${money(month * 12)} a year`);
    };
    range.addEventListener("input", update);
    update();
  }

  /* ---------- Journey on small screens: keep the selected stop in view ---------- */
  function initRoute(track) {
    track.addEventListener("click", (e) => centre(e.target.closest('[role="tab"]')));
    track.addEventListener("focusin", (e) => centre(e.target.closest('[role="tab"]')));
    function centre(tab) {
      if (!tab || track.scrollWidth <= track.clientWidth) return;
      const left = tab.getBoundingClientRect().left - track.getBoundingClientRect().left + track.scrollLeft;
      track.scrollTo({ left: left - (track.clientWidth - tab.offsetWidth) / 2, behavior: reduceMotion ? "auto" : "smooth" });
    }
  }

  document.querySelectorAll("[data-globe]").forEach(initGlobe);
  document.querySelectorAll("[data-regions]").forEach(initRegions);
  document.querySelectorAll("[data-budget-demo]").forEach(initBudget);
  document.querySelectorAll(".route-track").forEach(initRoute);
})();
