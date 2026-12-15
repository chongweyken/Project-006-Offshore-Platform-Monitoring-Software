"""PLC-style pump control logic (Stage 3).

The controller is written as a SCAN: every call to scan() reads all inputs, evaluates the
logic in a fixed order and writes the outputs - exactly how a PLC works.  Each section is
tagged with the equivalent ladder-logic rung so the software can be compared with PLC code.

SIMULATION ONLY. This is ordinary software, NOT a certified safety function (SIL-rated
emergency shutdown must be implemented in a safety PLC / SIS).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PumpInputs:
    auto_mode: bool = True        # selector switch: True = AUTO, False = MANUAL
    start_pb: bool = False        # momentary START push-button (normally open)
    stop_pb: bool = False         # momentary STOP push-button (pressed = True)
    level_pct: float = 50.0       # level transmitter value (%)
    estop_healthy: bool = True    # E-stop loop is a normally-CLOSED circuit: True = healthy
    overload_tripped: bool = False  # motor overload relay auxiliary contact (True = tripped)
    run_feedback: bool = False    # motor running feedback (contactor aux / current switch)
    fault_reset_pb: bool = False  # momentary RESET push-button


@dataclass
class PumpOutputs:
    run_cmd: bool = False
    fault: bool = False
    fault_text: str = ""
    state: str = "STOPPED"
    mode: str = "AUTO"


class PumpController:
    """Duty = "DRAIN": pump STARTS at a HIGH level and STOPS at a LOW level (separator transfer pump).
    Duty = "FILL" : pump STARTS at a LOW level and STOPS at a HIGH level (tank fill pump, Stage 2).
    """

    def __init__(self, duty: str = "DRAIN", start_pct: float = 70.0, stop_pct: float = 30.0,
                 interlock_pct: float = 10.0, interlock_reset_pct: float = 15.0,
                 feedback_timeout_s: float = 8.0):
        if duty not in ("DRAIN", "FILL"):
            raise ValueError("duty must be 'DRAIN' or 'FILL'")
        if duty == "DRAIN" and not (interlock_pct < interlock_reset_pct < stop_pct < start_pct):
            raise ValueError("DRAIN needs interlock < interlock_reset < stop < start")
        if duty == "FILL" and not (start_pct < stop_pct < interlock_reset_pct < interlock_pct):
            raise ValueError("FILL needs start < stop < interlock_reset < interlock")
        self.duty, self.start_pct, self.stop_pct = duty, start_pct, stop_pct
        self.interlock_pct, self.interlock_reset_pct = interlock_pct, interlock_reset_pct
        self.feedback_timeout_s = feedback_timeout_s
        # internal memory bits (like PLC marker/latch bits)
        self.demand = False
        self.run_cmd = False
        self.level_interlock = False
        self.fault_latched = False
        self.estop_latched = False
        self.fault_reason = ""
        self._fb_timer = 0.0
        self._prev_auto = True

    def scan(self, inp: PumpInputs, dt: float = 1.0) -> PumpOutputs:
        # --- RUNG 1: mode change clears the demand latch (bumpless: pump stops, no surprise start)
        if inp.auto_mode != self._prev_auto:
            self.demand = False
        self._prev_auto = inp.auto_mode

        # --- RUNG 1b: E-stop latch - after an E-stop the operator must press RESET (no automatic restart)
        if not inp.estop_healthy:
            self.estop_latched = True
        elif self.estop_latched and inp.fault_reset_pb:
            self.estop_latched = False

        # --- RUNG 2: level interlock (dry-run protection for DRAIN, overflow protection for FILL)
        if self.duty == "DRAIN":
            if inp.level_pct <= self.interlock_pct:
                self.level_interlock = True
            elif inp.level_pct >= self.interlock_reset_pct:
                self.level_interlock = False
        else:
            if inp.level_pct >= self.interlock_pct:
                self.level_interlock = True
            elif inp.level_pct <= self.interlock_reset_pct:
                self.level_interlock = False

        # --- RUNG 3: fail-to-start detection (run commanded but no running feedback)
        if self.run_cmd and not inp.run_feedback:
            self._fb_timer += dt
        else:
            self._fb_timer = 0.0
        fail_to_start = self._fb_timer >= self.feedback_timeout_s

        # --- RUNG 4: fault latch (set by overload or fail-to-start, cleared by RESET when cause gone)
        if inp.overload_tripped and not self.fault_latched:
            self.fault_latched, self.fault_reason = True, "MOTOR OVERLOAD"
        if fail_to_start and not self.fault_latched:
            self.fault_latched, self.fault_reason = True, "FAIL TO START"
        if self.fault_latched and inp.fault_reset_pb and not inp.overload_tripped and not fail_to_start:
            self.fault_latched, self.fault_reason, self._fb_timer = False, "", 0.0

        # --- RUNG 5: start / stop demand with seal-in (reset-dominant latch)
        if inp.auto_mode:
            if self.duty == "DRAIN":
                set_cond = inp.level_pct >= self.start_pct
                reset_cond = inp.level_pct <= self.stop_pct
            else:
                set_cond = inp.level_pct <= self.start_pct
                reset_cond = inp.level_pct >= self.stop_pct
        else:
            set_cond, reset_cond = inp.start_pb, inp.stop_pb
        self.demand = (set_cond or self.demand) and not reset_cond

        # --- RUNG 6: output permissives (E-stop, fault, level interlock)
        permissive = not self.estop_latched and not self.fault_latched and not self.level_interlock
        if self.estop_latched:
            self.demand = False                   # an E-stop forces a deliberate restart
        self.run_cmd = self.demand and permissive

        # --- status text for the operator
        if self.estop_latched:
            state = "E-STOP"
        elif self.fault_latched:
            state = "FAULT"
        elif self.run_cmd:
            state = "RUNNING"
        elif self.level_interlock:
            state = "LEVEL INTERLOCK"
        else:
            state = "STOPPED"
        return PumpOutputs(run_cmd=self.run_cmd, fault=self.fault_latched, fault_text=self.fault_reason,
                           state=state, mode="AUTO" if inp.auto_mode else "MANUAL")
