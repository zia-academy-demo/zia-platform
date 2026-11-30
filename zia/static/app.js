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
