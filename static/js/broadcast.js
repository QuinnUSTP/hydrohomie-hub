(function () {
  var box = document.getElementById("message");
  var count = document.getElementById("char-count");
  if (box && count) {
    box.addEventListener("input", function () { count.textContent = box.value.length; });
  }
})();
