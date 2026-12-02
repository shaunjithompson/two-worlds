// Product previews: draw each embedded screen at its real size, then scale it to fit its frame.
(function () {
  function fit() {
    document.querySelectorAll('.p-phone, .p-screen').forEach(function (box) {
      var f = box.querySelector('iframe'), w = box.classList.contains('p-phone') ? 390 : 1440;
      f.style.transform = 'scale(' + (box.clientWidth / w) + ')';
    });
  }
  addEventListener('resize', fit); fit();
  document.querySelectorAll('[data-pick]').forEach(function (b) { b.addEventListener('click', function () { requestAnimationFrame(fit); }); });
})();
