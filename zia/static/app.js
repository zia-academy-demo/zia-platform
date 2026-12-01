document.addEventListener('click', function (e) {
  var t = e.target.closest('[data-open]');
  if (t) { var d = document.getElementById(t.dataset.open); if (d && d.showModal) d.showModal(); return; }
  if (e.target.closest('[data-close]')) { e.target.closest('dialog').close(); return; }
  var b = e.target.closest('[data-toggle]');
  if (b) { document.getElementById(b.dataset.toggle).classList.toggle('open'); return; }
  if (e.target.tagName === 'DIALOG') e.target.close();
});
document.addEventListener('submit', function (e) {
  var c = e.target.closest('[data-confirm]');
  if (c && !window.confirm(c.dataset.confirm)) e.preventDefault();
});
document.addEventListener('change', function (e) {
  if (e.target.hasAttribute('data-autosubmit')) e.target.form.submit();
});

/* placement test: one section per page, progress bar, listening via browser voice */
(function () {
  var form = document.getElementById('ptest');
  if (!form) return;
  if (form.dataset.server) {
    form.addEventListener('click', function (e) {
      var p = e.target.closest('[data-speak]');
      if (p && window.speechSynthesis) { window.speechSynthesis.cancel(); var u = new SpeechSynthesisUtterance(p.dataset.speak); u.lang = 'en-US'; u.rate = 0.9; window.speechSynthesis.speak(u); }
    });
    if (!window.speechSynthesis) form.querySelectorAll('details.tx').forEach(function (d) { d.open = true; });
    return;
  }
  var secs = Array.prototype.slice.call(form.querySelectorAll('.tsec'));
  var bar = document.getElementById('pbar'), idx = 0;
  function show(i) {
    idx = Math.max(0, Math.min(secs.length - 1, i));
    secs.forEach(function (s, k) { s.classList.toggle('on', k === idx); });
    if (bar) bar.style.width = Math.round(100 * (idx + 1) / secs.length) + '%';
    var prev = form.querySelector('[data-prev]'), next = form.querySelector('[data-next]'), sub = form.querySelector('[data-submit]');
    if (prev) prev.style.display = idx === 0 ? 'none' : '';
    if (next) next.style.display = idx === secs.length - 1 ? 'none' : '';
    if (sub) sub.style.display = idx === secs.length - 1 ? '' : 'none';
    window.scrollTo(0, 0);
  }
  form.addEventListener('click', function (e) {
    if (e.target.closest('[data-next]')) show(idx + 1);
    else if (e.target.closest('[data-prev]')) show(idx - 1);
    var p = e.target.closest('[data-speak]');
    if (p && window.speechSynthesis) {
      window.speechSynthesis.cancel();
      var u = new SpeechSynthesisUtterance(p.dataset.speak); u.lang = 'en-US'; u.rate = 0.9;
      window.speechSynthesis.speak(u);
    }
  });
  if (!window.speechSynthesis) form.querySelectorAll('details.tx').forEach(function (d) { d.open = true; });
  document.documentElement.classList.remove('no-js');
  show(0);
})();
