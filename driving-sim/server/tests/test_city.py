from driving_sim.sim.city import BLOCKS, CURB_H, City, PITCH, ROAD_W, axis_of, opposite


def test_network_shape():
    city = City(seed=1)
    assert len(city.nodes) == (BLOCKS + 1) ** 2
    # Each interior edge carries one lane per direction.
    assert len(city.lanes) == 2 * 2 * BLOCKS * (BLOCKS + 1)
    for lane in city.lanes:
        assert lane.length == PITCH - ROAD_W


def test_every_arrival_has_an_exit():
    """No matter how a car enters an intersection, it can leave without a U-turn."""
    city = City(seed=1)
    for lane in city.lanes:
        exits = [
            d for d in range(4)
            if lane.dst.out[d] is not None and d != opposite(lane.dir)
        ]
        assert exits, f"lane {lane.id} arrives at a dead end"


def test_lights_never_green_both_ways():
    city = City(seed=1)
    node = city.nodes[0]
    for tenth in range(0, 400):
        t = tenth / 10
        ew, ns = City.light_for(node, 0, t), City.light_for(node, 1, t)
        assert not (ew == "green" and ns == "green")
        assert not (ew == "amber" and ns == "amber")


def test_light_cycle_covers_both_axes():
    city = City(seed=1)
    node = city.nodes[0]
    seen = {(City.light_for(node, 0, t / 10), City.light_for(node, 1, t / 10))
            for t in range(0, 200)}
    assert ("green", "red") in seen
    assert ("red", "green") in seen


def test_ground_height():
    city = City(seed=1)
    node = city.nodes[0]
    assert city.ground_height(node.x, node.z) == 0.0                  # intersection
    assert city.ground_height(node.x + PITCH / 2, node.z) == 0.0      # road between nodes
    # Centre of the first block is sidewalk/lawn, a curb height up.
    assert city.ground_height(node.x + PITCH / 2, node.z + PITCH / 2) == CURB_H


def test_ped_crossing_windows_align_with_red():
    city = City(seed=1)
    node = city.nodes[0]
    for tenth in range(0, 400):
        t = tenth / 10
        for axis in (0, 1):
            if City.ped_can_cross(node, axis, t):
                assert City.light_for(node, axis, t) == "red"


def test_axis_helpers():
    assert axis_of(0) == axis_of(2) == 0
    assert axis_of(1) == axis_of(3) == 1
    assert opposite(0) == 2 and opposite(3) == 1
