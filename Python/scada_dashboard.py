"""Project 006 - SCADA-style dashboard (Stage 5 mini SCADA and Stage 6 full platform).

Run with:   streamlit run scada_dashboard.py
Everything shown is SIMULATED. Not suitable for real plant operation.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import engineering_calcs as ec
from historian import Historian
from simulator import FAULTS, Platform

st.set_page_config(page_title="Project 006 - Offshore Platform Monitor (SIMULATION)", layout="wide")

STAGE5_FAULTS = ["inflow_surge", "pipeline_blockage", "pipeline_leak", "pump_jam", "hot_feed"]
WINDOW_S = 600


def new_session() -> None:
    st.session_state.plat = Platform()
    st.session_state.hist = Historian(":memory:")
    st.session_state.running = False
    st.session_state.log = []


if "plat" not in st.session_state:
    new_session()
plat: Platform = st.session_state.plat
hist: Historian = st.session_state.hist

# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.title("Operator panel")
    mode = st.radio("Software version", ["Stage 5 - Mini SCADA", "Stage 6 - Full platform"], index=1)
    full = mode.startswith("Stage 6")
    c1, c2 = st.columns(2)
    if c1.button("Run" if not st.session_state.running else "Pause", use_container_width=True):
        st.session_state.running = not st.session_state.running
        st.rerun()
    if c2.button("Reset sim", use_container_width=True):
        new_session()
        st.rerun()
    speed = st.slider("Simulated seconds per refresh", 1, 20, 5)

    st.subheader("Pump P-301")
    auto = st.toggle("AUTO mode", value=plat.auto_mode)
    plat.auto_mode = auto
    b1, b2, b3 = st.columns(3)
    if b1.button("START", disabled=auto):
        plat.press("start")
    if b2.button("STOP", disabled=auto):
        plat.press("stop")
    if b3.button("RESET"):
        plat.press("reset")
    plat.estop_button = st.toggle("Local E-STOP pressed", value=plat.estop_button)
    if full:
        e1, e2 = st.columns(2)
        if e1.button("ACK alarms"):
            hist.log_events(plat.acknowledge_all())
        if e2.button("Reset ESD"):
            if plat.reset_esd():
                plat.press("reset")            # operator also presses RESET so the pump may restart
                st.toast("ESD reset accepted - pump may restart")
            else:
                st.toast("ESD reset REFUSED - trip condition still present")
    elif st.button("ACK alarms"):
        hist.log_events(plat.acknowledge_all())

    st.subheader("Fault injection (simulated)")
    for name in (list(FAULTS) if full else STAGE5_FAULTS):
        plat.set_fault(name, st.checkbox(FAULTS[name], value=plat.faults[name], key=f"f_{name}"))
    st.caption("SIMULATION ONLY. Software logic shown here is not a certified safety system.")


# ---------------------------------------------------------------- helpers
def fmt(v, nd=1, unit=""):
    return "BAD" if v is None else f"{v:.{nd}f} {unit}".strip()


def history_df(tags, window=WINDOW_S) -> pd.DataFrame:
    t_now = plat.t
    frames = {}
    for tag in tags:
        rows = hist.query(tag, max(t_now - window, 0), t_now)
        if rows:
            frames[tag] = pd.Series({r[0]: r[1] for r in rows})
    return pd.DataFrame(frames)


@st.fragment(run_every=1.0 if st.session_state.running else None)
def live_view() -> None:
    if st.session_state.running:
        for _ in range(speed):
            snap = plat.step()
            hist.log_samples(snap["t"], {k: v for k, v in snap.items() if not k.startswith("_")})
            hist.log_events(snap["_events"])
    s = plat.snapshot
    if not s:
        st.info("Press **Run** in the sidebar to start the simulation.")
        return
    st.caption(f"Simulation time: {s['t']:.0f} s  |  historian rows: {hist.count()['samples']}  |  SIMULATED DATA")

    if plat.esd_active:
        st.error("SIMULATED ESD ACTIVE - export pump tripped. Clear the cause, then use 'Reset ESD'.")

    cols = st.columns(6 if full else 5)
    cols[0].metric("PT-101 Pressure", fmt(s["PT-101"], 1, "bar g"))
    cols[1].metric("LT-101 Level", fmt(s["LT-101"], 1, "%"))
    cols[2].metric("TT-101 Temperature", fmt(s["TT-101"], 1, "degC"))
    cols[3].metric("FT-101 Flow", fmt(s["FT-101"], 1, "m3/h"))
    cols[4].metric("M-301 Current", fmt(s["MOT_I_AVG"], 1, "A"))
    if full:
        cols[5].metric("GT-101 Gas", fmt(s["GT-101"], 1, "%LEL"))

    st.subheader("Equipment status")
    e1, e2, e3, e4 = st.columns(4)
    e1.write(f"**Pump P-301:** {s['_pump_state']}  ({s['_pump_mode']})")
    e2.write(f"**Motor M-301:** {'RUNNING' if s['PUMP_RUN'] else ('TRIPPED' if s['MOT_TRIPPED'] else 'STOPPED')}")
    e3.write(f"**Pump fault:** {s['_pump_fault_text'] or 'none'}")
    e4.write(f"**Thermal level:** {s['MOT_THETA']:.2f} pu (trip 1.21)")

    st.subheader("Active alarms")
    rows = plat.alarms.active_alarms()
    if rows:
        df = pd.DataFrame(rows)[["priority", "alarm_id", "state", "description", "value", "unit", "since"]]
        st.dataframe(df, use_container_width=True, hide_index=True)
    else:
        st.success("No active alarms")

    tabs = st.tabs(["Trends", "Motor electrical", "Alarm history", "Historian"] + (["Engineering calculations"] if full else []))
    with tabs[0]:
        left, right = st.columns(2)
        with left:
            st.caption("Pressure (bar g)"); st.line_chart(history_df(["PT-101"]))
            st.caption("Separator level (%)"); st.line_chart(history_df(["LT-101"]))
            st.caption("Temperature (degC)"); st.line_chart(history_df(["TT-101"]))
        with right:
            st.caption("Export flow (m3/h) and pump speed"); st.line_chart(history_df(["FT-101", "PUMP_SPEED"]))
            st.caption("Motor current (A)"); st.line_chart(history_df(["MOT_I_AVG"]))
            if full:
                st.caption("Gas (%LEL)"); st.line_chart(history_df(["GT-101"]))
    with tabs[1]:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Voltage L-L", fmt(s["MOT_V_LL"], 0, "V")); m2.metric("Frequency", fmt(s["MOT_FREQ"], 2, "Hz"))
        m3.metric("Power factor", fmt(s["MOT_PF"], 2)); m4.metric("Unbalance", fmt(s["MOT_UNBAL"], 1, "%"))
        p1, p2, p3 = st.columns(3)
        p1.metric("Active power P", fmt(s["MOT_KW"], 1, "kW")); p2.metric("Reactive power Q", fmt(s["MOT_KVAR"], 1, "kvar"))
        p3.metric("Apparent power S", fmt(s["MOT_KVA"], 1, "kVA"))
        st.line_chart(history_df(["MOT_IA", "MOT_IB", "MOT_IC"]))
        st.line_chart(history_df(["MOT_KW", "MOT_KVAR"]))
    with tabs[2]:
        ev = hist.events(100)
        st.dataframe(pd.DataFrame(ev) if ev else pd.DataFrame({"info": ["no events yet"]}), use_container_width=True, hide_index=True)
    with tabs[3]:
        st.write(hist.count())
        wide = history_df(hist.tags(), window=WINDOW_S)
        st.download_button("Download last 10 min (CSV)", wide.to_csv().encode(), "historian_last_10min.csv", "text/csv")
        st.dataframe(wide.tail(50), use_container_width=True)
    if full:
        with tabs[4]:
            st.markdown("**4-20 mA scaling**")
            a, b, c = st.columns(3)
            lo = a.number_input("Range low", value=0.0); hi = b.number_input("Range high", value=100.0)
            val = c.number_input("Value", value=50.0)
            st.write(f"Loop current = **{ec.to_current_ma(val, lo, hi):.3f} mA**" if hi > lo else "High must exceed low")
            st.markdown("**Three-phase power**")
            a, b, c = st.columns(3)
            v = a.number_input("V line-line", value=415.0); i = b.number_input("I line (A)", value=62.9)
            pf = c.number_input("Power factor", value=0.88, min_value=0.0, max_value=1.0)
            p, q, sa = ec.three_phase_power(v, i, pf)
            st.write(f"P = **{p:.2f} kW**, Q = **{q:.2f} kvar**, S = **{sa:.2f} kVA**")
            st.markdown("**Time to thermal trip**")
            a, b = st.columns(2)
            x = a.number_input("Current (x FLC)", value=1.3); th0 = b.number_input("Starting thermal level", value=0.5)
            tt = ec.thermal_time_to_trip_s(x, th0, plat.cfg.tau_heat_s)
            st.write("never trips" if tt == float("inf") else f"Trip after **{tt:.0f} s** (demo time constant {plat.cfg.tau_heat_s:.0f} s)")


st.title("Offshore Platform Monitoring - " + ("Full Platform (Stage 6)" if full else "Mini SCADA (Stage 5)"))
st.warning("EDUCATIONAL SIMULATION - all values are simulated. Not for real plant operation or safety use.")
live_view()
