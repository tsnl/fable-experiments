// Local sound: an engine drone whose pitch follows the car's speed, and a
// horn. Audio contexts need a user gesture, so start() runs on first click.

export class EngineAudio {
  private ctx: AudioContext | null = null
  private osc: OscillatorNode | null = null
  private gain: GainNode | null = null

  start(): void {
    if (this.ctx) return
    this.ctx = new AudioContext()
    this.osc = this.ctx.createOscillator()
    this.osc.type = 'sawtooth'
    const filter = this.ctx.createBiquadFilter()
    filter.type = 'lowpass'
    filter.frequency.value = 500
    this.gain = this.ctx.createGain()
    this.gain.gain.value = 0
    this.osc.connect(filter).connect(this.gain).connect(this.ctx.destination)
    this.osc.start()
  }

  update(speedMs: number, throttle: boolean): void {
    if (!this.ctx || !this.osc || !this.gain) return
    const t = this.ctx.currentTime
    const freq = 55 + Math.abs(speedMs) * 3.4 + (throttle ? 14 : 0)
    this.osc.frequency.setTargetAtTime(freq, t, 0.08)
    this.gain.gain.setTargetAtTime(0.025 + Math.abs(speedMs) * 0.0006, t, 0.1)
  }

  horn(): void {
    if (!this.ctx) return
    const t = this.ctx.currentTime
    for (const freq of [420, 530]) {
      const osc = this.ctx.createOscillator()
      osc.type = 'square'
      osc.frequency.value = freq
      const gain = this.ctx.createGain()
      gain.gain.setValueAtTime(0.045, t)
      gain.gain.setTargetAtTime(0, t + 0.22, 0.03)
      osc.connect(gain).connect(this.ctx.destination)
      osc.start(t)
      osc.stop(t + 0.45)
    }
  }
}
