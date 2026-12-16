(function () {
  var cards = document.querySelectorAll(".alert-card");
  var dirty = false;
  function show(card, left) {
    var m = Math.floor(left / 60), s = left % 60;
    card.querySelector(".countdown").textContent = m + ":" + (s < 10 ? "0" : "") + s;
  }
  cards.forEach(function (card) {
    var box = card.querySelector(".message-box");
    var count = card.querySelector(".char-count");
    box.addEventListener("input", function () { dirty = true; count.textContent = box.value.length; });
    show(card, parseInt(card.dataset.seconds, 10));
  });
  setInterval(function () {
    var expired = false;
    cards.forEach(function (card) {
      var left = parseInt(card.dataset.seconds, 10) - 1;
      card.dataset.seconds = Math.max(left, 0);
      show(card, Math.max(left, 0));
      if (left <= -2) expired = true;
    });
    if (expired) location.reload();
  }, 1000);
  setInterval(function () { if (!dirty) location.reload(); }, 20000);
})();
