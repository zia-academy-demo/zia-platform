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
  var L = window.TR_LABELS || {};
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
    if (cached) { line(out, cached); out.insertAdjacentHTML('beforeend',
      '<span class="tr-src">' + (L.machine || '') + ' · ' + (L.source || '') + '</span>'); return; }
    btn.disabled = true;
    var was = btn.textContent;
    btn.textContent = L.working || '…';
    detect(text).then(function (src) {
      if (src === UI) { line(out, L.same || '', 'muted'); return null; }
      return Translator.create({
        sourceLanguage: src,
        targetLanguage: UI,
        monitor: function (m) {
          m.addEventListener('progress', function (e) {
            if (e.total) { btn.textContent = (L.working || '…') + ' ' + Math.round(e.loaded / e.total * 100) + '%'; }
          });
        }
      }).then(function (tr) { return tr.translate(text); }).then(function (txt) {
        keep(text, txt);
        line(out, txt);
        out.insertAdjacentHTML('beforeend', '<span class="tr-src">' + (L.machine || '') + ' · ' + (L.source || '') + '</span>');
      });
    }).catch(function () {
      line(out, L.failed || '', 'muted');
    }).then(function () {
      btn.disabled = false;
      btn.textContent = was;
    });
  }

  function detect(text) {
    if (!('LanguageDetector' in window)) {
      return Promise.resolve(UI === 'ar' ? 'en' : 'ar');
    }
    return LanguageDetector.create().then(function (d) {
      return d.detect(text).then(function (res) {
        var best = (res && res[0] && res[0].detectedLanguage) || '';
        if (!best) { return UI === 'ar' ? 'en' : 'ar'; }
        return best.slice(0, 2);
      });
    }).catch(function () { return UI === 'ar' ? 'en' : 'ar'; });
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
