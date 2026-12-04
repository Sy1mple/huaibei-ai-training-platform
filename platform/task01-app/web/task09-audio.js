class StudentAudioCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(4096);
    this.offset = 0;
    this.finished = false;
    this.port.onmessage = event => {
      if (event.data === 'finish') {
        this.deliver();
        this.finished = true;
        this.port.postMessage('finished');
      }
    };
  }

  deliver() {
    if (!this.offset) return;
    const chunk = this.block.slice(0, this.offset);
    this.port.postMessage(chunk, [chunk.buffer]);
    this.offset = 0;
  }

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (!channel || this.finished) return !this.finished;
    for (const sample of channel) {
      this.block[this.offset] = sample;
      if (++this.offset === this.block.length) this.deliver();
    }
    return true;
  }
}

registerProcessor('student-audio-capture', StudentAudioCapture);
