import math

import pytest

import engineering_calcs as ec


@pytest.mark.parametrize("p,i", [(0, 4), (25, 8), (50, 12), (75, 16), (100, 20)])
def test_pressure_scaling_points(p, i):
    assert ec.to_current_ma(p, 0, 100) == pytest.approx(i)
    assert ec.from_current_ma(i, 0, 100) == pytest.approx(p)


def test_round_trip_non_zero_lrv():
    for x in (-10, 0, 33.3, 120):
        assert ec.from_current_ma(ec.to_current_ma(x, -10, 120), -10, 120) == pytest.approx(x)


def test_invalid_range_raises():
    with pytest.raises(ValueError):
        ec.to_current_ma(1, 10, 10)


def test_loop_fault_window():
    assert ec.loop_fault(0.0) and ec.loop_fault(3.79) and ec.loop_fault(20.6)
    assert not ec.loop_fault(4.0) and not ec.loop_fault(12.0) and not ec.loop_fault(20.0)


def test_sqrt_flow_extraction():
    # 25 % of flow span gives 6.25 % DP -> 4 + 16*0.0625 = 5 mA
    assert ec.dp_current_from_flow(10, 40) == pytest.approx(5.0)
    assert ec.flow_from_dp_current(5.0, 40) == pytest.approx(10.0)
    assert ec.flow_from_dp_current(4.0, 40) == 0.0           # zero flow
    assert ec.flow_from_dp_current(4.004, 40) == 0.0          # noise below the low-flow cut-off


def test_ultrasonic_distance():
    c = ec.speed_of_sound_air(20.0)
    assert c == pytest.approx(343.42)
    assert ec.ultrasonic_distance_m(2 * 2.0 / c, 20.0) == pytest.approx(2.0)


def test_temperature_compensation_matters():
    t_echo = 2 * 2.0 / ec.speed_of_sound_air(40.0)           # true distance 2 m at 40 degC
    wrong = ec.ultrasonic_distance_m(t_echo, 20.0)            # assuming 20 degC
    assert wrong < 2.0 and (2.0 - wrong) > 0.05               # > 5 cm error without compensation


def test_tank_geometry():
    assert ec.tank_area_m2(3.0) * 4.0 == pytest.approx(28.2743, abs=1e-3)
    assert ec.level_percent(2.0, 4.0) == 50.0
    assert ec.level_percent(5.0, 4.0) == 100.0 and ec.level_percent(-1, 4.0) == 0.0


def test_three_phase_power_triangle():
    p, q, s = ec.three_phase_power(415, 62.9, 0.88)
    assert s == pytest.approx(45.21, abs=0.01)
    assert p == pytest.approx(39.79, abs=0.01)
    assert p ** 2 + q ** 2 == pytest.approx(s ** 2)


def test_line_current_inverse():
    i = ec.line_current_from_power(39.787, 415, 0.88)
    assert i == pytest.approx(62.9, abs=0.01)


def test_current_unbalance():
    assert ec.current_unbalance_pct(100, 100, 100) == 0.0
    # average = 90 A, largest deviation = |70-90| = 20 A  ->  20/90 = 22.22 %
    assert ec.current_unbalance_pct(100, 100, 70) == pytest.approx(22.222, abs=1e-3)


def test_motor_rated_point_close_to_nameplate():
    op = ec.motor_operating_point(1.0, 415, 37.0)
    assert op["i_a"] == pytest.approx(63.0, rel=0.01)
    low_v = ec.motor_operating_point(1.0, 415 * 0.87, 37.0)
    assert low_v["i_a"] > op["i_a"] * 1.12                    # constant power: current rises as V falls


def test_thermal_time_to_trip():
    t = ec.thermal_time_to_trip_s(1.3, 0.53, 60.0)
    assert t == pytest.approx(52.94, abs=0.01)
    assert math.isinf(ec.thermal_time_to_trip_s(1.05, 0.5, 60.0))   # 105 % never trips
    assert ec.thermal_time_to_trip_s(1.5, 1.3, 60.0) == 0.0


def test_pump_power():
    assert ec.pump_hydraulic_kw(30, 30) == pytest.approx(25.0)
    assert ec.pump_shaft_kw(30, 30, 0.75) == pytest.approx(33.333, abs=1e-3)
