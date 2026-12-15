import pytest

from pump_control import PumpController, PumpInputs


def scan(c, **kw):
    return c.scan(PumpInputs(**kw), 1.0)


def test_auto_drain_start_hold_stop():
    c = PumpController("DRAIN", 70, 30)
    assert not scan(c, level_pct=69.9).run_cmd
    assert scan(c, level_pct=70.0, run_feedback=False).run_cmd          # starts at high level
    assert scan(c, level_pct=50.0, run_feedback=True).run_cmd           # holds between setpoints
    assert not scan(c, level_pct=30.0, run_feedback=True).run_cmd       # stops at low level
    assert not scan(c, level_pct=50.0).run_cmd                          # stays stopped (hysteresis)


def test_auto_fill_duty_is_inverse():
    c = PumpController("FILL", 30, 80, interlock_pct=92, interlock_reset_pct=88)
    assert scan(c, level_pct=30.0).run_cmd                              # starts at LOW level
    assert scan(c, level_pct=60.0, run_feedback=True).run_cmd
    assert not scan(c, level_pct=80.0, run_feedback=True).run_cmd       # stops at HIGH level


def test_manual_start_stop_with_seal_in():
    c = PumpController()
    o = scan(c, auto_mode=False, level_pct=50, start_pb=True)
    assert o.run_cmd and o.mode == "MANUAL"
    assert scan(c, auto_mode=False, level_pct=50, start_pb=False, run_feedback=True).run_cmd   # sealed in
    assert not scan(c, auto_mode=False, level_pct=50, stop_pb=True, run_feedback=True).run_cmd
    assert not scan(c, auto_mode=False, level_pct=50).run_cmd


def test_stop_dominates_start():
    c = PumpController()
    assert not scan(c, auto_mode=False, start_pb=True, stop_pb=True).run_cmd


def test_mode_change_clears_demand():
    c = PumpController()
    scan(c, auto_mode=True, level_pct=75)
    o = scan(c, auto_mode=False, level_pct=75)                          # switch to MANUAL
    assert not o.run_cmd


def test_estop_stops_and_requires_new_start():
    c = PumpController()
    assert scan(c, level_pct=75).run_cmd
    o = scan(c, level_pct=75, estop_healthy=False)
    assert not o.run_cmd and o.state == "E-STOP"
    assert scan(c, level_pct=50, estop_healthy=True).run_cmd is False   # demand was cleared; level not high enough


def test_estop_latches_until_reset_even_if_level_is_high():
    c = PumpController()
    scan(c, level_pct=75)
    scan(c, level_pct=75, estop_healthy=False)
    o = scan(c, level_pct=75, estop_healthy=True)                       # loop restored, level still high
    assert not o.run_cmd and o.state == "E-STOP"                        # no automatic restart
    assert not scan(c, level_pct=75, estop_healthy=False, fault_reset_pb=True).run_cmd   # reset ignored while pressed
    assert scan(c, level_pct=75, estop_healthy=True, fault_reset_pb=True).run_cmd        # reset accepted -> AUTO restarts


def test_overload_latches_until_reset():
    c = PumpController()
    scan(c, level_pct=75, run_feedback=True)
    o = scan(c, level_pct=75, run_feedback=True, overload_tripped=True)
    assert o.fault and o.fault_text == "MOTOR OVERLOAD" and not o.run_cmd
    o = scan(c, level_pct=75, overload_tripped=False)                   # cause gone but still latched
    assert o.fault and not o.run_cmd
    o = scan(c, level_pct=75, overload_tripped=True, fault_reset_pb=True)  # reset ignored while tripped
    assert o.fault
    o = scan(c, level_pct=75, overload_tripped=False, fault_reset_pb=True)
    assert not o.fault and o.run_cmd                                     # level still high -> restarts


def test_fail_to_start_after_timeout():
    c = PumpController(feedback_timeout_s=3)
    scan(c, level_pct=75, run_feedback=False)                           # command issued
    for _ in range(2):
        assert not scan(c, level_pct=75, run_feedback=False).fault
    o = scan(c, level_pct=75, run_feedback=False)
    assert o.fault and o.fault_text == "FAIL TO START" and not o.run_cmd


def test_drain_dry_run_interlock_with_hysteresis():
    c = PumpController("DRAIN", 70, 30, interlock_pct=10, interlock_reset_pct=15)
    scan(c, auto_mode=False, level_pct=50, start_pb=True)
    o = scan(c, auto_mode=False, level_pct=9.0, run_feedback=True)
    assert not o.run_cmd and o.state == "LEVEL INTERLOCK"
    assert not scan(c, auto_mode=False, level_pct=12.0).run_cmd         # still inside reset hysteresis
    assert scan(c, auto_mode=False, level_pct=16.0, start_pb=True).run_cmd


@pytest.mark.parametrize("kwargs", [dict(duty="X"), dict(duty="DRAIN", start_pct=20, stop_pct=30)])
def test_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        PumpController(**kwargs)
