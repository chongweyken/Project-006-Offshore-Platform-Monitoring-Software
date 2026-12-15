import pytest

from simulator import FAULTS, Platform, PlatformConfig


def run(p, seconds):
    snap = None
    for _ in range(int(seconds / p.cfg.dt)):
        snap = p.step()
    return snap


def test_deterministic_with_same_seed():
    a, b = Platform(PlatformConfig(seed=5)), Platform(PlatformConfig(seed=5))
    assert run(a, 300)["PT-101"] == run(b, 300)["PT-101"]


def test_normal_operation_has_no_alarms_and_pump_cycles():
    p = Platform()
    starts, prev = 0, 0.0
    for _ in range(1800):
        s = p.step()
        starts += s["PUMP_RUN"] > prev
        prev = s["PUMP_RUN"]
    assert p.alarms.kpi()["total_activations"] == 0
    assert starts >= 1


def test_liquid_mass_balance():
    p = Platform()
    v0, net = p.volume, 0.0
    for _ in range(1200):
        p.step()
        net += (p.q_in - p.q_out) / 3600.0
    assert p.volume - v0 == pytest.approx(net, abs=1e-9)


def test_pump_run_creates_flow_and_pressure_and_current():
    p = Platform()
    idle = run(p, 5)
    assert idle["FT-101"] == 0.0 and idle["PT-101"] == pytest.approx(45.0, abs=1.0) and idle["MOT_I_AVG"] == 0.0
    run(p, 400)                                                         # level reaches 70 %, pump starts
    s = run(p, 60)
    assert s["PUMP_RUN"] == 1.0
    assert s["FT-101"] == pytest.approx(24.0, abs=1.0)                  # flow follows pump/system curve
    assert s["PT-101"] == pytest.approx(60.0, abs=1.5)
    assert 50 < s["MOT_I_AVG"] < 62                                      # load-dependent running current


def test_pump_flow_lowers_separator_level():
    p = Platform()
    run(p, 400)                                                         # pump now running
    l0 = p.volume
    run(p, 120)
    assert p.q_out > p.q_in and p.volume < l0


def test_inflow_surge_raises_level_alarm():
    p = Platform()
    p.set_fault("inflow_surge", True)
    run(p, 500)
    assert p.alarms.is_active("LT-101-H") or p.alarms.is_active("LT-101-HH")


def test_blockage_trips_esd_and_stops_pump():
    p = Platform()
    run(p, 400)
    p.set_fault("pipeline_blockage", True)
    run(p, 120)
    assert p.esd_active and p.alarms.is_active("ESD-1")
    assert p.motor.running is False and p.snapshot["PUMP_RUN"] == 0.0
    assert p.alarms.activation_count["PT-101-HH"] >= 1


def test_esd_reset_only_when_cleared():
    p = Platform()
    run(p, 400)
    p.set_fault("pipeline_blockage", True)
    for _ in range(120):
        p.step()
        if p.esd_active:
            break
    assert p.esd_active
    assert p.reset_esd() is False                                       # pressure still near trip level: refused
    run(p, 30)                                                          # pump stopped, pressure has collapsed
    assert p.reset_esd() is True and not p.esd_active


def test_gas_leak_raises_gas_and_trips_esd():
    p = Platform()
    run(p, 400)
    p.set_fault("gas_leak", True)
    run(p, 200)
    assert p.alarms.activation_count["GT-101-H"] >= 1
    assert p.alarms.activation_count["GT-101-HH"] >= 1 and p.esd_active


def test_supply_sag_reduces_voltage_and_raises_current():
    p = Platform()
    base = run(p, 450)
    i0, v0 = base["MOT_I_AVG"], base["MOT_V_LL"]
    p.set_fault("supply_sag", True)
    s = run(p, 30)
    assert s["MOT_V_LL"] < 0.9 * v0 and s["MOT_I_AVG"] > 1.1 * i0 and s["MOT_FREQ"] < 49.5
    assert p.alarms.is_active("M-301-VL") and p.alarms.is_active("M-301-FL")


def test_pump_jam_causes_thermal_trip_and_fault_latch():
    p = Platform()
    run(p, 400)
    p.set_fault("pump_jam", True)
    run(p, 120)
    assert p.motor.tripped and p.pump.fault_latched
    assert p.alarms.is_active("M-301-TRIP") and p.alarms.is_active("P-301-FLT")
    p.set_fault("pump_jam", False)
    p.press("reset"); p.step()
    assert p.motor.tripped and p.pump.fault_latched                      # too hot: reset refused
    run(p, 250)
    p.press("reset"); p.step()
    assert not p.motor.tripped and not p.pump.fault_latched


def test_wire_break_gives_bad_signal_not_zero_pressure():
    p = Platform()
    p.set_fault("pt101_wire_break", True)
    s = run(p, 10)
    assert s["PT-101"] is None and s["PT-101_mA"] == 0.0 and p.alarms.is_active("PT-101-BAD")


def test_manual_mode_does_not_follow_level():
    p = Platform()
    p.auto_mode = False
    run(p, 600)
    assert p.snapshot["PUMP_RUN"] == 0.0                                 # level reached 70 % but MANUAL: no start
    p.press("start"); s = run(p, 10)
    assert s["PUMP_RUN"] == 1.0


def test_fault_registry_and_errors():
    assert len(FAULTS) == 9
    with pytest.raises(KeyError):
        Platform().set_fault("nonsense", True)
    with pytest.raises(KeyError):
        Platform().press("nonsense")
