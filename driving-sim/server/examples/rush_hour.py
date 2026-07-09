"""Example scenario: rush hour.

Doubles the traffic at start, then logs a simple congestion metric — mean
traffic speed and how many cars are stationary — every 10 simulated seconds.

Run it against the live server:

    python -m driving_sim --scenario examples.rush_hour:RushHour

or as a batch job, faster than realtime:

    python -m driving_sim --headless --duration 300 --scenario examples.rush_hour:RushHour
"""

from __future__ import annotations

import statistics

from driving_sim.sim.world import World


class RushHour:
    def __init__(self) -> None:
        self.next_report = 10.0

    def on_start(self, world: World) -> None:
        for _ in range(len(world.traffic.cars)):
            world.traffic.spawn_car()
        print(f"rush hour: traffic doubled to {len(world.traffic.cars)} cars")

    def on_tick(self, world: World, dt: float) -> None:
        if world.time < self.next_report:
            return
        self.next_report += 10.0
        speeds = [car.speed for car in world.traffic.cars]
        stopped = sum(s < 0.3 for s in speeds)
        print(f"t={world.time:6.1f}s  mean speed {statistics.mean(speeds):5.2f} m/s  "
              f"{stopped}/{len(speeds)} stationary")
