// Runs only in the dedicated signed-out stream trial. No URLs, form data,
// audio buffers or video images leave the page. Do not change player volume.
(() => {
  let video, baseTime, bytes, frames, signal, reader, stream, lastReport = 0;
  let generation = 0;
  const onChannel = () => location.origin === 'https://www.twitch.tv' &&
    /^\/[a-z0-9_]+\/?$/i.test(location.pathname) &&
    !/^\/(login|signup|directory|settings|search|videos|downloads|wallet|subscriptions)\/?$/i.test(location.pathname);
  const stop = () => {
    ++generation;
    if (reader) reader.cancel().catch(() => {});
    if (stream) stream.getTracks().forEach(track => track.stop());
    reader = stream = video = null;
  };
  async function measure(id) {
    stream = video.captureStream();
    const [track] = stream.getAudioTracks();
    if (!track) return;
    reader = new MediaStreamTrackProcessor({track}).readable.getReader();
    while (id === generation) {
      const {value, done} = await reader.read();
      if (done) break;
      try {
        if (id !== generation) break;
        const samples = new Float32Array(value.numberOfFrames);
        value.copyTo(samples, {planeIndex: 0, format: 'f32-planar'});
        for (const sample of samples) if (Math.abs(sample) > 0.0001) signal++;
      } finally {
        value.close();
      }
    }
  }
  const timer = setInterval(() => {
    if (!onChannel()) {
      if (video) stop();
      return;
    }
    const active = [...document.querySelectorAll('video')]
      .filter(v => !v.paused && !v.ended && v.readyState >= 2 && v.clientWidth > 0)
      .sort((a,b) => b.clientWidth - a.clientWidth)[0];
    if (!active) {
      if (video) stop();
      return;
    }
    if (video !== active || active.currentTime < baseTime || active.webkitAudioDecodedByteCount < bytes) {
      stop();
      video = active;
      baseTime = video.currentTime;
      bytes = video.webkitAudioDecodedByteCount || 0;
      frames = signal = 0;
      const id = generation;
      video.requestVideoFrameCallback(function frame() {
        if (id !== generation) return;
        frames++;
        video.requestVideoFrameCallback(frame);
      });
      measure(id).catch(() => {});
    }
    if (performance.now() - lastReport < 3000) return;
    lastReport = performance.now();
    const elapsed = Math.round(1000 * (video.currentTime - baseTime));
    const audio = (video.webkitAudioDecodedByteCount || 0) - bytes;
    const ad = !!document.querySelector('[data-a-target="video-ad-label"]');
    document.title = 'FinchLive:' + [elapsed,frames,audio,signal,+video.muted,+ad].join(',');
  }, 500);
})();
