/* HydroHomie theme: light, dark or auto (follow Windows).
   Loaded in <head> without defer so the right colours are set before the
   first paint. Signed-in choices are saved on the hub, because the desktop
   window runs in private mode and forgets browser storage when it closes. */
(function () {
  "use strict";

  var root = document.documentElement;
  var KEY = "hh-theme";
  var VALID = { auto: 1, light: 1, dark: 1 };
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var calm = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;

  function stored() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }
  function remember(value) {
    try { localStorage.setItem(KEY, value); } catch (e) { /* private mode */ }
  }

  // Signed-in pages carry the saved choice; signed-out pages fall back to this browser.
  var pref = root.getAttribute("data-theme-pref");
  if (!VALID[pref] || (root.getAttribute("data-theme-source") === "local")) {
    pref = VALID[stored()] ? stored() : "auto";
  }

  function resolved(choice) {
    if (choice === "auto") { return media && media.matches ? "dark" : "light"; }
    return choice;
  }

  function apply(choice) {
    pref = choice;
    var mode = resolved(choice);
    root.setAttribute("data-theme-pref", choice);
    root.setAttribute("data-bs-theme", mode);
    root.style.colorScheme = mode;
    var buttons = document.querySelectorAll("[data-theme-choice]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute("aria-pressed", String(buttons[i].getAttribute("data-theme-choice") === choice));
    }
  }

  apply(pref);

  if (media) {
    var onSystemChange = function () { if (pref === "auto") { apply("auto"); } };
    if (media.addEventListener) { media.addEventListener("change", onSystemChange); }
    else if (media.addListener) { media.addListener(onSystemChange); }
  }

  // Water-ripple reveal from the button that was pressed (Chromium / WebView2).
  function switchWithRipple(choice, origin) {
    var changes = resolved(choice) !== root.getAttribute("data-bs-theme");
    if (!changes || !document.startViewTransition || (calm && calm.matches)) {
      apply(choice);
      return;
    }
    var box = origin.getBoundingClientRect();
    root.style.setProperty("--hh-ripple-x", Math.round(box.left + box.width / 2) + "px");
    root.style.setProperty("--hh-ripple-y", Math.round(box.top + box.height / 2) + "px");
    root.classList.add("hh-rippling");
    var done = function () { root.classList.remove("hh-rippling"); };
    var transition = document.startViewTransition(function () { apply(choice); });
    transition.finished.then(done, done);
  }

  function save(form, choice) {
    remember(choice);
    if (!form || !form.getAttribute("action")) { return; }
    var data = new FormData(form);
    data.set("theme", choice);
    fetch(form.getAttribute("action"), {
      method: "POST",
      body: data,
      credentials: "same-origin",
      headers: { "X-Requested-With": "fetch" }
    }).catch(function () { /* the choice still applies to this page */ });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest ? event.target.closest("[data-theme-choice]") : null;
    if (!button) { return; }
    event.preventDefault();
    var choice = button.getAttribute("data-theme-choice");
    if (!VALID[choice]) { return; }
    switchWithRipple(choice, button);
    save(button.form, choice);
  });

  document.addEventListener("DOMContentLoaded", function () {
    apply(pref);
    // Colour fades only after the first paint, so pages never flash on load.
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () { root.classList.add("theme-ready"); });
    });
  });
})();
