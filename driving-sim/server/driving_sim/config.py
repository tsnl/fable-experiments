"""Simulation configuration.

One flat config object, passed explicitly to whatever needs it. Values are
overridable from the CLI (see __main__.py); scenarios receive the live world
and can adjust it further at runtime.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SimConfig:
    seed: int = 42
    n_traffic: int = 36
    n_pedestrians: int = 70
    tick_rate: int = 60      # physics steps per simulated second
    snapshot_rate: int = 30  # state broadcasts per second
