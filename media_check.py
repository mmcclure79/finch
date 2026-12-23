"""Offline playback check. Never run scripts in a user tab."""
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QDialogButtonBox
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineSettings, qWebEngineChromiumVersion
from media_samples import MP4, WEBM, HE_AAC

LABELS = ("WebM · VP9 and Opus", "MP4 · H.264 and AAC", "Streaming · HE-AAC v2")
PAGE = """<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src blob: data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<body style="margin:0"><script>
async function check(source, streaming) {
  const v = document.createElement('video');
  v.muted = true;
  v.width = streaming ? 1 : 160; v.height = 90;
  document.body.append(v);
  let timer;
  try {
    return await new Promise(resolve => {
      timer = setTimeout(() => resolve('Timed out'), 8000);
      v.onerror = () => resolve(v.error.code === 4 ? 'Unsupported' : 'Decode error');
      v.onended = () => {
        const good = v.currentTime >= (streaming ? 1.9 : 0.95)
          && v.webkitAudioDecodedByteCount > 0
          && (streaming || v.getVideoPlaybackQuality().totalVideoFrames >= 15);
        resolve(good ? 'Passed' : 'Incomplete');
      };
      const play = () => v.play().catch(e => resolve(e.name));
      if (!streaming) { v.src = source; play(); return; }
      const ms = new MediaSource();
      ms.onsourceopen = () => {
        try {
          const b = ms.addSourceBuffer('video/mp4; codecs="mp4a.40.29"');
          b.onerror = () => resolve('Stream error');
          b.onupdateend = () => { ms.endOfStream(); play(); };
          b.appendBuffer(Uint8Array.from(atob(source), c => c.charCodeAt(0)));
        } catch(e) { resolve(e.name === 'NotSupportedError' ? 'Unsupported' : e.name); }
      };
      v.src = URL.createObjectURL(ms);
    });
  } finally {
    clearTimeout(timer);
    if (v.src.startsWith('blob:')) URL.revokeObjectURL(v.src);
    v.remove();
  }
}
Promise.all([check('data:video/webm;base64,%s',false),
             check('data:video/mp4;base64,%s',false),check('%s',true)])
  .then(values => window.results = values);
</script>""" % (WEBM, MP4, HE_AAC)


class PlaybackCheck(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Finch · Playback check")
        self.setMinimumWidth(420)
        self.results = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Testing muted local clips · Chromium " + qWebEngineChromiumVersion()))
        self.rows = [QLabel(name + " — Checking…") for name in LABELS]
        for row in self.rows:
            row.setTextFormat(Qt.TextFormat.PlainText)
            layout.addWidget(row)
        self.view = QWebEngineView(self)
        self.view.setFixedHeight(94)
        layout.addWidget(self.view)
        self.view.settings().setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        if getattr(parent, "data_dir", None):
            from codec_panel import Panel, openh264
            if openh264.TARGET:
                codec = buttons.addButton("OpenH264 · Local video…", QDialogButtonBox.ButtonRole.ActionRole)
                codec.clicked.connect(lambda: Panel(self, parent.data_dir).exec())
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.finished.connect(lambda _: self.timer.stop())
        self.view.setHtml(PAGE)
        self.timer.start(250)
        self.deadline = QTimer(self)
        self.deadline.setSingleShot(True)
        self.deadline.timeout.connect(lambda: self.receive(['Timed out'] * len(LABELS)))
        self.deadline.start(15000)

    def poll(self):
        self.view.page().runJavaScript("window.results", self.receive)

    def receive(self, values):
        if self.results is not None or not isinstance(values, list) or len(values) != len(LABELS):
            return
        self.results = values
        self.timer.stop()
        self.deadline.stop()
        for row, label, status in zip(self.rows, LABELS, values):
            row.setText(label + " — " + status)
        self.view.deleteLater()


def run_check(app):
    check = PlaybackCheck()
    check.show()
    def finish():
        if check.results is not None:
            for row in check.rows:
                print(row.text(), flush=True)
            app.exit(0 if all(s == "Passed" for s in check.results) else 1)
    timer = QTimer()
    timer.timeout.connect(finish)
    timer.start(250)
    app.exec()
    return 0 if check.results == ["Passed"] * len(LABELS) else 1
