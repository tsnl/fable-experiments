// The DOM overlay: speedometer, incident count, connection status and the
// red flash on collisions.

export class Hud {
  private speedEl = document.getElementById('speed')!
  private metaEl = document.getElementById('meta')!
  private statusEl = document.getElementById('status')!
  private flashEl = document.getElementById('flash')!
  private flashUntil = 0

  setStatus(text: string): void {
    this.statusEl.textContent = text
  }

  update(speedMs: number, reversing: boolean, incidents: number,
         playersOnline: number, hit: boolean): void {
    const kmh = Math.round(Math.abs(speedMs) * 3.6)
    this.speedEl.innerHTML = `${kmh}<small> km/h</small>`
    const gear = reversing ? 'R' : 'D'
    const others = playersOnline > 1 ? ` · ${playersOnline} drivers online` : ''
    this.metaEl.textContent = `${gear} · incidents: ${incidents}${others}`
    const now = performance.now()
    if (hit) this.flashUntil = now + 150
    ;(this.flashEl as HTMLElement).style.opacity = now < this.flashUntil ? '1' : '0'
  }
}
