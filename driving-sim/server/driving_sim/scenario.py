"""Scenario API: the Python extension point.

A scenario is any class with these two (optional) methods:

    class MyScenario:
        def on_start(self, world: World) -> None: ...
        def on_tick(self, world: World, dt: float) -> None: ...

`on_start` runs once before the first tick; `on_tick` runs after every
simulation step. The world is live — scenarios may inspect and mutate
anything on it: `world.traffic.cars`, `world.pedestrians.peds`,
`world.players`, `world.city`, `world.time`. See examples/rush_hour.py.

Scenarios are loaded from a "module.path:ClassName" spec, so research code
never has to live inside this package.
"""

from __future__ import annotations

import importlib
from typing import Protocol, runtime_checkable

from .sim.world import World


@runtime_checkable
class Scenario(Protocol):
    def on_start(self, world: World) -> None: ...
    def on_tick(self, world: World, dt: float) -> None: ...


class NullScenario:
    """Used when no scenario is configured."""

    def on_start(self, world: World) -> None:
        pass

    def on_tick(self, world: World, dt: float) -> None:
        pass


def load_scenario(spec: str) -> Scenario:
    """Instantiate a scenario from a "package.module:ClassName" spec."""
    module_path, _, class_name = spec.partition(":")
    if not class_name:
        raise ValueError(f"scenario spec {spec!r} must look like 'pkg.module:ClassName'")
    cls = getattr(importlib.import_module(module_path), class_name)
    scenario = cls()
    # Fill in whichever hooks the class chose not to define.
    if not hasattr(scenario, "on_start"):
        scenario.on_start = lambda world: None
    if not hasattr(scenario, "on_tick"):
        scenario.on_tick = lambda world, dt: None
    return scenario
