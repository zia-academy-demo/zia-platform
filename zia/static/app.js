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

/* Open at the top. Browsers restore the last scroll position on reload/back, and a
   shared link can carry a stale #hash, so a fresh visit always starts on the hero.
   Section links still work: same-page clicks jump without reloading, and a link
   followed from inside the site still lands on its section. */
(function () {
  if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
  function jump(hash) {
    var el = hash && document.getElementById(hash.slice(1));
    if (el) el.scrollIntoView({ block: 'start' });
  }
  document.addEventListener('click', function (e) {
    var a = e.target.closest('a[href*="#"]');
    if (!a || a.target === '_blank') return;
    var u;
    try { u = new URL(a.getAttribute('href'), location.href); } catch (err) { return; }
    if (u.origin === location.origin && u.pathname === location.pathname && u.hash) {
      e.preventDefault();
      history.replaceState(null, '', u.pathname + u.search + u.hash);
      jump(u.hash);
    }
  });
  var internal = false;
  try { internal = !!document.referrer && new URL(document.referrer).origin === location.origin; } catch (err) {}
  window.addEventListener('load', function () {
    if (!internal) {
      if (location.hash) history.replaceState(null, '', location.pathname + location.search);
      window.scrollTo(0, 0);
    }
  });
  window.addEventListener('pageshow', function (e) { if (e.persisted && !internal) window.scrollTo(0, 0); });
  window.addEventListener('hashchange', function () { jump(location.hash); });
})();

/* batch A: menu close/selection, current section, whatsapp button steps aside while scrolling down */
(function () {
  var det = document.querySelector('.pubmenu');
  if (det) {
    var shut = function () { det.removeAttribute('open'); };
    det.querySelectorAll('.pm a').forEach(function (a) { a.addEventListener('click', shut); });
    var cb = det.querySelector('.pm-close'); if (cb) cb.addEventListener('click', function () { shut(); var s = det.querySelector('summary'); if (s) s.focus(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') shut(); });
    document.addEventListener('click', function (e) { if (!det.contains(e.target)) shut(); });
  }
  var links = [].slice.call(document.querySelectorAll('.pub-top nav a, .pubmenu .pm a'));
  var map = {};
  links.forEach(function (a) { var h = a.getAttribute('href') || ''; var i = h.indexOf('#'); if (i > -1) (map[h.slice(i + 1)] = map[h.slice(i + 1)] || []).push(a); });
  var ids = Object.keys(map).filter(function (id) { return document.getElementById(id); });
  if (ids.length && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (en) { if (en.isIntersecting) { links.forEach(function (a) { a.removeAttribute('aria-current'); }); (map[en.target.id] || []).forEach(function (a) { a.setAttribute('aria-current', 'true'); }); } });
    }, { rootMargin: '-35% 0px -55% 0px' });
    ids.forEach(function (id) { io.observe(document.getElementById(id)); });
  }
  var fab = document.querySelector('.wa-fab'), last = window.scrollY, t;
  if (fab) window.addEventListener('scroll', function () {
    var y = window.scrollY;
    if (y > last + 6 && y > 300) fab.classList.add('away'); else if (y < last - 6) fab.classList.remove('away');
    last = y; clearTimeout(t); t = setTimeout(function () { fab.classList.remove('away'); }, 1400);
  }, { passive: true });
})();

/* contact form: compose the message and open WhatsApp. No mail, no server. */
(function () {
  var f = document.getElementById('waform');
  if (!f) return;
  f.addEventListener('submit', function (e) {
    e.preventDefault();
    var n = (f.querySelector('[name=name]').value || '').trim();
    var p = (f.querySelector('[name=phone]').value || '').trim();
    var m = (f.querySelector('[name=msg]').value || '').trim();
    var text = (f.dataset.intro || '') + ' ' + n + ' - ' + p + (m ? ' - ' + m : '');
    window.open('https://wa.me/' + f.dataset.wa + '?text=' + encodeURIComponent(text), '_blank', 'noopener');
  });
})();

// A link can ask for a dialog to open on arrival (?new=1 on the groups page). Inline scripts are
// blocked by our CSP, so the marker element carries the dialog id and this opens it.
(function () {
  function auto() {
    var m = document.querySelector('[data-autonew]');
    if (!m) return;
    var d = document.getElementById(m.getAttribute('data-autonew'));
    if (d && d.showModal && !d.open) d.showModal();
  }
  if (document.readyState === 'complete') setTimeout(auto, 30);
  else window.addEventListener('load', function () { setTimeout(auto, 30); });
})();

// Start-date calendar: the ticked weekdays decide which days can be picked, so a start date
// can never land on a day the group does not meet.
(function () {
  var box = document.querySelector('[data-datepicker]');
  if (!box) return;
  var hidden = box.querySelector('input[name=start_date]');
  var label = box.querySelector('.dp-val');
  var set = document.querySelector('[data-dayset]');
  function boxes() { return set ? Array.prototype.slice.call(set.querySelectorAll('input[name=days]')) : []; }
  function picked() { return boxes().filter(function (b) { return b.checked; }).map(function (b) { return b.value; }); }
  function paint() {
    var on = picked();
    box.querySelectorAll('.dp-d').forEach(function (b) {
      b.classList.toggle('dp-off', on.length === 0 || on.indexOf(b.getAttribute('data-wd')) < 0);
    });
  }
  box.addEventListener('click', function (e) {
    var b = e.target.closest('.dp-d');
    if (!b || b.classList.contains('dp-off') || b.classList.contains('dp-past')) return;
    hidden.value = b.getAttribute('data-date');
    label.textContent = b.getAttribute('data-label');
    box.querySelectorAll('.dp-d').forEach(function (x) { x.classList.remove('dp-on'); });
    b.classList.add('dp-on');
  });
  if (set) {
    set.addEventListener('change', function (e) {
      paint();
    });
    set.querySelectorAll('[data-preset]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        var vals = (btn.getAttribute('data-preset') || '').split(',').filter(Boolean);
        boxes().forEach(function (x) { x.checked = vals.indexOf(x.value) >= 0; });
        paint();
      });
    });
  }
  paint();
})();

/* the last-session date: worked out from the first session and the days picked, and free to change by hand */
(function () {
  var form = document.querySelector('form[data-group-new]');
  if (!form) return;
  var start = form.querySelector('input[name=start_date]'),
      end = form.querySelector('input[name=end_date]'),
      lvl = form.querySelector('select[name=level_id]'),
      set = form.querySelector('[data-dayset]');
  if (!start || !end || !set) return;
  var manual = false;
  function pickedDays() {
    return Array.prototype.slice.call(set.querySelectorAll('input[name=days]'))
      .filter(function (b) { return b.checked; }).map(function (b) { return +b.value; });
  }
  function lectures() {
    var o = lvl && lvl.options[lvl.selectedIndex];
    var n = o ? +(o.getAttribute('data-lectures') || 0) : 0;
    return n > 0 ? n : 10;
  }
  function compute() {
    var ds = pickedDays(), n = lectures(), s = start.value;
    if (!s || !ds.length) return '';
    var d = new Date(s + 'T00:00:00'), done = 0, guard = 0;
    if (isNaN(d.getTime())) return '';
    while (done < n && guard < 4000) {
      if (ds.indexOf((d.getDay() + 6) % 7) >= 0) done++;
      if (done < n) d.setDate(d.getDate() + 1);
      guard++;
    }
    function two(v) { return ('0' + v).slice(-2); }
    return d.getFullYear() + '-' + two(d.getMonth() + 1) + '-' + two(d.getDate());
  }
  function refresh() { if (!manual) end.value = compute(); }
  form.addEventListener('change', function (e) {
    if (e.target === end) { manual = !!end.value; return; }
    if (e.target === start || e.target === lvl || (e.target.name === 'days')) refresh();
  });
  form.addEventListener('click', function (e) {
    if (e.target.closest('[data-preset]') || e.target.closest('[data-datepicker]')) setTimeout(refresh, 0);
  });
  var again = form.querySelector('[data-recompute-end]');
  if (again) again.addEventListener('click', function () { manual = false; end.value = compute(); });
  refresh();
})();

/* free story library: level tabs, word popovers, recorded audio, story quiz */
(function () {
  var cards = [].slice.call(document.querySelectorAll('.st-card'));
  if (!cards.length) return;
  var players = [];

  function fmt(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); }

  document.querySelectorAll('.st-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var lv = tab.getAttribute('data-lv');
      document.querySelectorAll('.st-tab').forEach(function (t) {
        t.classList.toggle('on', t === tab);
        t.setAttribute('aria-selected', t === tab ? 'true' : 'false');
      });
      cards.forEach(function (c) { c.classList.toggle('hide', c.getAttribute('data-lv') !== lv); });
      players.forEach(function (a) { try { a.pause(); } catch (e) {} });
    });
  });

  cards.forEach(function (card) {
    var pl = card.querySelector('.st-player');
    if (!pl) return;
    var src = pl.getAttribute('data-src');
    if (!src) return;
    var btn = pl.querySelector('.st-play');
    var time = pl.querySelector('.st-time');
    var bar = pl.querySelector('.st-bar i');
    var total = pl.getAttribute('data-total') || '0:00';
    var rate = 1;
    var audio = new Audio();
    audio.preload = 'metadata';
    audio.src = src;
    players.push(audio);

    audio.addEventListener('loadedmetadata', function () {
      if (isFinite(audio.duration) && audio.duration > 0) {
        total = fmt(audio.duration);
        time.textContent = '0:00 / ' + total;
      }
    });
    audio.addEventListener('timeupdate', function () {
      var d = audio.duration;
      time.textContent = fmt(audio.currentTime) + ' / ' + (isFinite(d) && d > 0 ? fmt(d) : total);
      bar.style.width = (isFinite(d) && d > 0 ? Math.min(100, audio.currentTime / d * 100) : 0) + '%';
    });
    audio.addEventListener('play', function () { btn.classList.add('on'); });
    audio.addEventListener('pause', function () { btn.classList.remove('on'); });
    audio.addEventListener('ended', function () {
      btn.classList.remove('on'); bar.style.width = '0';
      time.textContent = '0:00 / ' + total;
    });
    btn.addEventListener('click', function () {
      if (audio.paused) {
        players.forEach(function (a) { if (a !== audio) { try { a.pause(); } catch (e) {} } });
        audio.playbackRate = rate;
        var p = audio.play();
        if (p && p.catch) p.catch(function () {});
      } else {
        audio.pause();
      }
    });
    pl.querySelectorAll('.st-sp').forEach(function (b) {
      b.addEventListener('click', function () {
        pl.querySelectorAll('.st-sp').forEach(function (x) { x.classList.toggle('on', x === b); });
        rate = parseFloat(b.getAttribute('data-rate')) || 1;
        audio.playbackRate = rate;
      });
    });
  });

  document.querySelectorAll('.st-pick select').forEach(function (sel) {
    sel.addEventListener('change', function () { if (sel.form) sel.form.submit(); });
  });

  var wordAudio = new Audio();
  document.querySelectorAll('.st-say').forEach(function (b) {
    b.addEventListener('click', function (e) {
      e.stopPropagation();
      var clip = b.getAttribute('data-clip');
      if (!clip) return;
      try {
        wordAudio.pause();
        wordAudio.currentTime = 0;
        wordAudio.src = clip;
        var p = wordAudio.play();
        if (p && p.catch) p.catch(function () {});
      } catch (err) {}
    });
  });

  var pop = document.createElement('div');
  pop.className = 'st-pop hide';
  document.body.appendChild(pop);

  document.addEventListener('click', function (e) {
    var kw = e.target.closest ? e.target.closest('.st-kw') : null;
    if (kw) {
      var card = kw.closest('.st-card');
      var item = card ? card.querySelector('.st-w[data-w="' + kw.getAttribute('data-w') + '"]') : null;
      if (item) {
        pop.innerHTML = '';
        var b = document.createElement('b'); b.textContent = item.querySelector('b').textContent;
        var sp = document.createElement('span'); sp.dir = 'ltr'; sp.textContent = item.querySelector('.st-ipa').textContent;
        var p2 = document.createElement('p'); p2.textContent = item.querySelector('p').textContent;
        var x = document.createElement('button'); x.type = 'button'; x.className = 'st-popx'; x.setAttribute('aria-label', 'إغلاق'); x.textContent = '✕';
        pop.appendChild(b); pop.appendChild(sp); pop.appendChild(p2); pop.appendChild(x);
        var r = kw.getBoundingClientRect();
        pop.classList.remove('hide');
        var pw = pop.offsetWidth, ph = pop.offsetHeight;
        var left = Math.min(Math.max(8, r.left + r.width / 2 - pw / 2), window.innerWidth - pw - 8);
        var top = r.bottom + 8;
        if (top + ph > window.innerHeight - 8) top = Math.max(8, r.top - ph - 8);
        pop.style.left = left + 'px';
        pop.style.top = (top + window.pageYOffset) + 'px';
        x.addEventListener('click', function () { pop.classList.add('hide'); });
        var kc = kw.getAttribute('data-clip');
        if (kc) { try { wordAudio.pause(); wordAudio.currentTime = 0; wordAudio.src = kc; var kp = wordAudio.play(); if (kp && kp.catch) kp.catch(function () {}); } catch (err) {} }
      }
      return;
    }
    if (!e.target.closest || !e.target.closest('.st-pop')) pop.classList.add('hide');
  });

  cards.forEach(function (card) {
    var quiz = card.querySelector('.st-quiz');
    if (!quiz) return;
    var qs = [].slice.call(quiz.querySelectorAll('.st-q'));
    var scoreEl = quiz.querySelector('.st-score');
    var retry = quiz.querySelector('.st-retry');
    var score = 0, done = 0;
    function paint() {
      scoreEl.textContent = score + ' / ' + qs.length;
      retry.classList.toggle('hide', done < qs.length);
    }
    qs.forEach(function (q) {
      var a = parseInt(q.getAttribute('data-a'), 10);
      q.querySelectorAll('.st-opt').forEach(function (o) {
        o.addEventListener('click', function () {
          if (q.classList.contains('ans')) return;
          q.classList.add('ans');
          var i = parseInt(o.getAttribute('data-i'), 10);
          if (i === a) { o.classList.add('ok'); score++; }
          else {
            o.classList.add('bad');
            var right = q.querySelector('.st-opt[data-i="' + a + '"]');
            if (right) right.classList.add('ok');
            var lbl = quiz.getAttribute('data-cor');
            var rtxt = right && right.querySelector('span');
            if (lbl && rtxt) {
              var line = document.createElement('p');
              line.className = 'st-cor';
              line.textContent = lbl + ' ' + rtxt.textContent;
              q.appendChild(line);
            }
          }
          done++; paint();
        });
      });
    });
    retry.addEventListener('click', function () {
      score = 0; done = 0;
      qs.forEach(function (q) {
        q.classList.remove('ans');
        q.querySelectorAll('.st-opt').forEach(function (o) { o.classList.remove('ok', 'bad'); });
        q.querySelectorAll('.st-cor').forEach(function (el) { el.remove(); });
      });
      paint();
    });
    paint();
  });
})();

/* password fields: eye toggle so the typist can read what they wrote */
(function () {
  document.querySelectorAll('.pw').forEach(function (w) {
    var inp = w.querySelector('input'), btn = w.querySelector('.pw-eye');
    if (!inp || !btn) return;
    btn.addEventListener('click', function () {
      var show = inp.type === 'password';
      inp.type = show ? 'text' : 'password';
      w.classList.toggle('on', show);
      btn.setAttribute('aria-pressed', show ? 'true' : 'false');
      var lbl = btn.getAttribute(show ? 'data-hide' : 'data-show');
      if (lbl) btn.setAttribute('aria-label', lbl);
    });
  });
})();

/* empty date and month fields: show a hint in the interface language instead of the
   browser's own placeholder (the CSS draws it; this only keeps the class in step) */
(function () {
  function sync(el) { el.classList.toggle('dt-empty', !el.value && document.activeElement !== el); }
  function wire(el) {
    if (el.dataset.dtHint) return;
    el.dataset.dtHint = '1';
    ['input', 'change', 'focus', 'blur'].forEach(function (ev) {
      el.addEventListener(ev, function () { setTimeout(function () { sync(el); }, 0); });
    });
    sync(el);
  }
  function init() {
    Array.prototype.forEach.call(document.querySelectorAll('input[type=date],input[type=month]'), wire);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
/* a filled date or time field draws its value in the interface language's form:
   dd/mm/yyyy and a 24-hour time in Arabic, mm/dd/yyyy in English. The value posted never changes. */
(function () {
  var ar = document.documentElement.lang === 'ar';
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  var MONTHS_AR = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
  var MONTHS_EN = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  function text(el) {
    var v = el.value || '';
    if (!v) return '';
    if (el.dataset.dtShow === 't') return v.slice(0, 5);
    var p = v.split('-');
    if (el.dataset.dtShow === 'mo') {
      // a month field stores YYYY-MM; it reads as the month's own name and the year, in the interface language
      if (p.length !== 2) return v;
      var i = parseInt(p[1], 10) - 1;
      if (!(i >= 0 && i < 12)) return v;
      return (ar ? MONTHS_AR[i] : MONTHS_EN[i]) + ' ' + p[0];
    }
    if (p.length !== 3) return v;
    return ar ? (p[2] + '/' + p[1] + '/' + p[0]) : (p[1] + '/' + p[2] + '/' + p[0]);
  }
  function paint(el) {
    var t = (document.activeElement === el) ? '' : text(el);
    if (!t) { el.classList.remove('dt-shown'); el.style.backgroundImage = ''; return; }
    var w = 16 + t.length * 8;
    var esc = t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    // the drawn text is anchored to the side the text starts from, so it always ends up next to the field's
    // own padding and away from the calendar icon, in Arabic and in English
    var rtl = (document.documentElement.getAttribute('dir') || '').toLowerCase() === 'rtl';
    // in a right-to-left page the text starts at the right edge of the drawing and runs leftwards
    var pos = rtl ? ("x='" + (w - 2) + "' text-anchor='start' direction='rtl'")
                  : "x='0' text-anchor='start'";
    var svg = "<svg xmlns='http://www.w3.org/2000/svg' width='" + w + "' height='18'>"
      + "<text " + pos + " y='14' font-family='system-ui,-apple-system,Segoe UI,sans-serif' font-size='14' fill='#2b1520'>"
      + esc + "</text></svg>";
    el.style.backgroundImage = 'url("data:image/svg+xml,' + encodeURIComponent(svg) + '")';
    el.classList.add('dt-shown');
  }
  function wire(el) {
    if (el.dataset.dtPainted) return;
    el.dataset.dtPainted = '1';
    ['input', 'change', 'focus', 'blur'].forEach(function (ev) {
      el.addEventListener(ev, function () { setTimeout(function () { paint(el); }, 0); });
    });
    paint(el);
  }
  function init() {
    Array.prototype.forEach.call(document.querySelectorAll('input[data-dt-show]'), wire);
  }
  // rows a script adds after load (an installment the desk writes) ask for a repaint through this
  window.dtPaintAll = function () {
    Array.prototype.forEach.call(document.querySelectorAll('input[data-dt-show]'), paint);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();

/* the booking card's total: typed freely, or taken from the price list and locked to that entry */
(function () {
  var field = document.querySelector('[data-price-field]');
  var src = document.querySelector('[data-price-source]');
  var note = document.querySelector('[data-price-note]');
  if (!field || !src) return;
  function show(label) {
    if (!note) return;
    note.hidden = false;
    var b = note.querySelector('b');
    if (b) b.textContent = label;
  }
  function hide() { if (note) { note.hidden = true; var b = note.querySelector('b'); if (b) b.textContent = ''; } }
  function lock(label) {
    field.readOnly = true;
    field.classList.add('price-locked');
    show(label);
  }
  function unlock(clear) {
    field.readOnly = false;
    field.classList.remove('price-locked');
    if (clear) field.value = '';
    hide();
  }
  function chosen() {
    var o = src.options[src.selectedIndex];
    return o ? (o.getAttribute('data-label') || o.textContent || '').trim() : '';
  }
  src.addEventListener('change', function () {
    if (!src.value) { unlock(true); field.focus(); return; }
    field.value = src.value;
    lock(chosen());
  });
  // while the price comes from the list the field cannot be edited, so the number cannot drift from it
  field.addEventListener('keydown', function (e) {
    if (field.readOnly && e.key !== 'Tab' && e.key !== 'Shift') e.preventDefault();
  });
  field.addEventListener('input', function () {
    // while the price comes from the list the field holds that number and nothing else
    if (field.readOnly) { if (String(field.value) !== String(src.value)) field.value = src.value; return; }
    // a hand-typed price is no longer the list's price, so the list goes back to "type it myself"
    if (src.value && String(field.value) !== String(src.value)) { src.value = ''; hide(); }
  });
  if (src.value) { field.value = src.value; lock(chosen()); }
})();

// A table wider than the screen: the bar under it carries the arrows that move it, and it stays at the
// foot of the card while the page scrolls, so the hidden columns on either side are always reachable.
document.querySelectorAll('[data-hscroll-nav]').forEach(function (nav) {
  var box = nav.parentNode.querySelector('[data-hscroll]');
  if (!box) return;
  function step() { return Math.max(240, Math.round(box.clientWidth * 0.75)); }
  function move(dir) {
    var before = box.scrollLeft;
    box.scrollLeft = before + dir * step();
    if (box.scrollLeft === before) box.scrollLeft = before - dir * step();
  }
  function sync() {
    var max = box.scrollWidth - box.clientWidth;
    if (max < 2) { nav.hidden = true; return; }
    nav.hidden = false;
    var rtl = getComputedStyle(box).direction === 'rtl';
    var x = Math.abs(box.scrollLeft);
    var atLeft = rtl ? Math.abs(x - max) < 2 : x < 2;
    var atRight = rtl ? x < 2 : Math.abs(x - max) < 2;
    var lb = nav.querySelector('[data-hscroll-dir="-1"]');
    var rb = nav.querySelector('[data-hscroll-dir="1"]');
    if (lb) lb.disabled = atLeft;
    if (rb) rb.disabled = atRight;
  }
  nav.addEventListener('click', function (e) {
    var b = e.target.closest('[data-hscroll-dir]');
    if (!b) return;
    move(parseInt(b.getAttribute('data-hscroll-dir'), 10));
    setTimeout(sync, 60);
  });
  box.addEventListener('scroll', sync);
  window.addEventListener('resize', sync);
  sync();
});

// The place only means something when the session is offline, and the link only when it is online:
// each field shows for the mode it belongs to. A hidden field still submits, so a stored place is
// kept and comes back when the mode goes back to offline.
document.querySelectorAll('select[data-mode-src]').forEach(function (sel) {
  var scope = sel.closest('form') || document;
  function sync() {
    scope.querySelectorAll('[data-mode-when]').forEach(function (el) {
      var want = (el.getAttribute('data-mode-when') || '').split(',');
      el.style.display = want.indexOf(sel.value) >= 0 ? '' : 'none';
    });
  }
  sel.addEventListener('change', sync);
  sync();
});

// The browser writes its own "please fill out this field" in its own language, which is how an English
// sentence ends up on an Arabic form. Every field that fails validation gets the page's own words.
(function () {
  var ar = (document.documentElement.lang || 'ar').slice(0, 2) === 'ar';
  var words = ar ? {
    valueMissing: 'املأ الخانة دي.',
    email: 'اكتب بريد إلكتروني صح.',
    typeMismatch: 'الصيغة مش مظبوطة.',
    patternMismatch: 'الصيغة مش مظبوطة.',
    tooShort: 'النص قصير، اكتب حروف أكتر.',
    tooLong: 'النص طويل، اختصره شوية.',
    rangeUnderflow: 'الرقم أقل من المسموح.',
    rangeOverflow: 'الرقم أكبر من المسموح.',
    stepMismatch: 'الرقم مش مظبوط.',
    badInput: 'اكتب قيمة صح.',
    file: 'الملف مش مقبول.'
  } : {
    valueMissing: 'Please fill out this field.',
    email: 'Enter a valid email address.',
    typeMismatch: 'Check the format of this field.',
    patternMismatch: 'Check the format of this field.',
    tooShort: 'This text is too short.',
    tooLong: 'This text is too long.',
    rangeUnderflow: 'This number is too small.',
    rangeOverflow: 'This number is too big.',
    stepMismatch: 'This number does not fit.',
    badInput: 'Enter a valid value.',
    file: 'This file is not accepted.'
  };
  document.addEventListener('invalid', function (e) {
    var el = e.target;
    if (!el || !el.validity) return;
    var v = el.validity, m = '';
    if (v.valueMissing) m = words.valueMissing;
    else if (v.typeMismatch) m = (el.type === 'email') ? words.email : words.typeMismatch;
    else if (v.patternMismatch) m = words.patternMismatch;
    else if (v.tooShort) m = words.tooShort;
    else if (v.tooLong) m = words.tooLong;
    else if (v.rangeUnderflow) m = words.rangeUnderflow;
    else if (v.rangeOverflow) m = words.rangeOverflow;
    else if (v.stepMismatch) m = words.stepMismatch;
    else if (v.badInput) m = words.badInput;
    if (m) el.setCustomValidity(m);
  }, true);
  function clear(e) {
    if (e.target && e.target.setCustomValidity) e.target.setCustomValidity('');
  }
  document.addEventListener('input', clear, true);
  document.addEventListener('change', clear, true);
})();

// Filters apply the moment a value changes: there is no «دوّر» button to press. A picker submits at once, and a
// text box waits for a pause in the typing so the page does not reload on every letter.
document.querySelectorAll('form.filters, form[data-live-filter]').forEach(function (form) {
  var t;
  function go() { if (form.requestSubmit) { form.requestSubmit(); } else { form.submit(); } }
  form.addEventListener('change', function (e) {
    if (e.target && e.target.matches('select, input[type=date], input[type=month], input[type=checkbox], input[type=radio]')) go();
  });
  form.addEventListener('input', function (e) {
    if (!e.target || e.target.tagName !== 'INPUT') return;
    var ty = (e.target.getAttribute('type') || 'text').toLowerCase();
    if (ty !== 'text' && ty !== 'search' && ty !== 'number') return;
    clearTimeout(t);
    t = setTimeout(go, 450);
  });
  form.querySelectorAll('button').forEach(function (b) {
    var ty = (b.getAttribute('type') || 'submit').toLowerCase();
    if (ty === 'submit') b.hidden = true;      // the button stays in the page for a browser without scripts
  });
});

/* the booking card: an offer fills the price, the reason only shows with a discount, and the installments are rows
   the desk writes itself: a down payment taken now, then a date and an amount for every installment */
(function(){var f=document.querySelector('[data-booking-form]');if(!f)return;
var ch=f.querySelector('[data-book-choice]'),pr=f.querySelector('input[data-price]'),dc=f.querySelector('[data-discount]'),
rs=f.querySelector('[data-reason]'),nt=f.querySelector('[data-net]'),py=f.querySelector('[data-pay]'),
pt=f.querySelector('[data-parts-wrap]'),partsEl=f.querySelector('[data-parts]'),downEl=f.querySelector('[data-down]'),
firstEl=f.querySelector('[data-first-due]'),rowsEl=f.querySelector('[data-inst-rows]'),sumEl=f.querySelector('[data-inst-sum]');
var SUM_OK=f.getAttribute('data-sum-ok')||'',SUM_BAD=f.getAttribute('data-sum-bad')||'';
function num(v){return parseInt(v||'0',10)||0;}
function fill(){var o=ch.options[ch.selectedIndex],a=o?o.getAttribute('data-amount'):null;if(a&&+a>0)pr.value=a;sync();}
function netNow(){return Math.max(0,num(pr.value)-num(dc.value));}
function downNow(){return Math.max(0,num(downEl&&downEl.value));}
function fmt(v){return (v||0).toLocaleString('en-US');}
function two(v){return ('0'+v).slice(-2);}
function isoPlus(base,days){var d=new Date((base||'')+'T00:00:00');if(isNaN(d.getTime()))d=new Date();d.setDate(d.getDate()+days);
return d.getFullYear()+'-'+two(d.getMonth()+1)+'-'+two(d.getDate());}
function trs(){return rowsEl?Array.prototype.slice.call(rowsEl.querySelectorAll('tr')):[];}
function mkRow(i){return '<tr><td>'+(i+1)+'</td><td><input type="date" name="inst_date" data-dt-show="d"></td><td><input type="number" name="inst_amount" min="0" step="1"></td></tr>';}
function count(){return Math.max(1,Math.min(5,num(partsEl&&partsEl.value)||1));}
function resize(){if(!rowsEl)return;var n=count(),cur=trs();
  for(var i=cur.length;i<n;i++)rowsEl.insertAdjacentHTML('beforeend',mkRow(i));
  while(trs().length>n)rowsEl.removeChild(rowsEl.lastElementChild);
  trs().forEach(function(tr,i){tr.firstElementChild.textContent=i+1;});}
function spread(){
  if(!rowsEl)return;var list=trs();if(!list.length)return;
  var target=Math.max(0,netNow()-downNow()),mine=0;
  list.forEach(function(tr){var am=tr.querySelector('input[name=inst_amount]');
    if(am&&am.hasAttribute('data-touched'))mine+=num(am.value);});
  var open=list.filter(function(tr){var am=tr.querySelector('input[name=inst_amount]');return am&&!am.hasAttribute('data-touched');});
  if(!open.length)return;
  var left=Math.max(0,target-mine),share=Math.floor(left/open.length),done=0;
  list.forEach(function(tr,i){
    var dt=tr.querySelector('input[name=inst_date]'),am=tr.querySelector('input[name=inst_amount]');
    if(dt&&!dt.hasAttribute('data-touched'))dt.value=isoPlus(firstEl&&firstEl.value,30*i);
    if(am&&!am.hasAttribute('data-touched')){done++;am.value=(done===open.length)?(left-share*(open.length-1)):share;}
  });}
function summarise(){
  if(!sumEl)return;
  var list=trs(),sum=0;
  list.forEach(function(tr){var a=tr.querySelector('input[name=inst_amount]');sum+=num(a&&a.value);});
  var down=downNow(),net=netNow(),all=sum+down;
  if(!list.length){sumEl.textContent='';return;}
  var head=f.getAttribute('data-label-sum')||'';
  if(all===net){sumEl.textContent=head.replace('%d',fmt(down)).replace('%i',fmt(sum)).replace('%t',fmt(all)).replace('%n',fmt(net))+' · '+SUM_OK;}
  else{sumEl.textContent=head.replace('%d',fmt(down)).replace('%i',fmt(sum)).replace('%t',fmt(all)).replace('%n',fmt(net))+' · '+SUM_BAD.replace('%s',fmt(Math.abs(net-all)));}
  sumEl.style.color=(all===net)?'':'var(--danger)';}
function sync(){var t=num(pr.value),d=num(dc.value);
if(rs)rs.style.display=d>0?'':'none';
if(nt){nt.style.display=t>0?'':'none';nt.querySelector('b').textContent=Math.max(0,t-d).toLocaleString('en-US');}
var inst=!!py&&py.value==='installments';if(pt)pt.style.display=inst?'':'none';
if(inst){resize();spread();summarise();if(window.dtPaintAll)window.dtPaintAll();}}
var lvS=f.querySelector('select[data-level-price]');
function offerAmount(){var o=ch&&ch.options[ch.selectedIndex];var a=o?o.getAttribute('data-amount'):null;return a&&+a>0?+a:0;}
if(lvS)lvS.addEventListener('change',function(){
  var a=offerAmount();
  if(a>0){pr.value=a;}else{var o=lvS.options[lvS.selectedIndex],p=o?+(o.getAttribute('data-amount-level')||0):0;if(p>0)pr.value=p;}
  sync();});
ch.addEventListener('change',function(){fill();});
pr.addEventListener('input',sync);dc.addEventListener('input',sync);if(py)py.addEventListener('change',sync);
if(partsEl)partsEl.addEventListener('input',function(){resize();spread();summarise();if(window.dtPaintAll)window.dtPaintAll();});
if(downEl)downEl.addEventListener('input',function(){spread();summarise();});
if(firstEl)firstEl.addEventListener('change',function(){trs().forEach(function(tr){tr.querySelector('input[name=inst_date]').removeAttribute('data-touched');});spread();summarise();if(window.dtPaintAll)window.dtPaintAll();});
if(rowsEl)rowsEl.addEventListener('input',function(e){
  var el=e.target;if(!el||el.name==='parts')return;
  if(el.name==='inst_amount'||el.name==='inst_date')el.setAttribute('data-touched','1');
  summarise();});
sync();})();

/* A student picker. The select keeps its name and its values and stays in the form; in front of it stands a field
   with the chosen names as chips and a search box. Typing filters by name or by the digits of a phone number,
   a tap picks, a second tap on the chip takes it back. Single and multiple selects use the same code. */
(function () {
  var AR_DIGITS = '٠١٢٣٤٥٦٧٨٩';
  function digits(s) {
    return String(s || '').replace(/[٠-٩]/g, function (d) { return String(AR_DIGITS.indexOf(d)); }).replace(/[^0-9]/g, '');
  }
  function norm(s) { return String(s || '').toLowerCase().replace(/\s+/g, ' ').trim(); }

  function build(sel) {
    var opts = Array.prototype.slice.call(sel.options).map(function (o, i) {
      return { i: i, v: o.value, t: o.textContent.trim(), d: digits(o.textContent), n: norm(o.textContent) };
    });
    var empty = opts.filter(function (o) { return o.v === ''; })[0];
    var real = opts.filter(function (o) { return o.v !== ''; });
    var multi = !!sel.multiple;
    var required = sel.hasAttribute('data-required') || sel.hasAttribute('required');
    sel.removeAttribute('required');

    var wrap = document.createElement('div'); wrap.className = 'picker';
    var field = document.createElement('div'); field.className = 'picker-field'; field.tabIndex = 0;
    var chips = document.createElement('span'); chips.className = 'picker-chips';
    var input = document.createElement('input');
    input.type = 'text'; input.className = 'picker-search'; input.setAttribute('autocomplete', 'off');
    input.placeholder = (multi || !empty) ? 'اكتب اسم أو رقم موبايل' : empty.t;
    field.appendChild(chips); field.appendChild(input);
    var panel = document.createElement('div'); panel.className = 'picker-panel'; panel.hidden = true;
    var list = document.createElement('div'); list.className = 'picker-list'; panel.appendChild(list);
    wrap.appendChild(field); wrap.appendChild(panel);
    sel.parentNode.insertBefore(wrap, sel);
    sel.classList.add('picker-native');
    if (required) wrap.dataset.required = '1';

    function chosen() { return opts.filter(function (o) { return o.v !== '' && sel.options[o.i].selected; }); }
    function fire() { sel.dispatchEvent(new Event('change', { bubbles: true })); }

    function paintChips() {
      chips.innerHTML = '';
      chosen().forEach(function (o) {
        var c = document.createElement('span'); c.className = 'picker-chip';
        var s = document.createElement('span'); s.textContent = o.t;
        var x = document.createElement('button'); x.type = 'button'; x.textContent = '×'; x.setAttribute('aria-label', 'شيل');
        x.addEventListener('mousedown', function (e) { e.preventDefault(); e.stopPropagation(); pick(o); });
        c.appendChild(s); c.appendChild(x); chips.appendChild(c);
      });
      wrap.classList.toggle('has', chips.children.length > 0);
    }

    function pick(o) {
      if (multi) {
        sel.options[o.i].selected = !sel.options[o.i].selected;
      } else {
        var was = sel.options[o.i].selected;
        opts.forEach(function (x) { sel.options[x.i].selected = false; });
        if (!was) sel.options[o.i].selected = true;
        else if (empty) sel.options[empty.i].selected = true;
      }
      wrap.classList.remove('err');
      paintChips(); render(); fire();
      if (!multi) close();
    }

    function render() {
      var q = norm(input.value), qd = digits(input.value);
      var items = real.filter(function (o) {
        if (!q) return true;
        if (qd.length >= 3 && o.d.indexOf(qd) >= 0) return true;
        return o.n.indexOf(q) >= 0;
      });
      list.innerHTML = '';
      if (!items.length) {
        var e = document.createElement('div'); e.className = 'picker-empty';
        e.textContent = 'مفيش حد بالاسم أو الرقم ده'; list.appendChild(e); return;
      }
      items.slice(0, 80).forEach(function (o) {
        var row = document.createElement('div');
        row.className = 'picker-opt' + (sel.options[o.i].selected ? ' on' : '');
        row.setAttribute('role', 'option');
        row.textContent = o.t;
        row.addEventListener('mousedown', function (e) { e.preventDefault(); pick(o); });
        list.appendChild(row);
      });
    }
    function open() { panel.hidden = false; wrap.classList.add('open'); render(); input.focus(); }
    function close() { panel.hidden = true; wrap.classList.remove('open'); input.value = ''; }

    field.addEventListener('click', function () { if (panel.hidden) open(); else input.focus(); });
    field.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { close(); return; }
      if (e.key === 'Backspace' && !input.value && multi) {
        var c = chosen(); if (c.length) pick(c[c.length - 1]); return;
      }
      if (e.key === 'Enter') {
        var first = list.querySelector('.picker-opt');
        if (!panel.hidden && first) { e.preventDefault(); first.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); }
      }
    });
    input.addEventListener('input', function () { if (panel.hidden) open(); else render(); });
    input.addEventListener('focus', function () { if (panel.hidden) open(); });
    document.addEventListener('mousedown', function (e) { if (!wrap.contains(e.target)) close(); });

    if (sel.form) {
      sel.form.addEventListener('submit', function (e) {
        if (required && !chosen().length) {
          e.preventDefault(); wrap.classList.add('err'); open();
          input.placeholder = 'اختار الطالب الأول';
        }
      });
    }
    paintChips();
  }

  function init() {
    Array.prototype.slice.call(document.querySelectorAll('select[data-picker]')).forEach(function (s) {
      if (s.dataset.pickerReady) return;
      s.dataset.pickerReady = '1';
      build(s);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

/* the bulk-message form asks only for what the audience needs: everyone, a student, or a group */
(function () {
  function sync(sel) {
    var v = sel.value;
    Array.prototype.forEach.call(sel.closest('form').querySelectorAll('[data-when]'), function (box) {
      var on = box.getAttribute('data-when') === v;
      box.hidden = !on;
      box.style.display = on ? '' : 'none';
      Array.prototype.forEach.call(box.querySelectorAll('select,input,textarea'), function (f) { f.disabled = !on; });
    });
  }
  function init() {
    Array.prototype.forEach.call(document.querySelectorAll('select[data-audience]'), function (sel) {
      sel.addEventListener('change', function () { sync(sel); });
      sync(sel);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();

/* the site visits: tell the server when a visitor actually scrolled to the courses or the levels. Only on the public
   page, only once per section per session, and only after a real scroll, so landing on the page does not count. */
(function(){
  if(!document.getElementById('courses')) return;
  var sent={}; try{ sent=JSON.parse(sessionStorage.getItem('ziaSeen')||'{}'); }catch(e){}
  var scrolled=false;
  window.addEventListener('scroll',function(){ if(window.scrollY>200) scrolled=true; },{passive:true});
  function ping(id){
    if(sent[id]||!scrolled) return;
    sent[id]=1; try{ sessionStorage.setItem('ziaSeen',JSON.stringify(sent)); }catch(e){}
    try{ fetch('/t/seen',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({section:id}),keepalive:true}); }catch(e){}
  }
  if(!('IntersectionObserver' in window)) return;
  var io=new IntersectionObserver(function(es){es.forEach(function(e){ if(e.isIntersecting) ping(e.target.id); });},{threshold:0.3});
  ['courses','prices'].forEach(function(id){ var el=document.getElementById(id); if(el) io.observe(el); });
})();
// the courses panel in the top bar opens on hover and on keyboard focus; escape closes it by dropping focus
document.addEventListener('keydown', function (e) {
  if (e.key !== 'Escape') return;
  var a = document.activeElement;
  if (a && a.closest && a.closest('.navdd')) { a.blur(); }
});

/* the six cards on «لماذا ZIA» come in with a short fade and lift. Nothing moves for a visitor who asked for less
   motion, and with no script at all the cards are simply on the page. */
(function(){
  var cards=[].slice.call(document.querySelectorAll('#why .fgrid .fc'));
  if(!cards.length||!('IntersectionObserver' in window)) return;
  if(window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  cards.forEach(function(c){ c.classList.add('reveal'); });
  var io=new IntersectionObserver(function(es){ es.forEach(function(e){ if(e.isIntersecting){ e.target.classList.add('in'); io.unobserve(e.target); } }); },{threshold:0.18});
  cards.forEach(function(c){ io.observe(c); });
})();

/* the terms box on the register page: the button stays shut until the box is ticked, and the server refuses the
   registration anyway if it arrives without the box */
(function () {
  var b = document.getElementById('reg-submit'), c = document.querySelector('.consent input[name="terms"]');
  if (!b || !c) return;
  function upd() { b.disabled = !c.checked; }
  c.addEventListener('change', upd);
  upd();
})();
