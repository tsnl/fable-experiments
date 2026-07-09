"""Command line entry point.

Serve mode (default) runs the websocket server and browser client:

    python -m driving_sim --port 8000

Headless mode runs the simulation as fast as the machine allows — no
clients, no pacing — which is the mode batch research jobs want:

    python -m driving_sim --headless --duration 120 --scenario examples.rush_hour:RushHour
"""

from __future__ import annotations

import argparse
import logging
import statistics
import sys
import time

from .config import SimConfig
from .scenario import NullScenario, load_scenario
from .sim.world import World


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="driving-sim")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--traffic", type=int, default=36, help="number of AI cars")
    p.add_argument("--pedestrians", type=int, default=70)
    p.add_argument("--scenario", metavar="pkg.module:Class",
                   help="scenario class to load (see driving_sim/scenario.py)")
    p.add_argument("--headless", action="store_true",
                   help="run without a server, as fast as possible")
    p.add_argument("--duration", type=float, default=60.0,
                   help="simulated seconds to run in headless mode")
    return p


def run_headless(config: SimConfig, scenario, duration: float) -> None:
    world = World(config)
    scenario.on_start(world)
    dt = 1 / config.tick_rate
    ticks = int(duration * config.tick_rate)
    started = time.perf_counter()
    for _ in range(ticks):
        world.step(dt)
        scenario.on_tick(world, dt)
    elapsed = time.perf_counter() - started
    speeds = [c.speed for c in world.traffic.cars]
    print(f"simulated {duration:.0f} s in {elapsed:.2f} s "
          f"({duration / elapsed:.1f}x realtime)")
    print(f"traffic mean speed {statistics.mean(speeds):.2f} m/s, "
          f"{sum(s < 0.3 for s in speeds)}/{len(speeds)} cars stationary")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    config = SimConfig(seed=args.seed, n_traffic=args.traffic,
                       n_pedestrians=args.pedestrians)
    scenario = load_scenario(args.scenario) if args.scenario else NullScenario()

    if args.headless:
        run_headless(config, scenario, args.duration)
        return

    import uvicorn

    from .app import create_app

    uvicorn.run(create_app(config, scenario), host=args.host, port=args.port,
                log_level="info")


if __name__ == "__main__":
    main(sys.argv[1:])
