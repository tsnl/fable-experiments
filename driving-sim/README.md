# driving-sim

A multiplayer city-driving simulator with AI traffic, pedestrians and working
traffic lights. The **entire simulation runs server-side in Python**; the
browser client is a TypeScript + Three.js view onto it. Drive around a
procedurally generated city; every other car, pedestrian and light you see is
simulated authoritatively on the server, and every connected browser gets its
own car in the same shared world.

## Quickstart

Requirements: Python 3.11+, Node 20+.

```bash
# 1. build the browser client
cd client
npm install
npm run build

# 2. install and run the server (serves the built client too)
cd ../server
python -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]'
python -m driving_sim --port 8000
```

Open http://localhost:8000 — open it in two windows and you'll see each
other driving.

| Key | Action |
| --- | --- |
| W / S | throttle · brake, then reverse |
| A / D | steer |
| Space | handbrake (low grip: slides) |
| C | chase / overhead camera |
| H | horn |
| R | reset car to spawn |

The minimap (top-right) shows the whole city live: traffic in gray,
pedestrians in amber, other drivers as blue triangles, you as the red one.

## Architecture

```
 browser (TypeScript + Three.js)          server (Python 3.11, FastAPI)
┌────────────────────────────────┐       ┌─────────────────────────────────┐
│ input.ts    keyboard state     │──ws──▶│ app.py      websocket + loop    │
│ net.ts      snapshot buffer,   │       │ protocol.py pydantic validation │
│             interpolation      │◀──ws──│ sim/world.py                    │
│ scene.ts    city scenery       │ 30 Hz │   ├─ city.py    grid, lanes,    │
│ actors.ts   car/ped pools      │ snaps │   │             lights, layout  │
│ main.ts     camera, HUD, loop  │       │   ├─ vehicle.py player physics  │
└────────────────────────────────┘       │   ├─ traffic.py AI cars         │
                                         │   └─ pedestrians.py             │
        scenario API (yours) ──────────▶ │ scenario.py on_start / on_tick  │
                                         └─────────────────────────────────┘
```

**The server is authoritative.** It ticks the world at 60 Hz (fixed timestep,
wall-clock paced) and broadcasts JSON snapshots at 30 Hz. Clients send input
state only when a key changes; the server simulates all player cars, traffic,
pedestrians and collisions. Nothing about the world is decided client-side,
which is what makes the sim usable for research: one process owns ground
truth, and browsers are just viewports.

**Clients hide the network.** Remote actors are rendered ~85 ms in the past,
interpolated between two snapshots already in hand. Your own car is instead
dead-reckoned forward from the newest snapshot using its velocity, which keeps
steering feel tight on LAN/localhost without duplicating physics in the
client. Traffic-light states never cross the wire at all — clients derive them
from snapshot sim-time plus each intersection's phase offset (sent once in the
welcome message), so lights are always exactly in sync.

**The wire protocol is four message types**, documented in
`client/src/types.ts` and `server/driving_sim/protocol.py`:

- `welcome` (server→client, once): your player id, tick rates, and the full
  city description (grid parameters, buildings, trees, light poles).
- `snapshot` (server→client, 30 Hz): sim time, all player cars, and compact
  `[x, z, heading]` arrays for the fixed pools of traffic and pedestrians.
- `input` (client→server, on change): full key state.
- `reset` (client→server): respawn.

## Python extensibility (research API)

A scenario is any Python class with `on_start(world)` and/or
`on_tick(world, dt)`. It receives the *live* world every tick and may inspect
or mutate anything — spawn traffic, move pedestrians, record metrics, drive a
car programmatically. Load it by module path:

```bash
python -m driving_sim --scenario examples.rush_hour:RushHour
```

For batch/offline experiments there's headless mode: no server, no pacing,
just the simulation as fast as the machine allows (~15x realtime at default
scale, pure Python):

```bash
python -m driving_sim --headless --duration 300 \
    --scenario examples.rush_hour:RushHour
```

`examples/rush_hour.py` shows the pattern: double the traffic, then log a
congestion metric every 10 simulated seconds. Everything the sim knows is
reachable from `world` (`world.traffic.cars`, `world.pedestrians.peds`,
`world.players`, `world.city`, `world.time`), and the sim core has no
networking or asyncio in it, so scenarios behave identically live and
headless. Determinism: same seed (`--seed`), same city and same traffic.

## Development

```bash
# server: tests and lint
cd server
pytest
ruff check .

# client: typecheck + build, or hot-reloading dev server
cd client
npm run build
npm run dev        # vite on :5173, proxies /ws to the Python server on :8000
```

Useful server flags: `--traffic 72 --pedestrians 150 --seed 7`.
`GET /healthz` reports player count and sim time.

## Scaling notes

Choices here favour development velocity and readability at the current scale
(dozens of cars/pedestrians, a handful of clients). The seams to widen first
when a workload outgrows them, in order:

1. **Snapshot encoding** — swap JSON for msgpack/flatbuffers behind
   `World.snapshot()`; the message shape already avoids per-actor objects.
2. **Interest management** — send each client only actors near its car.
3. **Sim core** — the O(n²) proximity scans in `traffic.py` are the first
   hotspot; add a spatial grid, then vectorise with numpy, then (much later)
   port `sim/` to a compiled core. The module boundary is the API.
4. **WAN driving feel** — add client-side prediction with reconciliation for
   the own-car (the current dead reckoning is tuned for LAN latencies).
5. **Rooms** — one `World` per session behind the same FastAPI app.
