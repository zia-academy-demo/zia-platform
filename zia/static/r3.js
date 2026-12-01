/* Round 3: record a spoken answer in the browser and put it in the file input of the same question. */
(function () {
  function pickMime() {
    var c = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];
    for (var i = 0; i < c.length; i++) if (window.MediaRecorder && MediaRecorder.isTypeSupported(c[i])) return c[i];
    return '';
  }
  document.addEventListener('click', function (e) {
    var btn = e.target.closest('[data-rec]');
    if (!btn) return;
    var box = btn.closest('.recbox'), input = box.querySelector('input[type=file]'), audio = box.querySelector('audio'), note = box.querySelector('.recnote');
    if (!window.MediaRecorder || !navigator.mediaDevices) { if (note) note.textContent = box.dataset.nosupport; return; }
    if (btn.dataset.rec === 'stop') { if (box._rec && box._rec.state !== 'inactive') box._rec.stop(); return; }
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      var mime = pickMime(), rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      var chunks = [];
      box._rec = rec;
      rec.ondataavailable = function (ev) { if (ev.data && ev.data.size) chunks.push(ev.data); };
      rec.onstop = function () {
        stream.getTracks().forEach(function (t) { t.stop(); });
        var type = (mime || 'audio/webm').split(';')[0];
        var blob = new Blob(chunks, { type: type });
        var ext = type.indexOf('mp4') > -1 ? 'm4a' : (type.indexOf('ogg') > -1 ? 'ogg' : 'webm');
        var file = new File([blob], 'answer.' + ext, { type: type });
        try {
          var dt = new DataTransfer(); dt.items.add(file); input.files = dt.files;
        } catch (err) { if (note) note.textContent = box.dataset.nofile; }
        if (audio) { audio.src = URL.createObjectURL(blob); audio.hidden = false; }
        btn.dataset.rec = 'rec'; btn.textContent = btn.dataset.again;
        if (note) note.textContent = box.dataset.ready;
      };
      rec.start();
      btn.dataset.rec = 'stop'; btn.textContent = btn.dataset.stop;
      if (note) note.textContent = box.dataset.recording;
    }).catch(function () { if (note) note.textContent = box.dataset.denied; });
  });
})();
