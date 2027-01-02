// The sound of the microphone at whatever rate the device gives, averaged down to 16 kHz and sent
// on in frames of 512 samples. A perfect filter in place of the average got no more words right.
// Plain JavaScript, because it is loaded as it is.
registerProcessor(
  "mic",
  class extends AudioWorkletProcessor {
    step = sampleRate / 16000;
    sum = 0;
    count = 0;
    passed = 0;
    frame = new Float32Array(512);
    filled = 0;

    process([[channel = []]]) {
      for (const sample of channel) {
        this.sum += sample;
        this.count++;
        this.passed++;
        if (this.passed < this.step) continue;
        this.passed -= this.step;
        this.frame[this.filled++] = this.sum / this.count;
        this.sum = this.count = 0;
        if (this.filled < 512) continue;
        this.port.postMessage(this.frame, [this.frame.buffer]);
        this.frame = new Float32Array(512);
        this.filled = 0;
      }
      return true;
    }
  },
);
