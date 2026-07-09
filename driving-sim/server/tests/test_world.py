import json

from driving_sim.config import SimConfig
from driving_sim.sim.city import City
from driving_sim.sim.world import World


def make_world(**overrides) -> World:
    return World(SimConfig(**{"seed": 7, **overrides}))


def test_steps_without_error_and_snapshot_serializes():
    world = make_world()
    world.add_player()
    for _ in range(600):  # ten simulated seconds
        world.step(1 / 60)
    snap = json.loads(json.dumps(world.snapshot()))
    assert snap["type"] == "snapshot"
    assert len(snap["traffic"]) == world.config.n_traffic
    assert len(snap["peds"]) == world.config.n_pedestrians
    assert len(snap["players"]) == 1


def test_traffic_stays_on_asphalt():
    """Lane following plus bezier turns must never leave the road surface."""
    world = make_world()
    for _ in range(1800):  # thirty simulated seconds
        world.step(1 / 60)
    for car in world.traffic.cars:
        assert City.ground_height(car.x, car.z) == 0.0, (car.x, car.z)


def test_player_lifecycle():
    world = make_world()
    a = world.add_player()
    b = world.add_player()
    assert a.id != b.id
    world.step(1 / 60)
    world.remove_player(a.id)
    world.step(1 / 60)
    assert list(world.players) == [b.id]


def test_running_over_a_pedestrian_counts_as_incident():
    world = make_world()
    player = world.add_player()
    ped = world.pedestrians.peds[0]
    player.x, player.z = ped.x, ped.z
    player.vx, player.vz = 8.0, 0.0
    world.step(1 / 60)
    assert player.incidents == 1
    assert ped.mode == "down"


def test_welcome_message_shape():
    world = make_world()
    player = world.add_player()
    welcome = json.loads(json.dumps(world.welcome(player)))
    assert welcome["playerId"] == player.id
    assert welcome["city"]["params"]["blocks"] > 0
    assert len(welcome["trafficColors"]) == world.config.n_traffic
    assert welcome["city"]["buildings"]
    assert welcome["city"]["poles"]
