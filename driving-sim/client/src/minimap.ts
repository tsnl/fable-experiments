// A north-up minimap of the whole city, drawn on a 2D canvas overlay.
// Static scenery (roads, blocks, buildings) is rendered once to an offscreen
// layer; each frame just stamps that layer and draws dots for the actors.

import type { RenderState } from './net'
import type { CityData, PlayerState } from './types'

const SIZE = 190      // css pixels, square
const MARGIN = 14     // world metres of grass shown around the city

export class Minimap {
  private canvas: HTMLCanvasElement
  private ctx: CanvasRenderingContext2D
  private staticLayer: HTMLCanvasElement
  private worldMin: number
  private scale: number

  constructor(city: CityData) {
    const { blocks, pitch, roadW, origin } = city.params
    this.worldMin = origin - roadW / 2 - MARGIN
    this.scale = SIZE / (blocks * pitch + roadW + 2 * MARGIN)

    this.canvas = document.createElement('canvas')
    this.canvas.id = 'minimap'
    const dpr = Math.min(devicePixelRatio, 2)
    this.canvas.width = SIZE * dpr
    this.canvas.height = SIZE * dpr
    document.body.appendChild(this.canvas)
    this.ctx = this.canvas.getContext('2d')!
    this.ctx.scale(dpr, dpr)

    this.staticLayer = this.renderStatic(city, dpr)
  }

  private toMap(x: number): number {
    return (x - this.worldMin) * this.scale
  }

  private renderStatic(city: CityData, dpr: number): HTMLCanvasElement {
    const { blocks, pitch, roadW, block, origin } = city.params
    const layer = document.createElement('canvas')
    layer.width = SIZE * dpr
    layer.height = SIZE * dpr
    const ctx = layer.getContext('2d')!
    ctx.scale(dpr, dpr)

    ctx.fillStyle = 'rgba(12, 16, 21, 0.78)'
    ctx.fillRect(0, 0, SIZE, SIZE)

    // Block slabs, then roads on top of the gaps between them.
    ctx.fillStyle = '#2f3a31'
    for (let bx = 0; bx < blocks; bx++) {
      for (let bz = 0; bz < blocks; bz++) {
        const x = this.toMap(origin + bx * pitch + roadW / 2)
        const z = this.toMap(origin + bz * pitch + roadW / 2)
        ctx.fillRect(x, z, block * this.scale, block * this.scale)
      }
    }
    ctx.strokeStyle = '#555b63'
    ctx.lineWidth = Math.max(1.5, roadW * this.scale)
    ctx.lineCap = 'square'
    const lo = this.toMap(origin)
    const hi = this.toMap(origin + blocks * pitch)
    for (let g = 0; g <= blocks; g++) {
      const p = this.toMap(origin + g * pitch)
      ctx.beginPath(); ctx.moveTo(lo, p); ctx.lineTo(hi, p); ctx.stroke()
      ctx.beginPath(); ctx.moveTo(p, lo); ctx.lineTo(p, hi); ctx.stroke()
    }

    ctx.fillStyle = 'rgba(158, 163, 155, 0.85)'
    for (const [x, z, w, d] of city.buildings) {
      ctx.fillRect(this.toMap(x - w / 2), this.toMap(z - d / 2),
                   w * this.scale, d * this.scale)
    }
    return layer
  }

  update(state: RenderState, ownId: number, own: PlayerState | null): void {
    const ctx = this.ctx
    ctx.clearRect(0, 0, SIZE, SIZE)
    ctx.drawImage(this.staticLayer, 0, 0, SIZE, SIZE)

    ctx.fillStyle = 'rgba(217, 185, 106, 0.8)'
    for (const [x, z] of state.peds) {
      ctx.fillRect(this.toMap(x) - 0.7, this.toMap(z) - 0.7, 1.4, 1.4)
    }
    ctx.fillStyle = '#cfd4da'
    for (const [x, z] of state.traffic) {
      ctx.beginPath()
      ctx.arc(this.toMap(x), this.toMap(z), 1.6, 0, 2 * Math.PI)
      ctx.fill()
    }
    // Every driver is a heading triangle: yours red, everyone else's blue
    // with a white outline so they stand apart from the traffic dots.
    for (const p of state.players) {
      const me = p.id === ownId
      const s = me && own ? own : p
      this.drawDriver(s, me ? '#ff5145' : '#1e7fff', me ? 5 : 5, !me)
    }
  }

  private drawDriver(s: PlayerState, color: string, size: number,
                     outline: boolean): void {
    const ctx = this.ctx
    ctx.save()
    ctx.translate(this.toMap(s.x), this.toMap(s.z))
    ctx.rotate(s.heading) // world x-east/z-south matches canvas x-right/y-down
    ctx.beginPath()
    ctx.moveTo(size, 0)
    ctx.lineTo(-size * 0.7, size * 0.6)
    ctx.lineTo(-size * 0.7, -size * 0.6)
    ctx.closePath()
    ctx.fillStyle = color
    ctx.fill()
    if (outline) {
      ctx.strokeStyle = 'rgba(255,255,255,.9)'
      ctx.lineWidth = 1
      ctx.stroke()
    }
    ctx.restore()
  }
}
