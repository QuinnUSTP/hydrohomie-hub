(function () {
  "use strict";

  var POLL_MS = 5000;

  var container = document.getElementById("nodes");
  var banner = document.getElementById("alert-banner");
  var updated = document.getElementById("updated");
  var connectionError = document.getElementById("connection-error");
  var emptyMessage = document.getElementById("empty");
  var apiUrl = container.dataset.apiUrl;
  var loginUrl = container.dataset.loginUrl;
  var firstRender = true;
  // Last level shown per node, so a poll only animates when the level changes
  var lastLevel = {};
  var SVG_NS = "http://www.w3.org/2000/svg";
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var RANK = { alert: 3, check: 2, normal: 1, offline: 0 };
  var gauge = document.getElementById("risk-gauge");
  var gaugeShown = null;  // level last drawn on the gauge
  var SURFACE = "M0 6 C60 1 180 11 240 6 C300 1 420 11 480 6 C540 1 660 11 720 6 C780 1 900 11 960 6 V12 H0 Z";

  var STATE = {
    alert: { label: "ALERT", card: "border-danger border-2", badge: "text-bg-danger" },
    check: { label: "CHECK", card: "border-warning border-2", badge: "text-bg-warning" },
    offline: { label: "OFFLINE", card: "border-secondary", badge: "text-bg-secondary" },
    normal: { label: "NORMAL", card: "border-success", badge: "text-bg-success" }
  };

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function formatTime(iso) {
    if (!iso) { return "never"; }
    return new Date(iso).toLocaleString([], {
      month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit"
    });
  }

  function formatDistance(cm) {
    return cm === null || cm === undefined ? "no echo" : cm.toFixed(1) + " cm";
  }

  function formatFloat(value) {
    if (value === null || value === undefined) { return "-"; }
    return value ? "HIGH" : "normal";
  }

  function row(label, value) {
    var line = el("div", "d-flex justify-content-between");
    line.appendChild(el("span", "text-body-secondary", label));
    line.appendChild(el("span", "fw-semibold", value));
    return line;
  }

  function recentTable(recent) {
    var details = el("details", "mt-2");
    details.appendChild(el("summary", "small text-body-secondary", "Recent readings"));
    var wrap = el("div", "table-responsive");
    var table = el("table", "table table-sm mb-0 small");
    var head = el("tr");
    ["Time", "Distance", "Float"].forEach(function (name) {
      head.appendChild(el("th", "", name));
    });
    var thead = el("thead");
    thead.appendChild(head);
    table.appendChild(thead);
    var body = el("tbody");
    recent.forEach(function (r) {
      var tr = el("tr");
      tr.appendChild(el("td", "text-nowrap", formatTime(r.time)));
      tr.appendChild(el("td", "", formatDistance(r.distance_cm)));
      tr.appendChild(el("td", "", formatFloat(r.float_triggered)));
      body.appendChild(tr);
    });
    table.appendChild(body);
    wrap.appendChild(table);
    details.appendChild(wrap);
    return details;
  }

  // Numbers count from the last shown value to the new one. With reduced
  // motion, or when nothing changed, the final text is set right away.
  function countUp(target, from, to, format) {
    if (reduceMotion.matches || from === to || from === null || from === undefined) {
      target.textContent = format(to);
      return;
    }
    var start = null;
    var DURATION = 900;
    function frame(now) {
      if (start === null) { start = now; }
      var t = Math.min(1, (now - start) / DURATION);
      var eased = 1 - Math.pow(1 - t, 3);
      target.textContent = format(from + (to - from) * eased);
      if (t < 1 && target.isConnected) { window.requestAnimationFrame(frame); }
      else { target.textContent = format(to); }
    }
    target.textContent = format(from);
    window.requestAnimationFrame(frame);
  }

  function levelText(node, pct) {
    return (node.sensor_height_cm * pct / 100).toFixed(1) + " cm (" + Math.round(pct) + "%)";
  }

  // Pick the zone that needs attention first: alert, then check, then normal,
  // then offline; within the same state, the higher water level wins.
  function riskiest(nodes) {
    var best = null;
    nodes.forEach(function (n) {
      if (!best) { best = n; return; }
      var a = RANK[n.state] || 0;
      var b = RANK[best.state] || 0;
      var la = n.level_pct === null || n.level_pct === undefined ? -1 : n.level_pct;
      var lb = best.level_pct === null || best.level_pct === undefined ? -1 : best.level_pct;
      if (a > b || (a === b && la > lb)) { best = n; }
    });
    return best;
  }

  function updateGauge(nodes) {
    if (!gauge) { return; }
    var top = riskiest(nodes);
    gauge.classList.toggle("d-none", !top);
    if (!top) { return; }
    var style = STATE[top.state] || STATE.normal;
    var hasLevel = top.level_pct !== null && top.level_pct !== undefined;
    var pct = hasLevel ? top.level_pct : 0;

    gauge.className = "card shadow-sm mb-3 risk-gauge gstate-" + top.state;
    if (gauge.dataset.drawn !== "1" && !reduceMotion.matches) {
      // First draw: start at 0 so the needle sweeps up to the level
      gauge.style.setProperty("--g", 0);
      void gauge.offsetWidth;
      window.requestAnimationFrame(function () { gauge.style.setProperty("--g", pct); });
    } else {
      gauge.style.setProperty("--g", pct);
    }
    gauge.dataset.drawn = "1";
    var alertLine = gauge.querySelector(".gauge-alert");
    var hasAlert = top.alert_pct !== null && top.alert_pct !== undefined;
    alertLine.style.display = hasAlert ? "" : "none";
    if (hasAlert) { alertLine.style.setProperty("--a", top.alert_pct); }

    var num = gauge.querySelector(".gauge-num");
    if (hasLevel) {
      countUp(num, gaugeShown === null ? 0 : gaugeShown, pct, function (v) { return Math.round(v) + "%"; });
      gaugeShown = pct;
    } else {
      num.textContent = "-";
      gaugeShown = null;
    }

    document.getElementById("gauge-zone").textContent = top.node_id + " " + top.name;
    var badge = document.getElementById("gauge-badge");
    badge.className = "badge " + style.badge;
    badge.textContent = style.label;
    document.getElementById("gauge-detail").textContent = hasLevel
      ? top.level_cm.toFixed(1) + " cm of " + top.sensor_height_cm + " cm sensor height"
      : (top.sensor_height_cm ? "No level reading yet" : "Sensor height not set, so the level is unknown");

    var counts = { alert: 0, check: 0, normal: 0, offline: 0 };
    nodes.forEach(function (n) { counts[n.state] = (counts[n.state] || 0) + 1; });
    var countsEl = document.getElementById("gauge-counts");
    countsEl.replaceChildren();
    ["alert", "check", "normal", "offline"].forEach(function (k) {
      if (!counts[k]) { return; }
      countsEl.appendChild(el("span", "gauge-count gauge-count-" + k, counts[k] + " " + STATE[k].label.toLowerCase()));
    });

    document.getElementById("gauge-label").textContent = "Highest risk: " + top.node_id + " " + top.name +
      ", " + style.label + (hasLevel ? ", water level " + Math.round(pct) + "%" : ", level unknown");
  }

  function formatLevel(node) {
    if (node.sensor_height_cm === null || node.sensor_height_cm === undefined) {
      return "sensor height not set";
    }
    if (node.level_cm === null || node.level_cm === undefined) { return "-"; }
    return node.level_cm.toFixed(1) + " cm (" + Math.round(node.level_pct) + "%)";
  }

  // Water that fills the card to the real level: 0% river bed, 100% sensor.
  // Decorative only (aria-hidden); the numbers stay in the text rows.
  function buildLevel(node) {
    var hasLevel = node.level_pct !== null && node.level_pct !== undefined;
    var hasAlert = node.alert_pct !== null && node.alert_pct !== undefined;
    if (!hasLevel && !hasAlert) { return null; }

    var level = el("div", "level lvl-" + (node.state || "normal"));
    level.setAttribute("aria-hidden", "true");

    if (hasLevel) {
      var to = node.level_pct;
      var from = lastLevel.hasOwnProperty(node.node_id) ? lastLevel[node.node_id] : 0;
      var water = el("div", "level-water" + (from !== to ? " rising" : ""));
      water.style.setProperty("--lvl", to + "%");
      water.style.setProperty("--from", from + "%");
      var svg = document.createElementNS(SVG_NS, "svg");
      svg.setAttribute("class", "level-surface");
      svg.setAttribute("viewBox", "0 0 960 12");
      svg.setAttribute("preserveAspectRatio", "none");
      var path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("d", SURFACE);
      svg.appendChild(path);
      water.appendChild(svg);
      level.appendChild(water);
      lastLevel[node.node_id] = to;
    } else {
      delete lastLevel[node.node_id];
    }

    if (hasAlert) {
      var line = el("div", "level-line");
      line.style.bottom = node.alert_pct + "%";
      level.appendChild(line);
    }
    return level;
  }

  function buildCard(node) {
    var previous = lastLevel.hasOwnProperty(node.node_id) ? lastLevel[node.node_id] : 0;
    var style = STATE[node.state] || STATE.normal;
    var col = el("div", "col-12 col-md-6 col-xl-4");
    var card = el("div", "card shadow-sm h-100 node-card " + style.card);
    var body = el("div", "card-body");
    var level = buildLevel(node);
    if (level) { card.appendChild(level); }

    var header = el("div", "d-flex justify-content-between align-items-start mb-2 gap-2");
    var titles = el("div");
    titles.appendChild(el("h2", "h5 mb-0", node.node_id + " - " + node.name));
    if (node.location) { titles.appendChild(el("small", "text-body-secondary", node.location)); }
    header.appendChild(titles);
    header.appendChild(el("span", "badge " + style.badge, style.label));
    body.appendChild(header);

    var levelRow = row("Water level", formatLevel(node));
    body.appendChild(levelRow);
    if (node.level_pct !== null && node.level_pct !== undefined && previous !== node.level_pct) {
      countUp(levelRow.lastChild, previous, node.level_pct, function (v) {
        return v === node.level_pct ? formatLevel(node) : levelText(node, v);
      });
    }
    body.appendChild(row("Water distance", formatDistance(node.distance_cm)));
    body.appendChild(row(
      "Alert level",
      node.alert_distance_cm === null ? "not set" : "<= " + node.alert_distance_cm + " cm"
    ));
    body.appendChild(row("Float switch", formatFloat(node.float_triggered)));
    body.appendChild(row("Last data", formatTime(node.last_seen)));
    if (node.alert_since) { body.appendChild(row("Alert since", formatTime(node.alert_since))); }
    if (node.state === "alert" && !node.online) {
      body.appendChild(el("div", "text-danger small mt-1", "Node is offline. Data may be old."));
    }
    if (node.recent.length) { body.appendChild(recentTable(node.recent)); }

    card.appendChild(body);
    col.appendChild(card);
    return col;
  }

  function openDetails() {
    var open = {};
    container.querySelectorAll("[data-node]").forEach(function (col) {
      var details = col.querySelector("details");
      open[col.dataset.node] = details ? details.open : false;
    });
    return open;
  }

  function render(data) {
    var wasOpen = openDetails();
    container.replaceChildren();
    container.classList.toggle("enter", firstRender);

    var alerting = data.nodes.filter(function (n) { return n.state === "alert"; });
    if (alerting.length) {
      banner.textContent = "FLOOD ALERT: " + alerting.map(function (n) {
        return n.name + " (" + n.node_id + ")";
      }).join(", ");
      banner.classList.remove("d-none");
    } else {
      banner.classList.add("d-none");
    }

    emptyMessage.classList.toggle("d-none", data.nodes.length > 0);
    updateGauge(data.nodes);

    data.nodes.forEach(function (node) {
      var col = buildCard(node);
      col.dataset.node = node.node_id;
      var details = col.querySelector("details");
      if (details && wasOpen[node.node_id]) { details.open = true; }
      container.appendChild(col);
    });

    updated.textContent = "Updated " + new Date().toLocaleTimeString();
    firstRender = false;
  }

  function poll() {
    fetch(apiUrl, {
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    })
      .then(function (response) {
        if (response.status === 401 || response.status === 403) {
          window.location.href = loginUrl;
          return null;
        }
        if (!response.ok) { throw new Error("HTTP " + response.status); }
        return response.json();
      })
      .then(function (data) {
        if (data) {
          render(data);
          connectionError.classList.add("d-none");
        }
      })
      .catch(function () {
        connectionError.classList.remove("d-none");
      });
  }

  poll();
  setInterval(function () {
    if (document.visibilityState === "visible") { poll(); }
  }, POLL_MS);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible") { poll(); }
  });
})();