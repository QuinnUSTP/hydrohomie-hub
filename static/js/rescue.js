(function () {
  var root = document.getElementById('rescue');
  var list = document.getElementById('rescue-list');
  var btn = document.getElementById('sound-btn');
  var warn = document.getElementById('sound-warning');
  var lost = document.getElementById('hub-lost');
  var stateUrl = root.getAttribute('data-state-url');
  var sig = root.getAttribute('data-signature');
  var kind = root.getAttribute('data-alarm') || '';
  var ctx = null;
  var timer = null;
  var PATTERNS = {
    TRAPPED: [[900, 0.15], [600, 0.15], [900, 0.15], [600, 0.15]],
    MEDICAL: [[800, 0.2], [0, 0.1], [800, 0.2]],
    EVACUATION: [[650, 0.5]],
    OTHER: [[700, 0.25]]
  };
  function beep(freq, dur, at) {
    var osc = ctx.createOscillator();
    var gain = ctx.createGain();
    osc.type = 'square';
    osc.frequency.value = freq;
    gain.gain.value = 0.25;
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(at);
    osc.stop(at + dur);
  }
  function play() {
    if (!ctx || !kind) { return; }
    var t = ctx.currentTime;
    (PATTERNS[kind] || PATTERNS.OTHER).forEach(function (p) {
      if (p[0] > 0) { beep(p[0], p[1], t); }
      t += p[1] + 0.05;
    });
  }
  function refreshAlarm() {
    if (timer) { clearInterval(timer); timer = null; }
    if (kind && !ctx) { warn.classList.remove('d-none'); } else { warn.classList.add('d-none'); }
    if (kind && ctx) { play(); timer = setInterval(play, 2000); }
  }
  btn.addEventListener('click', function () {
    if (!ctx) {
      var AC = window.AudioContext || window.webkitAudioContext;
      ctx = new AC();
    }
    ctx.resume();
    btn.textContent = 'Alarm sound is on';
    btn.className = 'btn btn-sm btn-success';
    beep(700, 0.2, ctx.currentTime);
    refreshAlarm();
  });
  function poll() {
    fetch(stateUrl, { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) { throw new Error(r.status); } return r.json(); })
      .then(function (d) {
        lost.classList.add('d-none');
        if (d.signature !== sig) { sig = d.signature; list.innerHTML = d.html; }
        if ((d.alarm_kind || '') !== kind) { kind = d.alarm_kind || ''; refreshAlarm(); }
      })
      .catch(function () { lost.classList.remove('d-none'); });
  }
  list.addEventListener('submit', function (e) {
    e.preventDefault();
    var form = e.target;
    fetch(form.action, {
      method: 'POST', body: new FormData(form), credentials: 'same-origin',
      headers: { 'X-Requested-With': 'fetch' }
    }).then(poll, poll);
  });
  refreshAlarm();
  setInterval(poll, 3000);
})();
