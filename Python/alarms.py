"""Alarm management inspired by ISA-18.2 / EEMUA 191 ideas (simplified, educational).

Features: HIGH / LOW / DIGITAL alarms, deadband, on-delay, priority, acknowledgement,
suppression (e.g. start-up inhibit) and a four-state life cycle:
NORMAL -> ACTIVE-UNACK -> ACTIVE-ACK -> NORMAL   (or ACTIVE-UNACK -> RTN-UNACK -> NORMAL).
This is NOT a certified alarm system.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class AlarmState(str, Enum):
    NORMAL = "NORMAL"
    ACTIVE_UNACK = "ACTIVE-UNACK"
    ACTIVE_ACK = "ACTIVE-ACK"
    RTN_UNACK = "RTN-UNACK"


@dataclass(frozen=True)
class AlarmDef:
    alarm_id: str            # e.g. "PT-101-HH"
    tag: str                 # key in the values dict
    kind: str                # "HIGH", "LOW" or "DIGITAL"
    limit: float = 0.0       # engineering-unit setpoint (ignored for DIGITAL)
    priority: str = "MEDIUM"  # LOW, MEDIUM, HIGH, CRITICAL
    deadband: float = 0.0    # engineering units; prevents chattering
    on_delay_s: float = 0.0  # condition must persist this long before activation
    description: str = ""
    unit: str = ""

    def __post_init__(self):
        if self.kind not in ("HIGH", "LOW", "DIGITAL"):
            raise ValueError(f"Unknown alarm kind: {self.kind}")
        if self.priority not in ("LOW", "MEDIUM", "HIGH", "CRITICAL"):
            raise ValueError(f"Unknown priority: {self.priority}")


def _is_bad(value) -> bool:
    return value is None or (isinstance(value, float) and math.isnan(value))


class AlarmManager:
    def __init__(self, definitions):
        self.defs = {d.alarm_id: d for d in definitions}
        if len(self.defs) != len(list(definitions)):
            raise ValueError("Duplicate alarm_id in definitions")
        self.state = {a: AlarmState.NORMAL for a in self.defs}
        self._timer = {a: None for a in self.defs}   # None = condition not currently timing
        self._since = {a: None for a in self.defs}
        self._last_value = {a: None for a in self.defs}
        self.activation_count = {a: 0 for a in self.defs}
        self._last_t = None

    # ---- helpers
    def is_active(self, alarm_id: str) -> bool:
        return self.state[alarm_id] in (AlarmState.ACTIVE_UNACK, AlarmState.ACTIVE_ACK)

    def _condition(self, d: AlarmDef, value, active: bool):
        if _is_bad(value):
            return None                      # unknown: hold the present state
        if d.kind == "DIGITAL":
            return bool(value)
        if d.kind == "HIGH":
            return value >= d.limit or (active and value > d.limit - d.deadband)
        return value <= d.limit or (active and value < d.limit + d.deadband)   # LOW

    def _event(self, t, d, event, value):
        return {"t": t, "alarm_id": d.alarm_id, "tag": d.tag, "event": event,
                "priority": d.priority, "value": None if _is_bad(value) else value,
                "message": d.description}

    # ---- main scan
    def evaluate(self, t: float, values: dict, suppressed=()) -> list:
        dt = 0.0 if self._last_t is None else max(t - self._last_t, 0.0)
        self._last_t = t
        events = []
        for aid, d in self.defs.items():
            value = values.get(d.tag)
            active = self.is_active(aid)
            cond = self._condition(d, value, active)
            if cond is None:
                continue
            if aid in suppressed:
                cond = False
            if value is not None and not _is_bad(value):
                self._last_value[aid] = value
            if cond:
                if not active:
                    # timing starts at 0 on the first scan where the condition is true
                    self._timer[aid] = 0.0 if self._timer[aid] is None else self._timer[aid] + dt
                    if self._timer[aid] >= d.on_delay_s:
                        self.state[aid] = AlarmState.ACTIVE_UNACK
                        self._since[aid] = t
                        self.activation_count[aid] += 1
                        events.append(self._event(t, d, "ACTIVATED", value))
            else:
                self._timer[aid] = None
                if active:
                    if self.state[aid] == AlarmState.ACTIVE_ACK:
                        self.state[aid] = AlarmState.NORMAL
                        events.append(self._event(t, d, "CLEARED", value))
                    else:
                        self.state[aid] = AlarmState.RTN_UNACK
                        events.append(self._event(t, d, "RETURN-TO-NORMAL", value))
                    self._since[aid] = None
        return events

    def acknowledge(self, t: float, alarm_id: str | None = None) -> list:
        events = []
        for aid in ([alarm_id] if alarm_id else list(self.defs)):
            d = self.defs[aid]
            if self.state[aid] == AlarmState.ACTIVE_UNACK:
                self.state[aid] = AlarmState.ACTIVE_ACK
                events.append(self._event(t, d, "ACKNOWLEDGED", self._last_value[aid]))
            elif self.state[aid] == AlarmState.RTN_UNACK:
                self.state[aid] = AlarmState.NORMAL
                events.append(self._event(t, d, "ACKNOWLEDGED", self._last_value[aid]))
        return events

    # ---- reporting
    def active_alarms(self) -> list:
        order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        rows = []
        for aid, d in self.defs.items():
            if self.state[aid] != AlarmState.NORMAL:
                rows.append({"alarm_id": aid, "tag": d.tag, "state": self.state[aid].value,
                             "priority": d.priority, "since": self._since[aid],
                             "value": self._last_value[aid], "unit": d.unit,
                             "description": d.description})
        return sorted(rows, key=lambda r: (order[r["priority"]], r["alarm_id"]))

    def kpi(self) -> dict:
        active = [a for a in self.defs if self.is_active(a)]
        unack = [a for a in self.defs if self.state[a] in (AlarmState.ACTIVE_UNACK, AlarmState.RTN_UNACK)]
        return {"active": len(active), "unacknowledged": len(unack),
                "total_activations": sum(self.activation_count.values())}
