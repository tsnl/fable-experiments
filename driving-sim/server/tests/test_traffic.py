import random

from driving_sim.config import SimConfig
from driving_sim.sim.city import City, axis_of
from driving_sim.sim.traffic import STOP_MARGIN, Traffic, TrafficCar
from driving_sim.sim.world import World


def test_cars_stop_for_red_lights():
    """Plant a car just up the lane from a light that stays red, and check it
    holds at the stop line instead of entering the intersection."""
    city = City(seed=3)
    traffic = Traffic(city, count=0, rng=random.Random(0))

    # Find a lane whose destination light is red for the next few seconds.
    lane = next(
        ln for ln in city.lanes
        if City.light_for(ln.dst, axis_of(ln.dir), 0.0) == "red"
        and City.light_for(ln.dst, axis_of(ln.dir), 3.0) == "red"
    )
    car = TrafficCar(lane=lane, s=lane.length - 20, cruise=10.0, color=0, speed=10.0)
    traffic.cars.append(car)

    class NoPeds:
        peds = ()

    t = 0.0
    while t < 3.0:
        traffic.step(1 / 60, t, players=[], pedestrians=NoPeds())
        t += 1 / 60
    assert car.turn is None, "car entered the intersection on red"
    assert car.s <= lane.length - STOP_MARGIN + 0.5
    assert car.speed < 0.5


def test_cars_queue_behind_each_other():
    city = City(seed=3)
    traffic = Traffic(city, count=0, rng=random.Random(0))
    lane = city.lanes[0]
    leader = TrafficCar(lane=lane, s=25.0, cruise=0.0, color=0)   # parked
    follower = TrafficCar(lane=lane, s=5.0, cruise=11.0, color=0, speed=11.0)
    traffic.cars += [leader, follower]

    class NoPeds:
        peds = ()

    t = 0.0
    while t < 4.0:
        traffic.step(1 / 60, t, players=[], pedestrians=NoPeds())
        t += 1 / 60
    assert follower.s < leader.s - 3, "follower failed to keep a gap"


def test_traffic_flows_over_time():
    """In a long run, traffic as a whole must keep moving — a hard deadlock
    would show up as near-universal standstill."""
    world = World(SimConfig(seed=11))
    for _ in range(60 * 60):  # one simulated minute
        world.step(1 / 60)
    moving = sum(car.speed > 0.5 for car in world.traffic.cars)
    assert moving >= len(world.traffic.cars) // 3
