// Keyboard -> input state. The full state is sent whenever any key changes;
// the websocket is TCP, so no repeats or heartbeats are needed.

import type { Connection } from './net'
import type { InputState } from './types'

const KEYMAP: Record<string, keyof InputState> = {
  KeyW: 'forward', ArrowUp: 'forward',
  KeyS: 'back', ArrowDown: 'back',
  KeyA: 'left', ArrowLeft: 'left',
  KeyD: 'right', ArrowRight: 'right',
  Space: 'handbrake',
}

export class Input {
  readonly state: InputState = {
    forward: false, back: false, left: false, right: false, handbrake: false,
  }
  onCamera: (() => void) | null = null
  onHorn: (() => void) | null = null

  constructor(conn: Connection) {
    const apply = (code: string, down: boolean): void => {
      const key = KEYMAP[code]
      if (key === undefined || this.state[key] === down) return
      this.state[key] = down
      conn.sendInput(this.state)
    }
    window.addEventListener('keydown', (ev) => {
      if (ev.repeat) return
      if (ev.code === 'KeyR') conn.sendReset()
      if (ev.code === 'KeyC') this.onCamera?.()
      if (ev.code === 'KeyH') this.onHorn?.()
      if (ev.code === 'Space') ev.preventDefault()
      apply(ev.code, true)
    })
    window.addEventListener('keyup', (ev) => apply(ev.code, false))
    // Don't keep driving into a wall when the tab loses focus.
    window.addEventListener('blur', () => {
      let changed = false
      for (const key of Object.keys(this.state) as (keyof InputState)[]) {
        if (this.state[key]) {
          this.state[key] = false
          changed = true
        }
      }
      if (changed) conn.sendInput(this.state)
    })
  }
}
