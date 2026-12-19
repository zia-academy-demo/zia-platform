/* «ترجم» under a note: the reader's own browser translates it, on this device.
 *
 * Nothing is sent anywhere and there is no account or subscription: the translation runs on the
 * browser's built-in translator (Chrome and Edge 138 and later ship it). A browser without it never
 * shows the button at all, so the button can never promise something it cannot do.
 * The result is cached in this browser per text and per language, so the same note is translated
 * once; when a note is edited its text changes, so it is translated again.
 */
(function () {
  var UI = (document.documentElement.getAttribute('lang') || 'ar').slice(0, 2);
  var tag = document.getElementById('tr-script');
  var L = (tag && tag.dataset) || {};
  var mem = {};

  function hash(text) {
    var h = 5381, i = text.length;
    while (i) { h = (h * 33) ^ text.charCodeAt(--i); }
    return (h >>> 0).toString(36);
  }

  function key(text) { return 'ziat:' + UI + ':' + hash(text) + ':' + text.length; }

  function stored(text) {
    try { return localStorage.getItem(key(text)) || mem[key(text)] || ''; } catch (e) { return mem[key(text)] || ''; }
  }

  function keep(text, out) {
    mem[key(text)] = out;
    try { localStorage.setItem(key(text), out); } catch (e) {}
  }

  function line(el, text, cls) {
    el.hidden = false;
    el.className = 'tr-out' + (cls ? ' ' + cls : '');
    el.textContent = text;
  }

  function show(btn, body, out, text) {
    var cached = stored(text);
    if (cached) { render(out, cached); return; }
    var src = guess(text);
    if (src === UI) { line(out, L.same || '', 'muted'); return; }
    btn.disabled = true;
    var was = btn.textContent;
    btn.textContent = L.working || '…';
    // the translator has to be created straight from the click: the browser only lets it download
    // its model while the person is still in the middle of that click
    Translator.create({
      sourceLanguage: src,
      targetLanguage: UI,
      monitor: function (m) {
        m.addEventListener('progress', function (e) {
          if (e.total) { btn.textContent = (L.working || '…') + ' ' + Math.round(e.loaded / e.total * 100) + '%'; }
        });
      }
    }).then(function (tr) { return tr.translate(text); }).then(function (txt) {
      keep(text, txt);
      render(out, txt);
    }).catch(function () {
      line(out, L.failed || '', 'muted');
    }).then(function () {
      btn.disabled = false;
      btn.textContent = was;
    });
  }

  /* Two languages live on this platform, so the note says which one it is written in: an Arabic letter means
     Arabic. No detector, no request, and nothing to wait for before the translation starts. */
  function guess(text) {
    return /[\u0600-\u06FF]/.test(text) ? 'ar' : 'en';
  }

  function render(out, txt) {
    line(out, txt);
    out.insertAdjacentHTML('beforeend',
      '<span class="tr-src">' + (L.machine || '') + ' · ' + (L.source || '') + '</span>');
  }

  function wire() {
    var ok = ('Translator' in window);
    var btns = document.querySelectorAll('.tr-btn');
    for (var i = 0; i < btns.length; i++) {
      var btn = btns[i];
      if (!ok) { btn.remove(); continue; }
      btn.hidden = false;
      btn.addEventListener('click', function (ev) {
        var b = ev.currentTarget;
        var box = b.parentNode;
        var body = box.querySelector('.note-body');
        var out = box.querySelector('.tr-out');
        if (!body || !out) { return; }
        show(b, body, out, body.textContent.trim());
      });
    }
  }

  if (document.readyState === 'loading') { document.addEventListener('DOMContentLoaded', wire); } else { wire(); }
})();
