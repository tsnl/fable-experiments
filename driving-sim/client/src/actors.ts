// Dynamic actors: cars and pedestrians. Meshes are created once (traffic
// and pedestrians are fixed-size pools; player cars come and go with
// connections) and repositioned every frame from interpolated server state.

import * as THREE from 'three'
import { lerpAngle } from './net'
import type { Scenery } from './scene'
import type { PlayerState } from './types'

export interface CarMesh {
  group: THREE.Group
  frontWheels: THREE.Group[]
  brakeLights: THREE.Mesh[]
}

/** A low-poly car built from boxes and cylinders. Local +x is forward. */
export function buildCarMesh(bodyColor: number): CarMesh {
  const group = new THREE.Group()
  const add = <T extends THREE.Object3D>(obj: T, x: number, y: number, z: number): T => {
    obj.position.set(x, y, z)
    obj.castShadow = true
    group.add(obj)
    return obj
  }
  const body = new THREE.MeshLambertMaterial({ color: bodyColor })
  const glass = new THREE.MeshLambertMaterial({ color: 0x26323d })
  const dark = new THREE.MeshLambertMaterial({ color: 0x1a1c1f })

  add(new THREE.Mesh(new THREE.BoxGeometry(4.2, 0.55, 1.9), body), 0, 0.62, 0)
  add(new THREE.Mesh(new THREE.BoxGeometry(2.0, 0.55, 1.7), glass), -0.35, 1.15, 0)

  const wheelGeo = new THREE.CylinderGeometry(0.34, 0.34, 0.26, 10)
  wheelGeo.rotateX(Math.PI / 2) // axle along local z
  const frontWheels: THREE.Group[] = []
  for (const [x, z] of [[1.35, 0.85], [1.35, -0.85], [-1.35, 0.85], [-1.35, -0.85]]) {
    const wheel = new THREE.Mesh(wheelGeo, dark)
    wheel.castShadow = true
    if (x! > 0) {
      const pivot = new THREE.Group()
      pivot.position.set(x!, 0.34, z!)
      pivot.add(wheel)
      group.add(pivot)
      frontWheels.push(pivot)
    } else {
      add(wheel, x!, 0.34, z!)
    }
  }

  const lampGeo = new THREE.BoxGeometry(0.08, 0.16, 0.3)
  const headMat = new THREE.MeshBasicMaterial({ color: 0xfff6cc })
  add(new THREE.Mesh(lampGeo, headMat), 2.11, 0.62, 0.6)
  add(new THREE.Mesh(lampGeo, headMat), 2.11, 0.62, -0.6)
  const brakeLights = [
    add(new THREE.Mesh(lampGeo, new THREE.MeshBasicMaterial({ color: 0x550f0c })), -2.11, 0.62, 0.6),
    add(new THREE.Mesh(lampGeo, new THREE.MeshBasicMaterial({ color: 0x550f0c })), -2.11, 0.62, -0.6),
  ]
  return { group, frontWheels, brakeLights }
}

export class TrafficPool {
  private cars: THREE.Group[]

  constructor(scene: THREE.Scene, colors: number[]) {
    this.cars = colors.map((color) => {
      const { group } = buildCarMesh(color)
      scene.add(group)
      return group
    })
  }

  update(states: [number, number, number][]): void {
    states.forEach(([x, z, heading], i) => {
      const car = this.cars[i]
      if (!car) return
      car.position.set(x, 0, z)
      car.rotation.y = -heading
    })
  }
}

const SHIRTS = [0xc65a4e, 0x4e7fc6, 0x58a06b, 0xc6a94e, 0x8a5ec0, 0x5aa7b0, 0xb0567a]
const SKINS = [0xf0c8a0, 0xd9a06b, 0xa06a3f, 0x7c4a2a]

export class PedPool {
  private groups: THREE.Group[] = []
  private tilts: number[] = []
  private phases: number[] = []
  private lastPos: [number, number][] = []

  constructor(scene: THREE.Scene, count: number, private scenery: Scenery) {
    for (let i = 0; i < count; i++) {
      const g = new THREE.Group()
      const legs = new THREE.Mesh(
        new THREE.BoxGeometry(0.24, 0.55, 0.3),
        new THREE.MeshLambertMaterial({ color: 0x30343c }),
      )
      legs.position.y = 0.28
      const torso = new THREE.Mesh(
        new THREE.BoxGeometry(0.3, 0.55, 0.42),
        new THREE.MeshLambertMaterial({ color: SHIRTS[i % SHIRTS.length] }),
      )
      torso.position.y = 0.83
      const head = new THREE.Mesh(
        new THREE.SphereGeometry(0.14, 8, 8),
        new THREE.MeshLambertMaterial({ color: SKINS[(i * 7) % SKINS.length] }),
      )
      head.position.y = 1.28
      for (const mesh of [legs, torso, head]) {
        mesh.castShadow = true
        g.add(mesh)
      }
      const scale = 0.9 + ((i * 13) % 10) / 45
      g.scale.setScalar(scale)
      scene.add(g)
      this.groups.push(g)
      this.tilts.push(0)
      this.phases.push(i * 1.7)
      this.lastPos.push([0, 0])
    }
  }

  update(states: [number, number, number, number][], dt: number): void {
    states.forEach(([x, z, heading, down], i) => {
      const g = this.groups[i]
      if (!g) return
      const [lx, lz] = this.lastPos[i]!
      const moved = Math.hypot(x - lx, z - lz)
      this.lastPos[i] = [x, z]
      this.phases[i]! += moved * 4

      const tiltTarget = down ? Math.PI / 2 : 0
      this.tilts[i]! += (tiltTarget - this.tilts[i]!) * Math.min(1, 10 * dt)

      const bob = down ? 0 : Math.abs(Math.sin(this.phases[i]!)) * 0.06
      g.position.set(x, this.scenery.groundHeight(x, z) + bob, z)
      g.rotation.y = -heading
      g.rotation.x = this.tilts[i]!
    })
  }
}

export class PlayerPool {
  private meshes = new Map<number, CarMesh>()
  private headings = new Map<number, number>()

  constructor(private scene: THREE.Scene, private scenery: Scenery,
              private ownId: number) {}

  update(players: PlayerState[], own: PlayerState | null, braking: boolean,
         dt: number): void {
    const seen = new Set<number>()
    for (const p of players) {
      seen.add(p.id)
      let mesh = this.meshes.get(p.id)
      if (!mesh) {
        // Own car is always red; other players cycle through a palette.
        mesh = buildCarMesh(p.id === this.ownId ? 0xd23c2f : [0x2f7fbf, 0xbf8f2f, 0x2fbf8a, 0x8a2fbf][p.id % 4]!)
        this.scene.add(mesh.group)
        this.meshes.set(p.id, mesh)
        this.headings.set(p.id, p.heading)
      }
      const state = p.id === this.ownId && own ? own : p
      const y = this.scenery.groundHeight(state.x, state.z)
      mesh.group.position.set(state.x, y, state.z)
      // Smooth heading a touch: snapshots arrive at 30 Hz.
      const h = lerpAngle(this.headings.get(p.id)!, state.heading, Math.min(1, 18 * dt))
      this.headings.set(p.id, h)
      mesh.group.rotation.y = -h
      for (const w of mesh.frontWheels) w.rotation.y = -state.steer
      const lit = p.id === this.ownId && braking
      for (const l of mesh.brakeLights) {
        ;(l.material as THREE.MeshBasicMaterial).color.setHex(lit ? 0xff2a1d : 0x550f0c)
      }
    }
    for (const [id, mesh] of this.meshes) {
      if (!seen.has(id)) {
        this.scene.remove(mesh.group)
        this.meshes.delete(id)
        this.headings.delete(id)
      }
    }
  }
}
