// Inputs are separate mono sources. Keep their channel order stable through outages.
class CallPCM extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Int16Array(3200);
    this.index = 0;
  }
  process(inputs) {
    const rep = inputs[0][0];
    const meeting = inputs[1][0];
    const count = rep?.length ?? meeting?.length ?? 0;
    for (let i = 0; i < count; i++) {
      this.block[this.index++] = Math.round(Math.max(-1, Math.min(1, rep?.[i] || 0)) * 32767);
      this.block[this.index++] = Math.round(Math.max(-1, Math.min(1, meeting?.[i] || 0)) * 32767);
      if (this.index === this.block.length) {
        this.port.postMessage(this.block.buffer, [this.block.buffer]);
        this.block = new Int16Array(3200);
        this.index = 0;
      }
    }
    return true;
  }
}
registerProcessor("call-pcm", CallPCM);
