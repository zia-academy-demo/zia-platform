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
      var b = e.target;
      if (b && b.name === 'days' && b.checked && picked().length > 2) b.checked = false;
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

/* free story library: level tabs, word popovers, spoken audio, story quiz */
(function () {
  var cards = [].slice.call(document.querySelectorAll('.st-card'));
  if (!cards.length) return;
  var synth = window.speechSynthesis || null;

  function stopSpeech() {
    if (synth) { try { synth.cancel(); } catch (e) {} }
    cards.forEach(function (c) {
      var p = c.querySelector('.st-player'); if (!p) return;
      var b = p.querySelector('.st-play'); if (b) b.classList.remove('on');
      var bar = p.querySelector('.st-bar i'); if (bar) bar.style.width = '0';
      var t = p.querySelector('.st-time');
      if (t) t.textContent = '0:00 / ' + (p.getAttribute('data-total') || '0:00');
    });
  }

  function fmt(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); }

  document.querySelectorAll('.st-tab').forEach(function (tab) {
    tab.addEventListener('click', function () {
      var lv = tab.getAttribute('data-lv');
      document.querySelectorAll('.st-tab').forEach(function (t) {
        t.classList.toggle('on', t === tab);
        t.setAttribute('aria-selected', t === tab ? 'true' : 'false');
      });
      cards.forEach(function (c) { c.classList.toggle('hide', c.getAttribute('data-lv') !== lv); });
      stopSpeech();
    });
  });

  function say(text, rate) {
    if (!synth || !text) return;
    try {
      synth.cancel();
      var u = new SpeechSynthesisUtterance(text);
      u.lang = 'en-GB'; u.rate = rate || 0.95;
      synth.speak(u);
    } catch (e) {}
  }

  cards.forEach(function (card) {
    var pl = card.querySelector('.st-player');
    if (!pl) return;
    var words = parseInt(pl.getAttribute('data-words'), 10) || 120;
    var est = words / 150 * 60;
    var total = fmt(est);
    pl.setAttribute('data-total', total);
    var btn = pl.querySelector('.st-play');
    var time = pl.querySelector('.st-time');
    var bar = pl.querySelector('.st-bar i');
    var rate = 1, started = 0, timer = null, playing = false;
    time.textContent = '0:00 / ' + total;

    function reset() {
      playing = false;
      if (timer) { clearInterval(timer); timer = null; }
      btn.classList.remove('on');
      bar.style.width = '0';
      time.textContent = '0:00 / ' + total;
    }
    function tick() {
      var el = (Date.now() - started) / 1000;
      time.textContent = fmt(el) + ' / ' + total;
      bar.style.width = Math.min(100, el / est * 100) + '%';
    }
    btn.addEventListener('click', function () {
      if (!synth) { time.textContent = 'المتصفح ده مش بيدعم الصوت'; return; }
      if (playing) { stopSpeech(); return; }
      stopSpeech();
      var passage = card.querySelector('.st-passage');
      var text = (passage ? passage.innerText : '').replace(/\s+/g, ' ').trim();
      try {
        var u = new SpeechSynthesisUtterance(text);
        u.lang = 'en-GB'; u.rate = rate;
        u.onend = reset; u.onerror = reset;
        started = Date.now(); playing = true;
        btn.classList.add('on');
        timer = setInterval(tick, 250);
        synth.speak(u);
      } catch (e) { reset(); }
    });
    pl.querySelectorAll('.st-sp').forEach(function (b) {
      b.addEventListener('click', function () {
        pl.querySelectorAll('.st-sp').forEach(function (x) { x.classList.toggle('on', x === b); });
        rate = parseFloat(b.getAttribute('data-rate')) || 1;
        if (playing) { stopSpeech(); }
      });
    });
  });

  document.querySelectorAll('.st-say').forEach(function (b) {
    b.addEventListener('click', function (e) {
      e.stopPropagation();
      say(b.getAttribute('data-say'), 0.95);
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
        var p = document.createElement('p'); p.textContent = item.querySelector('p').textContent;
        var x = document.createElement('button'); x.type = 'button'; x.className = 'st-popx'; x.setAttribute('aria-label', 'إغلاق'); x.textContent = '✕';
        pop.appendChild(b); pop.appendChild(sp); pop.appendChild(p); pop.appendChild(x);
        var r = kw.getBoundingClientRect();
        pop.classList.remove('hide');
        var pw = pop.offsetWidth, ph = pop.offsetHeight;
        var left = Math.min(Math.max(8, r.left + r.width / 2 - pw / 2), window.innerWidth - pw - 8);
        var top = r.bottom + 8;
        if (top + ph > window.innerHeight - 8) top = Math.max(8, r.top - ph - 8);
        pop.style.left = left + 'px';
        pop.style.top = (top + window.pageYOffset) + 'px';
        x.addEventListener('click', function () { pop.classList.add('hide'); });
        say(kw.textContent, 0.95);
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
      });
      paint();
    });
    paint();
  });
})();
