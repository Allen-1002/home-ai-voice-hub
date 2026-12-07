// Audio worklets: microphone -> PCM16 chunks, and PCM16 chunks -> speaker.
// The AudioContext runs at 24 kHz, so no resampling is needed here.

class PcmRecorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.chunk = 2400; // 100 ms at 24 kHz
    this.buf = new Int16Array(this.chunk);
    this.n = 0;
    this.muted = false;
    this.port.onmessage = (e) => {
      if (e.data.type === "mute") this.muted = e.data.value;
    };
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch || this.muted) return true;
    for (let i = 0; i < ch.length; i++) {
      const s = Math.max(-1, Math.min(1, ch[i]));
      this.buf[this.n++] = s < 0 ? s * 0x8000 : s * 0x7fff;
      if (this.n === this.chunk) {
        this.port.postMessage(this.buf.buffer, [this.buf.buffer]);
        this.buf = new Int16Array(this.chunk);
        this.n = 0;
      }
    }
    return true;
  }
}

class PcmPlayer extends AudioWorkletProcessor {
  constructor() {
    super();
    this.queue = [];
    this.offset = 0;
    this.played = 0; // samples played for the current answer
    this.itemId = null;
    this.playing = false;
    this.idleFrames = 0;
    this.port.onmessage = (e) => {
      const d = e.data;
      if (d.type === "audio") {
        this.queue.push(new Int16Array(d.buffer));
      } else if (d.type === "start") {
        this.itemId = d.itemId;
        this.played = 0;
      } else if (d.type === "clear") {
        this.queue = [];
        this.offset = 0;
        this.port.postMessage({ type: "stopped", itemId: this.itemId, playedMs: (this.played / sampleRate) * 1000 });
      }
    };
  }

  process(_inputs, outputs) {
    const out = outputs[0][0];
    let i = 0;
    while (i < out.length && this.queue.length) {
      const cur = this.queue[0];
      const take = Math.min(out.length - i, cur.length - this.offset);
      for (let k = 0; k < take; k++) out[i + k] = cur[this.offset + k] / 0x8000;
      i += take;
      this.offset += take;
      this.played += take;
      if (this.offset >= cur.length) {
        this.queue.shift();
        this.offset = 0;
      }
    }
    const hadAudio = i > 0;
    for (; i < out.length; i++) out[i] = 0;

    if (hadAudio) {
      this.idleFrames = 0;
      if (!this.playing) {
        this.playing = true;
        this.port.postMessage({ type: "playing" });
      }
    } else if (this.playing) {
      // Treat short gaps between network chunks as still speaking.
      this.idleFrames += out.length;
      if (this.idleFrames > sampleRate * 0.4) {
        this.playing = false;
        this.port.postMessage({ type: "done", itemId: this.itemId });
      }
    }
    return true;
  }
}

registerProcessor("pcm-recorder", PcmRecorder);
registerProcessor("pcm-player", PcmPlayer);
