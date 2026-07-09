// The network layer: one websocket, a small buffer of recent snapshots, and
// the interpolation that turns 30 Hz updates into smooth 60+ fps motion.
//
// Remote actors (traffic, pedestrians, other players) are rendered a little
// in the past, between two snapshots we already hold. The player's own car
// is instead dead-reckoned forward from the newest snapshot, which keeps
// steering feel tight without simulating physics client-side.

import type { InputState, PlayerState, ServerMsg, Snapshot, Welcome } from './types'

interface StampedSnapshot extends Snapshot {
  recvAt: number // client clock, seconds
}

const BUFFER = 64

const now = () => performance.now() / 1000

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t
}

export function lerpAngle(a: number, b: number, t: number): number {
  const d = ((b - a + Math.PI) % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI) - Math.PI
  return a + d * t
}

export interface RenderState {
  simTime: number
  players: PlayerState[]
  traffic: [number, number, number][]
  peds: [number, number, number, number][]
}

export class Connection {
  private ws: WebSocket
  private snaps: StampedSnapshot[] = []
  private clockOffsets: number[] = []
  private renderDelay = 0.085
  welcome: Welcome | null = null
  closed = false
  onWelcome: ((w: Welcome) => void) | null = null
  onClose: (() => void) | null = null

  constructor(url: string) {
    this.ws = new WebSocket(url)
    this.ws.onmessage = (ev) => this.receive(JSON.parse(ev.data as string) as ServerMsg)
    this.ws.onclose = () => {
      this.closed = true
      this.onClose?.()
    }
  }

  private receive(msg: ServerMsg): void {
    if (msg.type === 'welcome') {
      this.welcome = msg
      this.renderDelay = 2.5 / msg.snapshotRate + 0.02
      this.onWelcome?.(msg)
      return
    }
    const snap: StampedSnapshot = { ...msg, recvAt: now() }
    this.snaps.push(snap)
    if (this.snaps.length > BUFFER) this.snaps.shift()
    // Estimate client-clock minus server-sim-time. The minimum over recent
    // snapshots is the estimate least polluted by network jitter.
    this.clockOffsets.push(snap.recvAt - snap.t)
    if (this.clockOffsets.length > BUFFER) this.clockOffsets.shift()
  }

  private serverNow(): number {
    return now() - Math.min(...this.clockOffsets)
  }

  private send(payload: object): void {
    if (this.ws.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(payload))
  }

  sendInput(input: InputState): void {
    this.send({ type: 'input', ...input })
  }

  sendReset(): void {
    this.send({ type: 'reset' })
  }

  /** Interpolated world state for rendering, or null before the first data. */
  state(): RenderState | null {
    const snaps = this.snaps
    if (snaps.length === 0) return null
    const latest = snaps[snaps.length - 1]!
    const rt = this.serverNow() - this.renderDelay
    let s0 = latest
    let s1 = latest
    for (let i = snaps.length - 1; i > 0; i--) {
      if (snaps[i - 1]!.t <= rt) {
        s0 = snaps[i - 1]!
        s1 = snaps[i]!
        break
      }
    }
    const span = s1.t - s0.t
    const alpha = span > 0 ? Math.min(1, Math.max(0, (rt - s0.t) / span)) : 1
    return {
      simTime: lerp(s0.t, s1.t, alpha),
      players: this.lerpPlayers(s0, s1, alpha),
      traffic: s0.traffic.map((a, i) => {
        const b = s1.traffic[i] ?? a
        return [lerp(a[0], b[0], alpha), lerp(a[1], b[1], alpha),
                lerpAngle(a[2], b[2], alpha)]
      }),
      peds: s0.peds.map((a, i) => {
        const b = s1.peds[i] ?? a
        return [lerp(a[0], b[0], alpha), lerp(a[1], b[1], alpha),
                lerpAngle(a[2], b[2], alpha), b[3]]
      }),
    }
  }

  private lerpPlayers(s0: Snapshot, s1: Snapshot, alpha: number): PlayerState[] {
    return s1.players.map((b) => {
      const a = s0.players.find((p) => p.id === b.id) ?? b
      return {
        ...b,
        x: lerp(a.x, b.x, alpha),
        z: lerp(a.z, b.z, alpha),
        heading: lerpAngle(a.heading, b.heading, alpha),
      }
    })
  }

  /** The player's own car, dead-reckoned from the newest snapshot. */
  own(playerId: number): PlayerState | null {
    const latest = this.snaps[this.snaps.length - 1]
    const me = latest?.players.find((p) => p.id === playerId)
    if (!latest || !me) return null
    const age = Math.min(Math.max(0, this.serverNow() - latest.t), 0.25)
    return { ...me, x: me.x + me.vx * age, z: me.z + me.vz * age }
  }
}
