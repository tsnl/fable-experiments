// Scenery. Roads, sidewalks and markings are reconstructed from the city
// grid parameters; buildings, trees and light poles come as explicit lists
// in the welcome message. Everything static is baked into one geometry with
// per-vertex colours, so the whole city renders as a single draw call. The
// traffic-light lamps are one InstancedMesh whose colours tick with sim time.

import * as THREE from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { lightFor } from './lights'
import type { CityData } from './types'

const ASPHALT = 0x3d4045
const MARKING = 0xdfe3e6
const CONCRETE = 0x9b9b93
const GRASS = 0x5f8a4c
const FIELD = 0x6d905b

export class Scenery {
  private lampMesh: THREE.InstancedMesh
  private lampInfo: { nodeOffset: number; axis: number; kind: number }[] = []
  private geos: THREE.BufferGeometry[] = []
  private city: CityData

  constructor(scene: THREE.Scene, city: CityData) {
    this.city = city
    this.buildGround()
    this.buildBlocks()
    this.buildBuildingsAndTrees()
    this.lampMesh = this.buildTrafficLights(scene)

    const merged = mergeGeometries(this.geos)
    this.geos = []
    const mesh = new THREE.Mesh(merged, new THREE.MeshLambertMaterial({ vertexColors: true }))
    mesh.castShadow = true
    mesh.receiveShadow = true
    scene.add(mesh)
  }

  /** Sidewalk slabs sit a curb height above the road (mirrors city.py). */
  groundHeight(x: number, z: number): number {
    const { origin, pitch, blocks, roadW, curbH } = this.city.params
    const lx = x - origin
    const lz = z - origin
    const bx = Math.floor(lx / pitch)
    const bz = Math.floor(lz / pitch)
    if (bx < 0 || bz < 0 || bx >= blocks || bz >= blocks) return 0
    const px = lx - bx * pitch
    const pz = lz - bz * pitch
    const inX = px > roadW / 2 && px < pitch - roadW / 2
    const inZ = pz > roadW / 2 && pz < pitch - roadW / 2
    return inX && inZ ? curbH : 0
  }

  updateLights(simTime: number): void {
    const states = ['red', 'amber', 'green'] as const
    const colors = [0xff3b30, 0xffb100, 0x2ee65a]
    const c = new THREE.Color()
    this.lampInfo.forEach((lamp, i) => {
      const on =
        lightFor(lamp.nodeOffset, lamp.axis, this.city.params.cycle, simTime) ===
        states[lamp.kind]
      c.setHex(colors[lamp.kind]!).multiplyScalar(on ? 1 : 0.12)
      this.lampMesh.setColorAt(i, c)
    })
    this.lampMesh.instanceColor!.needsUpdate = true
  }

  // ---------------------------------------------------------- construction

  private paint(geo: THREE.BufferGeometry, color: number): void {
    const c = new THREE.Color(color)
    const n = geo.attributes.position!.count
    const arr = new Float32Array(n * 3)
    for (let i = 0; i < n; i++) {
      arr[i * 3] = c.r
      arr[i * 3 + 1] = c.g
      arr[i * 3 + 2] = c.b
    }
    geo.setAttribute('color', new THREE.BufferAttribute(arr, 3))
    this.geos.push(geo)
  }

  /** A box whose *base* sits at height y. */
  private box(w: number, h: number, d: number, x: number, y: number, z: number,
              color: number): void {
    const g = new THREE.BoxGeometry(w, h, d)
    g.translate(x, y + h / 2, z)
    this.paint(g, color)
  }

  private nodePos(index: number): [number, number] {
    const { blocks, pitch, origin } = this.city.params
    const gx = index % (blocks + 1)
    const gz = Math.floor(index / (blocks + 1))
    return [origin + gx * pitch, origin + gz * pitch]
  }

  private buildGround(): void {
    const { blocks, pitch, roadW, origin, block } = this.city.params
    this.box(1600, 0.06, 1600, 0, -0.08, 0, FIELD)

    // Full-length east-west strips, plus the north-south pieces between them
    // (so no two asphalt faces overlap and z-fight).
    const span = blocks * pitch + roadW
    for (let gz = 0; gz <= blocks; gz++) {
      this.box(span, 0.08, roadW, 0, -0.08, origin + gz * pitch, ASPHALT)
    }
    for (let gx = 0; gx <= blocks; gx++) {
      for (let gz = 0; gz < blocks; gz++) {
        this.box(roadW, 0.08, block, origin + gx * pitch, -0.08,
                 origin + gz * pitch + pitch / 2, ASPHALT)
      }
    }

    // Dashed centre lines along every road segment.
    for (let a = 0; a <= blocks; a++) {
      for (let b = 0; b < blocks; b++) {
        for (let i = 0; i < 9; i++) {
          const s = roadW / 2 + 2 + i * 4
          this.box(2, 0.02, 0.15, origin + b * pitch + s, 0, origin + a * pitch, MARKING)
          this.box(0.15, 0.02, 2, origin + a * pitch, 0, origin + b * pitch + s, MARKING)
        }
      }
    }

    // A zebra crossing on every intersection approach; each traffic-light
    // pole marks exactly one approach arm.
    for (const [, , dx, dz, nodeIndex] of this.city.poles) {
      const [nx, nz] = this.nodePos(nodeIndex)
      const cx = nx - dx * (roadW / 2 + 1.3)
      const cz = nz - dz * (roadW / 2 + 1.3)
      for (let i = 0; i < 8; i++) {
        const off = -2.8 + i * 0.8
        this.box(dx !== 0 ? 1.8 : 0.45, 0.02, dx !== 0 ? 0.45 : 1.8,
                 cx + (dz !== 0 ? off : 0), 0, cz + (dx !== 0 ? off : 0), MARKING)
      }
    }
  }

  private buildBlocks(): void {
    const { blocks, pitch, origin, block, curbH, sidewalk } = this.city.params
    for (let bx = 0; bx < blocks; bx++) {
      for (let bz = 0; bz < blocks; bz++) {
        const cx = origin + bx * pitch + pitch / 2
        const cz = origin + bz * pitch + pitch / 2
        this.box(block, curbH, block, cx, 0, cz, CONCRETE)
        const inner = block - 2 * sidewalk
        this.box(inner, 0.02, inner, cx, curbH, cz, GRASS)
      }
    }
  }

  private buildBuildingsAndTrees(): void {
    const { curbH } = this.city.params
    for (const [x, z, w, d, h, color] of this.city.buildings) {
      this.box(w, h, d, x, curbH, z, color)
      this.box(w - 1, 0.5, d - 1, x, curbH + h, z, 0x6e6e68)
    }
    for (const [x, z, r, h, color] of this.city.trees) {
      const trunk = new THREE.CylinderGeometry(0.14, 0.18, 1.4, 6)
      trunk.translate(x, curbH + 0.7, z)
      this.paint(trunk, 0x6b4a2e)
      const crown = new THREE.ConeGeometry(r, h, 7)
      crown.translate(x, curbH + 1.2 + h / 2, z)
      this.paint(crown, color)
    }
  }

  private buildTrafficLights(scene: THREE.Scene): THREE.InstancedMesh {
    const offsets = this.city.nodeOffsets
    for (const [x, z, , , nodeIndex, axis] of this.city.poles) {
      const pole = new THREE.CylinderGeometry(0.08, 0.1, 4.2, 6)
      pole.translate(x, 2.1, z)
      this.paint(pole, 0x2f3236)
      this.box(0.4, 1.15, 0.4, x, 3.0, z, 0x1f2226)
      for (let kind = 0; kind < 3; kind++) {
        this.lampInfo.push({ nodeOffset: offsets[nodeIndex]!, axis, kind })
      }
    }
    const mesh = new THREE.InstancedMesh(
      new THREE.SphereGeometry(0.13, 8, 8),
      new THREE.MeshBasicMaterial(),
      this.lampInfo.length,
    )
    const m = new THREE.Matrix4()
    let i = 0
    for (const [x, z, dx, dz] of this.city.poles) {
      for (let kind = 0; kind < 3; kind++) {
        m.makeTranslation(x - dx * 0.26, 3.95 - kind * 0.36, z - dz * 0.26)
        mesh.setMatrixAt(i++, m)
      }
    }
    scene.add(mesh)
    return mesh
  }
}
