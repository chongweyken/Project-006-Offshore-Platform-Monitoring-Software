"""Coupled offshore-platform process simulator (Stages 5 and 6).

SIMULATION ONLY - not suitable for real plant operation.

Cause-and-effect chain (no unrelated random numbers):
    wellstream inflow --> separator level --> level controller --> pump motor contactor
    pump motor --> pump speed --> export flow --> pipeline pressure --> pump load
    pump load --> motor current --> thermal model --> overload trip --> pump controller
    pipeline pressure --> gas-leak source term --> gas detector
    gas HIGH-HIGH or pressure HIGH-HIGH --> simulated ESD --> pump stopped
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import engineering_calcs as ec
from alarms import AlarmDef, AlarmManager
from pump_control import PumpController, PumpInputs

FAULTS = {
    "inflow_surge": "Slug of liquid arrives from the wells (+30 m3/h inflow)",
    "pipeline_blockage": "Export valve partly closed (line resistance x8)",
    "pipeline_leak": "Pipeline leak: pressure lost (-18 bar)",
    "gas_leak": "Flange leak near the separator: gas source proportional to pressure",
    "pump_jam": "Mechanical jam / worn pump: extra shaft load (+35 %)",
    "supply_sag": "Platform generator sag: voltage -13 %, frequency 49.0 Hz",
    "phase_unbalance": "Loose connection: phase C current -30 %",
    "hot_feed": "Hot wellstream: separator feed temperature +27 degC",
    "pt101_wire_break": "PT-101 loop wire break (0 mA)",
}


@dataclass
class PlatformConfig:
    dt: float = 1.0
    # separator V-101
    sep_volume_m3: float = 4.0
    inflow_base_m3h: float = 18.0
    sep_temp_base_c: float = 70.0
    sep_temp_tau_s: float = 120.0
    # pump P-301 and export line (system curve  P = P_static + k*Q^2 ; pump curve  dP = dP0*(1-(Q/Qm)^2))
    p_suction_bar: float = 25.0
    p_static_bar: float = 45.0
    pump_dp0_bar: float = 97.0
    pump_qmax_m3h: float = 30.0
    line_k: float = 15.0 / 576.0        # bar/(m3/h)^2 -> 60 bar at 24 m3/h
    pump_eff: float = 0.72
    pump_speed_tau_s: float = 3.0
    pressure_tau_s: float = 4.0
    # motor M-301
    motor_rated_kw: float = 37.0
    motor_v_nom: float = 415.0
    motor_f_nom: float = 50.0
    motor_flc_a: float = 63.0
    start_mult: float = 6.0
    t_acc_s: float = 2.0
    tau_heat_s: float = 60.0
    tau_cool_s: float = 180.0
    theta_trip: float = 1.21
    theta_restart: float = 0.45
    start_inhibit_s: float = 10.0
    # gas
    gas_vent_tau_s: float = 40.0
    gas_leak_source_pct_lel: float = 45.0
    # ESD trip points (simulated)
    esd_pressure_bar: float = 90.0
    esd_gas_pct_lel: float = 40.0
    seed: int = 1


class Transmitter:
    """4-20 mA transmitter + loop + 12-bit analogue input.  Returns (mA, engineering value or None)."""

    def __init__(self, tag, lo, hi, noise_ma=0.008, sqrt_extraction=False, adc_bits=12, adc_range_ma=24.0):
        self.tag, self.lo, self.hi, self.noise_ma = tag, lo, hi, noise_ma
        self.sqrt_extraction, self.adc_bits, self.adc_range_ma = sqrt_extraction, adc_bits, adc_range_ma
        self.wire_break = False

    def measure(self, true_value: float, rng: random.Random):
        if self.sqrt_extraction:
            i_ma = ec.dp_current_from_flow(max(true_value, 0.0), self.hi)
        else:
            i_ma = ec.to_current_ma(true_value, self.lo, self.hi)
        i_ma = min(max(i_ma + rng.gauss(0.0, self.noise_ma), ec.NAMUR_LOW_MA), ec.NAMUR_HIGH_MA)
        if self.wire_break:
            i_ma = 0.0
        counts = round(i_ma / self.adc_range_ma * (2 ** self.adc_bits - 1))
        i_ma = counts * self.adc_range_ma / (2 ** self.adc_bits - 1)
        if ec.loop_fault(i_ma):
            return i_ma, None
        if self.sqrt_extraction:
            return i_ma, ec.flow_from_dp_current(i_ma, self.hi)
        return i_ma, ec.from_current_ma(i_ma, self.lo, self.hi)


class MotorModel:
    """Three-phase induction motor electrical model with starting transient and thermal overload relay."""

    def __init__(self, cfg: PlatformConfig):
        self.cfg = cfg
        self.running = False
        self.tripped = False
        self.t_since_start = 0.0
        self.theta = 0.0
        self.last = {"i_a": 0.0, "i_b": 0.0, "i_c": 0.0, "i_avg": 0.0, "pf": 0.0,
                     "p_kw": 0.0, "q_kvar": 0.0, "s_kva": 0.0, "unbal_pct": 0.0}

    def reset_overload(self) -> bool:
        """Manual reset of the overload relay; only accepted after the motor has cooled down."""
        if self.tripped and self.theta < self.cfg.theta_restart:
            self.tripped = False
            return True
        return False

    def step(self, run_cmd: bool, load_frac: float, v_ll: float, phase_c_factor: float,
             rng: random.Random, dt: float) -> dict:
        c = self.cfg
        if run_cmd and not self.tripped and not self.running:
            self.running, self.t_since_start = True, 0.0          # contactor closes: start
        if (not run_cmd) and self.running:
            self.running = False                                  # contactor opens: stop
        if self.running:
            self.t_since_start += dt
            op = ec.motor_operating_point(load_frac, v_ll, c.motor_rated_kw)
            w = math.exp(-(self.t_since_start - dt / 2) / c.t_acc_s)  # start transient, mid-step value
            i_line = w * c.start_mult * c.motor_flc_a + (1 - w) * op["i_a"]
            pf = w * 0.30 + (1 - w) * op["pf"]
            ia, ib, ic = (i_line * (1 + rng.gauss(0, 0.004)), i_line * (1 + rng.gauss(0, 0.004)),
                          i_line * (1 + rng.gauss(0, 0.004)) * phase_c_factor)
        else:
            ia = ib = ic = pf = 0.0
        i_avg = (ia + ib + ic) / 3.0
        p_kw, q_kvar, s_kva = ec.three_phase_power(v_ll, i_avg, pf)
        x = i_avg / c.motor_flc_a
        if self.running:
            self.theta += (x * x - self.theta) / c.tau_heat_s * dt
        else:
            self.theta -= self.theta / c.tau_cool_s * dt
        if self.running and self.theta >= c.theta_trip and self.t_since_start > c.start_inhibit_s:
            self.running, self.tripped = False, True              # overload relay opens the contactor
        self.last = {"i_a": ia, "i_b": ib, "i_c": ic, "i_avg": i_avg, "pf": pf, "p_kw": p_kw,
                     "q_kvar": q_kvar, "s_kva": s_kva, "unbal_pct": ec.current_unbalance_pct(ia, ib, ic)}
        return self.last


def default_alarm_definitions(cfg: PlatformConfig) -> list:
    flc = cfg.motor_flc_a
    return [
        AlarmDef("PT-101-HH", "PT-101", "HIGH", 90, "CRITICAL", 1.0, 0, "Export pipeline pressure HIGH-HIGH", "bar g"),
        AlarmDef("PT-101-H", "PT-101", "HIGH", 80, "HIGH", 1.0, 2, "Export pipeline pressure HIGH", "bar g"),
        AlarmDef("PT-101-L", "PT-101", "LOW", 40, "MEDIUM", 1.0, 2, "Export pipeline pressure LOW", "bar g"),
        AlarmDef("PT-101-LL", "PT-101", "LOW", 30, "HIGH", 1.0, 2, "Export pipeline pressure LOW-LOW (possible leak)", "bar g"),
        AlarmDef("PT-101-BAD", "PT101_BAD", "DIGITAL", 0, "HIGH", 0, 0, "PT-101 signal fault (loop outside 3.8-20.5 mA)", ""),
        AlarmDef("TT-101-HH", "TT-101", "HIGH", 95, "HIGH", 1.0, 5, "Separator temperature HIGH-HIGH", "degC"),
        AlarmDef("TT-101-H", "TT-101", "HIGH", 85, "MEDIUM", 1.0, 5, "Separator temperature HIGH", "degC"),
        AlarmDef("TT-101-L", "TT-101", "LOW", 55, "LOW", 1.0, 5, "Separator temperature LOW", "degC"),
        AlarmDef("LT-101-HH", "LT-101", "HIGH", 90, "CRITICAL", 1.0, 2, "Separator liquid level HIGH-HIGH", "%"),
        AlarmDef("LT-101-H", "LT-101", "HIGH", 80, "HIGH", 1.0, 2, "Separator liquid level HIGH", "%"),
        AlarmDef("LT-101-L", "LT-101", "LOW", 20, "MEDIUM", 1.0, 2, "Separator liquid level LOW", "%"),
        AlarmDef("LT-101-LL", "LT-101", "LOW", 10, "HIGH", 1.0, 2, "Separator liquid level LOW-LOW", "%"),
        AlarmDef("FT-101-H", "FT-101", "HIGH", 35, "LOW", 1.0, 3, "Export flow HIGH", "m3/h"),
        AlarmDef("GT-101-HH", "GT-101", "HIGH", 40, "CRITICAL", 2.0, 0, "Gas detector HIGH-HIGH (ESD level)", "%LEL"),
        AlarmDef("GT-101-H", "GT-101", "HIGH", 20, "HIGH", 2.0, 0, "Gas detector HIGH", "%LEL"),
        AlarmDef("M-301-IH", "MOT_I_ALM", "HIGH", 1.10 * flc, "MEDIUM", 2.0, 5, "Motor current HIGH (>110 % FLC)", "A"),
        AlarmDef("M-301-VL", "MOT_V_LL", "LOW", 0.90 * cfg.motor_v_nom, "MEDIUM", 5.0, 3, "Supply voltage LOW (<90 %)", "V"),
        AlarmDef("M-301-FL", "MOT_FREQ", "LOW", 49.5, "MEDIUM", 0.1, 3, "Supply frequency LOW", "Hz"),
        AlarmDef("M-301-UB", "MOT_UNBAL_ALM", "HIGH", 10.0, "MEDIUM", 1.0, 5, "Motor current unbalance HIGH (>10 %)", "%"),
        AlarmDef("M-301-TRIP", "MOT_TRIPPED", "DIGITAL", 0, "HIGH", 0, 0, "Motor thermal overload TRIPPED", ""),
        AlarmDef("P-301-FLT", "PUMP_FAULT", "DIGITAL", 0, "HIGH", 0, 0, "Pump controller fault latched", ""),
        AlarmDef("ESD-1", "ESD_ACTIVE", "DIGITAL", 0, "CRITICAL", 0, 0, "Simulated ESD ACTIVE (pump tripped)", ""),
    ]


class Platform:
    """The whole simulated platform. Call step() once per simulated dt seconds."""

    def __init__(self, cfg: PlatformConfig | None = None):
        self.cfg = cfg or PlatformConfig()
        c = self.cfg
        self.rng = random.Random(c.seed)
        self.t = 0.0
        # process state
        self.volume = 0.5 * c.sep_volume_m3
        self.temp_c = c.sep_temp_base_c
        self.pressure = c.p_static_bar
        self.pump_speed = 0.0
        self.q_out = 0.0
        self.q_in = c.inflow_base_m3h
        self.gas_c = 0.0
        self.flow_total_m3 = 0.0
        self.faults = {k: False for k in FAULTS}
        # equipment
        self.motor = MotorModel(c)
        self.pump = PumpController("DRAIN", 70.0, 30.0, 10.0, 15.0)
        self.alarms = AlarmManager(default_alarm_definitions(c))
        self.tx = {"PT-101": Transmitter("PT-101", 0, 100), "TT-101": Transmitter("TT-101", 0, 150),
                   "LT-101": Transmitter("LT-101", 0, 100), "FT-101": Transmitter("FT-101", 0, 40, sqrt_extraction=True),
                   "GT-101": Transmitter("GT-101", 0, 100)}
        # operator interface
        self.auto_mode = True
        self.estop_button = False
        self.esd_active = False
        self._pb = {"start": False, "stop": False, "reset": False}
        self._last = {"LT-101": 100.0 * self.volume / c.sep_volume_m3}
        self._load = 0.0
        self.snapshot = {}

    # ---- operator actions ----------------------------------------------------------------
    def set_fault(self, name: str, active: bool) -> None:
        if name not in FAULTS:
            raise KeyError(name)
        self.faults[name] = bool(active)
        if name == "pt101_wire_break":
            self.tx["PT-101"].wire_break = bool(active)

    def press(self, button: str) -> None:
        if button not in self._pb:
            raise KeyError(button)
        self._pb[button] = True

    def acknowledge_all(self) -> list:
        return self.alarms.acknowledge(self.t)

    def reset_esd(self) -> bool:
        """Reset the ESD only if its trip conditions have cleared (conservative, like a real reset)."""
        snap = self.snapshot
        p, g = snap.get("PT-101"), snap.get("GT-101")
        if p is not None and p < self.cfg.esd_pressure_bar - 5 and (g is not None and g < self.cfg.esd_gas_pct_lel - 5):
            self.esd_active = False
            return True
        return False

    # ---- one simulation step -------------------------------------------------------------
    def step(self) -> dict:
        c, dt, rng = self.cfg, self.cfg.dt, self.rng
        f = self.faults

        # 1. PLC scan: uses LAST scan's measurements, like a real PLC reading its input cards
        pb = {k: self._pb[k] for k in self._pb}
        self._pb = {k: False for k in self._pb}
        level_meas = self._last.get("LT-101")
        run_fb = self.motor.running and self.motor.last["i_avg"] > 0.2 * c.motor_flc_a
        if pb["reset"]:
            self.motor.reset_overload()       # local reset at the overload relay (only if cooled down)
        pump_out = self.pump.scan(PumpInputs(
            auto_mode=self.auto_mode, start_pb=pb["start"], stop_pb=pb["stop"],
            level_pct=level_meas if level_meas is not None else 50.0,
            estop_healthy=not (self.esd_active or self.estop_button),
            overload_tripped=self.motor.tripped, run_feedback=run_fb, fault_reset_pb=pb["reset"]), dt)

        # 2. supply conditions and motor electrical model
        v_ll = c.motor_v_nom * (0.87 if f["supply_sag"] else 1.0) * (1 + rng.gauss(0, 0.001))
        freq = (49.0 if f["supply_sag"] else c.motor_f_nom) + rng.gauss(0, 0.01)
        shaft_kw = 0.0
        if self.q_out > 0:
            shaft_kw = ec.pump_shaft_kw(self.q_out, max(self.pressure - c.p_suction_bar, 0.0), c.pump_eff)
        load = shaft_kw / c.motor_rated_kw + (0.35 if (f["pump_jam"] and self.motor.running) else 0.0)
        mot = self.motor.step(pump_out.run_cmd, load, v_ll, 0.70 if f["phase_unbalance"] else 1.0, rng, dt)

        # 3. pump speed -> flow (intersection of pump curve and system curve)
        target = 1.0 if self.motor.running else 0.0
        self.pump_speed += (target - self.pump_speed) / c.pump_speed_tau_s * dt
        k_line = c.line_k * (8.0 if f["pipeline_blockage"] else 1.0)
        dp_head = c.pump_dp0_bar * self.pump_speed ** 2 - (c.p_static_bar - c.p_suction_bar)
        self.q_out = math.sqrt(dp_head / (c.pump_dp0_bar / c.pump_qmax_m3h ** 2 + k_line)) if dp_head > 0 else 0.0
        self.flow_total_m3 += self.q_out * dt / 3600.0

        # 4. pipeline pressure follows the system curve with a lag
        p_target = c.p_static_bar + k_line * self.q_out ** 2 - (18.0 if f["pipeline_leak"] else 0.0)
        if f["gas_leak"]:
            p_target -= 2.0
        self.pressure += (p_target - self.pressure) / c.pressure_tau_s * dt

        # 5. separator liquid inventory (mass balance) and temperature
        self.q_in = (c.inflow_base_m3h + 1.5 * math.sin(2 * math.pi * self.t / 600.0) + rng.gauss(0, 0.3)
                     + (30.0 if f["inflow_surge"] else 0.0))
        self.volume = min(max(self.volume + (self.q_in - self.q_out) * dt / 3600.0, 0.0), c.sep_volume_m3)
        t_target = c.sep_temp_base_c + 0.25 * (self.q_in - c.inflow_base_m3h) + (27.0 if f["hot_feed"] else 0.0)
        self.temp_c += (t_target - self.temp_c) / c.sep_temp_tau_s * dt

        # 6. gas concentration near the separator (source proportional to pressure)
        source = c.gas_leak_source_pct_lel * (self.pressure / 60.0) if f["gas_leak"] else 0.0
        self.gas_c += (source - self.gas_c) / c.gas_vent_tau_s * dt
        gas_true = min(max(self.gas_c + 0.4 + rng.gauss(0, 0.15), 0.0), 100.0)

        # 7. instrument measurements (4-20 mA chain)
        truth = {"PT-101": self.pressure, "TT-101": self.temp_c,
                 "LT-101": 100.0 * self.volume / c.sep_volume_m3, "FT-101": self.q_out, "GT-101": gas_true}
        meas, ma = {}, {}
        for tag, tx in self.tx.items():
            ma[tag], meas[tag] = tx.measure(truth[tag], rng)
        self._last = meas

        # 8. simulated ESD logic (one-scan delay, latched)
        p_m, g_m = meas["PT-101"], meas["GT-101"]
        if (p_m is not None and p_m >= c.esd_pressure_bar) or (g_m is not None and g_m >= c.esd_gas_pct_lel):
            self.esd_active = True

        # 9. alarms
        values = {k: v for k, v in meas.items()}
        values.update({
            "PT101_BAD": meas["PT-101"] is None,
            "MOT_I_ALM": mot["i_avg"] if self.motor.running and self.motor.t_since_start > c.start_inhibit_s else 0.0,
            "MOT_V_LL": v_ll, "MOT_FREQ": freq,
            "MOT_UNBAL_ALM": mot["unbal_pct"] if self.motor.running and self.motor.t_since_start > c.start_inhibit_s else 0.0,
            "MOT_TRIPPED": self.motor.tripped, "PUMP_FAULT": pump_out.fault, "ESD_ACTIVE": self.esd_active})
        events = self.alarms.evaluate(self.t, values)

        self.t += dt
        self.snapshot = {
            "t": self.t, **{k: v for k, v in meas.items()},
            **{f"{k}_mA": v for k, v in ma.items()},
            "PUMP_RUN": float(self.motor.running), "PUMP_SPEED": self.pump_speed, "PUMP_CMD": float(pump_out.run_cmd),
            "INFLOW": self.q_in, "FLOW_TOTAL": self.flow_total_m3, "PUMP_LOAD": load,
            "MOT_V_LL": v_ll, "MOT_FREQ": freq, "MOT_I_AVG": mot["i_avg"], "MOT_IA": mot["i_a"], "MOT_IB": mot["i_b"],
            "MOT_IC": mot["i_c"], "MOT_PF": mot["pf"], "MOT_KW": mot["p_kw"], "MOT_KVAR": mot["q_kvar"],
            "MOT_KVA": mot["s_kva"], "MOT_THETA": self.motor.theta, "MOT_UNBAL": mot["unbal_pct"],
            "MOT_TRIPPED": float(self.motor.tripped), "ESD_ACTIVE": float(self.esd_active),
            "PUMP_FAULT": float(pump_out.fault),
            "_pump_state": pump_out.state, "_pump_mode": pump_out.mode, "_pump_fault_text": pump_out.fault_text,
            "_events": events, "_truth": truth,
        }
        return self.snapshot
