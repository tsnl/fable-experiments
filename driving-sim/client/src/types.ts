// Wire types. These mirror the payloads built in server/driving_sim/sim/world.py
// and city.py — if you change one side, change the other.

export interface CityParams {
  blocks: number
  roadW: number
  block: number
  pitch: number
  laneOff: number
  curbH: number
  sidewalk: number
  cycle: number
  origin: number
  edge: number
}

export interface CityData {
  params: CityParams
  nodeOffsets: number[]
  /** [x, z, w, d, h, color] */
  buildings: [number, number, number, number, number, number][]
  /** [x, z, crownRadius, crownHeight, color] */
  trees: [number, number, number, number, number][]
  /** [x, z, dx, dz, nodeIndex, axis] — one fixture per intersection approach */
  poles: [number, number, number, number, number, number][]
}

export interface Welcome {
  type: 'welcome'
  playerId: number
  tickRate: number
  snapshotRate: number
  trafficColors: number[]
  pedCount: number
  city: CityData
}

export interface PlayerState {
  id: number
  x: number
  z: number
  heading: number
  vx: number
  vz: number
  steer: number
  incidents: number
  hit: boolean
}

/** traffic: [x, z, heading]; peds: [x, z, heading, down] */
export interface Snapshot {
  type: 'snapshot'
  t: number
  players: PlayerState[]
  traffic: [number, number, number][]
  peds: [number, number, number, number][]
}

export type ServerMsg = Welcome | Snapshot

export interface InputState {
  forward: boolean
  back: boolean
  left: boolean
  right: boolean
  handbrake: boolean
}
