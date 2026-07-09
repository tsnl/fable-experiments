import math

from driving_sim.sim.city import City
from driving_sim.sim.vehicle import Vehicle


def make_car() -> tuple[Vehicle, City]:
    city = City(seed=1)
    node = city.nodes[0]
    # Middle of a road heading east, clear of any building.
    return Vehicle(1, node.x + 10, node.z, 0.0), city


def drive(car: Vehicle, city: City, seconds: float, **inputs) -> None:
    for key, value in inputs.items():
        setattr(car.input, key, value)
    for _ in range(int(seconds * 60)):
        car.step(1 / 60, city)


def test_accelerates_and_brakes():
    car, city = make_car()
    drive(car, city, 3.0, forward=True)
    assert car.forward_speed() > 15
    # Braking sheds all forward speed well within 1.5 s (holding S past the
    # stop shifts into reverse, which test_reverses covers).
    drive(car, city, 1.5, forward=False, back=True)
    assert car.forward_speed() < 0.5


def test_reverses():
    car, city = make_car()
    drive(car, city, 2.0, back=True)
    assert car.forward_speed() < -1


def test_steers_right():
    car, city = make_car()
    drive(car, city, 1.5, forward=True)
    drive(car, city, 1.0, forward=True, right=True)
    assert car.heading > 0.15  # heading grows from +x toward +z (a right turn)


def test_handbrake_reduces_grip_and_slides():
    car, city = make_car()
    drive(car, city, 3.0, forward=True)
    drive(car, city, 0.8, forward=True, right=True, handbrake=True)
    fx, fz = math.cos(car.heading), math.sin(car.heading)
    lateral = car.vx * -fz + car.vz * fx
    assert abs(lateral) > 0.5  # the car is visibly sliding


def test_deterministic():
    a, city_a = make_car()
    b, city_b = make_car()
    for car, city in ((a, city_a), (b, city_b)):
        drive(car, city, 2.0, forward=True)
        drive(car, city, 1.0, forward=True, left=True)
    assert (a.x, a.z, a.heading) == (b.x, b.z, b.heading)


def test_building_blocks_the_car():
    car, city = make_car()
    building = city.buildings[0]
    # Aim straight at a building from a car-length away.
    car.x, car.z = building.x - building.w / 2 - 5, building.z
    car.heading = 0.0
    car.vx = car.vz = 0.0
    drive(car, city, 3.0, forward=True)
    assert car.x < building.x - building.w / 2  # never inside
