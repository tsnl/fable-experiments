// Traffic-light timing, mirrored from server/driving_sim/sim/city.py.
// The server never sends light states over the wire: clients reconstruct
// them from the snapshot's sim time and each node's phase offset. The
// window boundaries below are protocol constants shared with the server.

export type Light = 'green' | 'amber' | 'red'

const WINDOWS: Record<number, [number, number, number]> = {
  0: [0, 8, 10],   // east-west: green until 8 s, amber until 10 s
  1: [10, 18, 20], // north-south
}

export function lightFor(nodeOffset: number, axis: number, cycle: number,
                         time: number): Light {
  const t = (time + nodeOffset) % cycle
  const [g0, g1, a1] = WINDOWS[axis]!
  if (t >= g0 && t < g1) return 'green'
  if (t >= g1 && t < a1) return 'amber'
  return 'red'
}
