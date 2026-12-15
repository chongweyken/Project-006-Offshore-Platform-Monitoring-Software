import pytest

from alarms import AlarmDef, AlarmManager, AlarmState


def mgr(**kw):
    return AlarmManager([AlarmDef("PT-H", "PT", "HIGH", 80, "HIGH", deadband=2, on_delay_s=kw.get("delay", 0)),
                         AlarmDef("PT-L", "PT", "LOW", 40, "MEDIUM", deadband=2),
                         AlarmDef("TRIP", "TRIP", "DIGITAL", priority="CRITICAL")])


def test_high_alarm_activates_at_setpoint():
    m = mgr()
    assert m.evaluate(0, {"PT": 79.9, "TRIP": False}) == []
    ev = m.evaluate(1, {"PT": 80.0, "TRIP": False})
    assert [e["event"] for e in ev] == ["ACTIVATED"] and m.state["PT-H"] == AlarmState.ACTIVE_UNACK


def test_deadband_prevents_chatter():
    m = mgr()
    m.evaluate(0, {"PT": 81, "TRIP": False})
    m.evaluate(1, {"PT": 79, "TRIP": False})          # inside deadband (78..80) -> still active
    assert m.is_active("PT-H")
    m.evaluate(2, {"PT": 77.9, "TRIP": False})        # below 78 -> returns to normal
    assert not m.is_active("PT-H")


def test_low_alarm_with_deadband():
    m = mgr()
    m.evaluate(0, {"PT": 39, "TRIP": False})
    assert m.is_active("PT-L")
    m.evaluate(1, {"PT": 41, "TRIP": False})
    assert m.is_active("PT-L")
    m.evaluate(2, {"PT": 42.1, "TRIP": False})
    assert not m.is_active("PT-L")


def test_on_delay():
    m = mgr(delay=3)
    for t in range(0, 3):
        m.evaluate(t, {"PT": 85, "TRIP": False})
        assert not m.is_active("PT-H")
    m.evaluate(3, {"PT": 85, "TRIP": False})
    assert m.is_active("PT-H")


def test_on_delay_resets_if_condition_clears():
    m = mgr(delay=3)
    m.evaluate(0, {"PT": 85, "TRIP": False}); m.evaluate(2, {"PT": 85, "TRIP": False})
    m.evaluate(3, {"PT": 70, "TRIP": False})
    m.evaluate(4, {"PT": 85, "TRIP": False}); m.evaluate(6, {"PT": 85, "TRIP": False})
    assert not m.is_active("PT-H")


def test_lifecycle_ack_then_clear():
    m = mgr()
    m.evaluate(0, {"PT": 85, "TRIP": False})
    assert [e["event"] for e in m.acknowledge(1, "PT-H")] == ["ACKNOWLEDGED"]
    assert m.state["PT-H"] == AlarmState.ACTIVE_ACK
    ev = m.evaluate(2, {"PT": 50, "TRIP": False})
    assert ev[0]["event"] == "CLEARED" and m.state["PT-H"] == AlarmState.NORMAL


def test_lifecycle_return_to_normal_unack():
    m = mgr()
    m.evaluate(0, {"PT": 85, "TRIP": False})
    ev = m.evaluate(1, {"PT": 50, "TRIP": False})
    assert ev[0]["event"] == "RETURN-TO-NORMAL" and m.state["PT-H"] == AlarmState.RTN_UNACK
    m.acknowledge(2)
    assert m.state["PT-H"] == AlarmState.NORMAL


def test_bad_signal_holds_state():
    m = mgr()
    m.evaluate(0, {"PT": 85, "TRIP": False})
    assert m.evaluate(1, {"PT": None, "TRIP": False}) == []
    assert m.evaluate(2, {"PT": float("nan"), "TRIP": False}) == []
    assert m.is_active("PT-H")


def test_digital_alarm_and_priority_sort():
    m = mgr()
    m.evaluate(0, {"PT": 85, "TRIP": True})
    rows = m.active_alarms()
    assert rows[0]["alarm_id"] == "TRIP" and rows[0]["priority"] == "CRITICAL"


def test_suppression_blocks_activation():
    m = mgr()
    m.evaluate(0, {"PT": 85, "TRIP": False}, suppressed={"PT-H"})
    assert not m.is_active("PT-H")


def test_kpi_and_counts():
    m = mgr()
    m.evaluate(0, {"PT": 85, "TRIP": False})
    k = m.kpi()
    assert k == {"active": 1, "unacknowledged": 1, "total_activations": 1}


def test_invalid_definitions():
    with pytest.raises(ValueError):
        AlarmDef("X", "T", "SIDEWAYS")
    with pytest.raises(ValueError):
        AlarmDef("X", "T", "HIGH", priority="URGENT")
    with pytest.raises(ValueError):
        AlarmManager([AlarmDef("A", "T", "HIGH", 1), AlarmDef("A", "T", "LOW", 0)])
