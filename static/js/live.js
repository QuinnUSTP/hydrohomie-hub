// Keeps list pages up to date without a reload.
// Any element with an id and data-live="<seconds>" is refreshed from the server on that interval.
// It waits while the tab is hidden or while someone is typing or clicking inside the element.
(function () {
  var parts = document.querySelectorAll('[data-live][id]');
  if (!parts.length) return;

  function busy(el) {
    var active = document.activeElement;
    return active && active !== document.body && el.contains(active) &&
      /^(INPUT|SELECT|TEXTAREA)$/.test(active.tagName);
  }

  var seconds = 60;
  parts.forEach(function (el) {
    var s = parseInt(el.getAttribute('data-live'), 10);
    if (s > 0 && s < seconds) seconds = s;
  });
  seconds = Math.max(3, seconds);

  var running = false;
  function refresh() {
    if (running || document.hidden) return;
    running = true;
    fetch(location.href, { credentials: 'same-origin', cache: 'no-store',
                           headers: { 'X-Requested-With': 'live-refresh' } })
      .then(function (r) {
        // Signed out or redirected (for example to the sign-in page): stop quietly.
        if (!r.ok || r.redirected) { throw new Error('stop'); }
        return r.text();
      })
      .then(function (html) {
        var doc = new DOMParser().parseFromString(html, 'text/html');
        parts.forEach(function (el) {
          var fresh = doc.getElementById(el.id);
          if (fresh && !busy(el) && fresh.innerHTML !== el.innerHTML) el.innerHTML = fresh.innerHTML;
        });
      })
      .catch(function () {})
      .then(function () { running = false; });
  }

  setInterval(refresh, seconds * 1000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) refresh(); });
})();
