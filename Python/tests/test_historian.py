import csv

from historian import Historian


def test_log_and_query():
    h = Historian()
    for t in range(5):
        h.log_samples(float(t), {"PT-101": 60.0 + t, "_ignored": 1, "TXT": "abc"})
    assert h.tags() == ["PT-101"]
    assert h.query("PT-101", 1, 3) == [(1.0, 61.0), (2.0, 62.0), (3.0, 63.0)]
    assert h.count() == {"samples": 5, "events": 0}


def test_nan_and_none_are_handled():
    h = Historian()
    h.log_samples(0.0, {"A": float("nan"), "B": None, "C": 1.5})
    assert h.query("A") == [(0.0, None)] and h.query("B") == [] and h.query("C") == [(0.0, 1.5)]


def test_events_newest_first():
    h = Historian()
    h.log_events([{"t": 1.0, "alarm_id": "A", "tag": "T", "event": "ACTIVATED", "priority": "HIGH", "value": 5.0, "message": "m"},
                  {"t": 2.0, "alarm_id": "A", "tag": "T", "event": "CLEARED", "priority": "HIGH", "value": None, "message": "m"}])
    ev = h.events()
    assert [e["event"] for e in ev] == ["CLEARED", "ACTIVATED"] and h.count()["events"] == 2


def test_export_csv(tmp_path):
    h = Historian()
    h.log_samples(0.0, {"A": 1.0, "B": 2.0}); h.log_samples(1.0, {"A": 3.0})
    h.log_events([{"t": 1.0, "alarm_id": "X", "tag": "A", "event": "ACTIVATED", "priority": "LOW", "value": 3.0, "message": "m"}])
    s, e = tmp_path / "s.csv", tmp_path / "e.csv"
    h.export_csv(str(s), str(e))
    rows = list(csv.reader(open(s)))
    assert rows[0] == ["t_s", "A", "B"] and rows[1] == ["0.0", "1.0000", "2.0000"] and rows[2][2] == ""
    assert len(list(csv.reader(open(e)))) == 2


def test_persistence_on_disk(tmp_path):
    p = str(tmp_path / "h.db")
    h = Historian(p); h.log_samples(0.0, {"A": 1.0}); h.close()
    assert Historian(p).count()["samples"] == 1


def test_clear():
    h = Historian(); h.log_samples(0.0, {"A": 1.0}); h.clear()
    assert h.count() == {"samples": 0, "events": 0}
