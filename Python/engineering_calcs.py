"""Engineering calculations used across Project 006 (pure functions, no state).

All values are for an EDUCATIONAL SIMULATION. Units are given in every docstring.
"""
from __future__ import annotations

import math

import numpy as np

# ---- constants -------------------------------------------------------------
I_MIN_MA = 4.0          # mA at lower range value
I_MAX_MA = 20.0         # mA at upper range value
NAMUR_LOW_MA = 3.8      # below this = transmitter / wiring failure (NAMUR NE43)
NAMUR_HIGH_MA = 20.5    # above this = transmitter / wiring failure (NAMUR NE43)

# Motor performance table (typical 37 kW, 4-pole induction motor) - simulation data
MOTOR_LOAD_PTS = [0.25, 0.50, 0.75, 1.00, 1.25]
MOTOR_EFF_PTS = [0.880, 0.925, 0.935, 0.930, 0.920]
MOTOR_PF_PTS = [0.620, 0.800, 0.860, 0.880, 0.890]


# ---- 4-20 mA instrumentation ----------------------------------------------
def to_current_ma(value: float, lo: float, hi: float) -> float:
    """Scale an engineering value to a 4-20 mA signal.  I = 4 + 16*(x-lo)/(hi-lo)."""
    if hi <= lo:
        raise ValueError("hi must be greater than lo")
    return I_MIN_MA + (I_MAX_MA - I_MIN_MA) * (value - lo) / (hi - lo)


def from_current_ma(i_ma: float, lo: float, hi: float) -> float:
    """Convert a 4-20 mA signal back to engineering units.  x = lo + (I-4)/16*(hi-lo)."""
    if hi <= lo:
        raise ValueError("hi must be greater than lo")
    return lo + (i_ma - I_MIN_MA) / (I_MAX_MA - I_MIN_MA) * (hi - lo)


def loop_fault(i_ma: float) -> bool:
    """True when the loop current is outside the NAMUR NE43 valid window (3.8-20.5 mA)."""
    return i_ma < NAMUR_LOW_MA or i_ma > NAMUR_HIGH_MA


def flow_from_dp_current(i_ma: float, q_max: float, cutoff_frac: float = 0.05) -> float:
    """Flow from a differential-pressure transmitter signal with square-root extraction.

    The transmitter output is linear in DP, and DP is proportional to flow squared,
    so  Q = Qmax * sqrt((I-4)/16).  Flows below `cutoff_frac` of Qmax are forced to 0
    (low-flow cut-off) because the square root amplifies noise near zero.
    """
    frac_dp = max((i_ma - I_MIN_MA) / (I_MAX_MA - I_MIN_MA), 0.0)
    frac_q = math.sqrt(frac_dp)
    return 0.0 if frac_q < cutoff_frac else q_max * frac_q


def dp_current_from_flow(q: float, q_max: float) -> float:
    """Inverse of flow_from_dp_current:  I = 4 + 16*(Q/Qmax)^2."""
    return I_MIN_MA + (I_MAX_MA - I_MIN_MA) * (q / q_max) ** 2


# ---- ultrasonic level ------------------------------------------------------
def speed_of_sound_air(temp_c: float) -> float:
    """Speed of sound in air (m/s):  c = 331.3 + 0.606*T[degC]."""
    return 331.3 + 0.606 * temp_c


def ultrasonic_distance_m(echo_time_s: float, temp_c: float) -> float:
    """Sensor-to-surface distance (m) from round-trip echo time:  d = c*t/2."""
    return speed_of_sound_air(temp_c) * echo_time_s / 2.0


def tank_area_m2(diameter_m: float) -> float:
    """Cross-sectional area of a vertical cylindrical tank (m^2)."""
    return math.pi * (diameter_m / 2.0) ** 2


def level_percent(level_m: float, max_level_m: float) -> float:
    """Percentage level, clamped to 0..100 %."""
    return min(max(level_m / max_level_m * 100.0, 0.0), 100.0)


# ---- three-phase electrical -------------------------------------------------
def three_phase_power(v_ll: float, i_line: float, pf: float) -> tuple[float, float, float]:
    """Return (P kW, Q kvar, S kVA) for a balanced three-phase load.

    S = sqrt(3)*V_LL*I_L ;  P = S*pf ;  Q = sqrt(S^2 - P^2)
    """
    s_kva = math.sqrt(3.0) * v_ll * i_line / 1000.0
    p_kw = s_kva * pf
    q_kvar = math.sqrt(max(s_kva ** 2 - p_kw ** 2, 0.0))
    return p_kw, q_kvar, s_kva


def line_current_from_power(p_kw: float, v_ll: float, pf: float) -> float:
    """I_L = P / (sqrt(3)*V_LL*pf)   (A, with P in kW)."""
    return p_kw * 1000.0 / (math.sqrt(3.0) * v_ll * pf)


def current_unbalance_pct(ia: float, ib: float, ic: float) -> float:
    """Current unbalance (%) = max deviation from the average / average * 100."""
    avg = (ia + ib + ic) / 3.0
    if avg <= 0:
        return 0.0
    return max(abs(ia - avg), abs(ib - avg), abs(ic - avg)) / avg * 100.0


def motor_operating_point(load_frac: float, v_ll: float, rated_kw: float = 37.0) -> dict:
    """Steady-state motor electrical input for a shaft load fraction (0..1.25).

    Efficiency and power factor are interpolated from the motor table. Electrical input
    power is Pin = Pshaft/eta and the line current follows from Pin = sqrt(3)*V*I*pf
    (constant-power load: current rises when voltage falls).
    """
    ld = min(max(load_frac, 0.0), 1.25)
    eta = float(np.interp(ld, MOTOR_LOAD_PTS, MOTOR_EFF_PTS))
    pf = float(np.interp(ld, MOTOR_LOAD_PTS, MOTOR_PF_PTS))
    p_in_kw = load_frac * rated_kw / eta
    i_a = line_current_from_power(p_in_kw, v_ll, pf)
    return {"eta": eta, "pf": pf, "p_in_kw": p_in_kw, "i_a": i_a}


def thermal_time_to_trip_s(x_pu: float, theta0: float, tau_s: float, theta_trip: float = 1.21) -> float:
    """Time (s) for the first-order thermal model to reach the trip level.

    d(theta)/dt = (x^2 - theta)/tau  ->  t = tau*ln((x^2 - theta0)/(x^2 - theta_trip)).
    Returns math.inf if x^2 <= theta_trip (the motor never trips at that current).
    """
    x2 = x_pu ** 2
    if x2 <= theta_trip:
        return math.inf
    if theta0 >= theta_trip:
        return 0.0
    return tau_s * math.log((x2 - theta0) / (x2 - theta_trip))


# ---- pump hydraulics --------------------------------------------------------
def pump_hydraulic_kw(q_m3h: float, dp_bar: float) -> float:
    """Hydraulic power (kW) = Q[m3/h] * dP[bar] / 36.   (Q*dP/36 comes from 1 bar = 1e5 Pa)."""
    return q_m3h * dp_bar / 36.0


def pump_shaft_kw(q_m3h: float, dp_bar: float, pump_eff: float) -> float:
    """Shaft power (kW) = hydraulic power / pump efficiency."""
    return pump_hydraulic_kw(q_m3h, dp_bar) / pump_eff
