"""Run a scripted scenario without any GUI and save historian data + a trend figure.

Usage:   python run_headless.py normal      (30 min, no faults)
         python run_headless.py demo        (60 min, nine injected faults)
Outputs: ../Data/<scenario>_samples.csv, <scenario>_events.csv, <scenario>_historian.db,
         ../Screenshots/Scenario_<scenario>_trends.png   (figure from the simulator data)
"""
from __future__ import annotations

import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from historian import Historian
from simulator import Platform

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "Data")
PICS = os.path.join(HERE, "..", "Screenshots")

SCENARIOS = {
    "normal": {"duration_s": 1800, "script": []},
    "demo": {"duration_s": 3800, "script": [
        (600, "fault", "inflow_surge", True), (850, "fault", "inflow_surge", False),
        (1300, "fault", "hot_feed", True), (1750, "fault", "hot_feed", False),
        (1900, "fault", "supply_sag", True), (2000, "fault", "supply_sag", False),
        (2250, "fault", "pipeline_blockage", True), (2450, "fault", "pipeline_blockage", False),
        (2470, "reset_esd", None, None), (2471, "press", "reset", None),
        (2700, "fault", "pt101_wire_break", True), (2760, "fault", "pt101_wire_break", False),
        (2900, "fault", "gas_leak", True), (3100, "fault", "gas_leak", False),
        (3160, "reset_esd", None, None), (3161, "press", "reset", None),
        (3250, "fault", "pump_jam", True), (3470, "fault", "pump_jam", False),
        (3500, "press", "reset", None),
    ]},
}


def run(name: str, ack_delay_s: float = 20.0, data_dir: str = DATA, pics_dir: str = PICS, make_plot: bool = True):
    sc = SCENARIOS[name]
    plat = Platform()
    hist_path = os.path.join(data_dir, f"{name}_historian.db")
    if os.path.exists(hist_path):
        os.remove(hist_path)
    hist = Historian(hist_path)
    script = sorted(sc["script"], key=lambda r: r[0])
    pending_ack = []                       # (time_to_ack)
    windows = []                           # (fault, t_on, t_off) for plotting
    open_w = {}
    esd_reset_log = []
    for _ in range(int(sc["duration_s"] / plat.cfg.dt)):
        while script and script[0][0] <= plat.t:
            _, action, arg, val = script.pop(0)
            if action == "fault":
                plat.set_fault(arg, val)
                if val:
                    open_w[arg] = plat.t
                else:
                    windows.append((arg, open_w.pop(arg), plat.t))
            elif action == "reset_esd":
                esd_reset_log.append((plat.t, plat.reset_esd()))
            elif action == "press":
                plat.press(arg)
        if pending_ack and pending_ack[0] <= plat.t:      # operator acknowledges alarms
            pending_ack.pop(0)
            hist.log_events(plat.acknowledge_all())
        snap = plat.step()
        hist.log_samples(snap["t"], {k: v for k, v in snap.items() if not k.startswith("_")})
        if snap["_events"]:
            hist.log_events(snap["_events"])
            if any(e["event"] == "ACTIVATED" for e in snap["_events"]):
                pending_ack.append(plat.t + ack_delay_s)
    for arg, t0 in open_w.items():
        windows.append((arg, t0, plat.t))
    hist.export_csv(os.path.join(data_dir, f"{name}_samples.csv"), os.path.join(data_dir, f"{name}_events.csv"))
    if make_plot:
        trend_figure(hist, windows, os.path.join(pics_dir, f"Scenario_{name}_trends.png"), name)
    return plat, hist, windows, esd_reset_log


def trend_figure(hist: Historian, windows, path: str, title: str) -> None:
    def ser(tag):
        rows = hist.query(tag)
        return [r[0] for r in rows], [float("nan") if r[1] is None else r[1] for r in rows]
    panels = [("PT-101  Pipeline pressure (bar g)", ["PT-101"], [(90, "HH", "r"), (80, "H", "m"), (40, "L", "c"), (30, "LL", "k")]),
              ("LT-101  Separator level (%)", ["LT-101"], [(90, "HH", "r"), (80, "H", "m"), (30, "stop", "g"), (70, "start", "g")]),
              ("FT-101  Export flow (m3/h)  and  pump run", ["FT-101"], []),
              ("TT-101  Separator temperature (degC)", ["TT-101"], [(95, "HH", "r"), (85, "H", "m")]),
              ("Motor M-301  current (A)  and thermal level x50", ["MOT_I_AVG", "MOT_THETA"], [(69.3, "I high", "m")]),
              ("GT-101  Gas (%LEL)  /  ESD state x20", ["GT-101", "ESD_ACTIVE"], [(40, "HH", "r"), (20, "H", "m")])]
    fig, axes = plt.subplots(len(panels), 1, figsize=(11, 13), sharex=True)
    for ax, (ttl, tags, lims) in zip(axes, panels):
        for tag in tags:
            t, v = ser(tag)
            if tag == "MOT_THETA":
                v = [x * 50 for x in v]
            if tag == "ESD_ACTIVE":
                v = [x * 20 for x in v]
            ax.plot(t, v, lw=1.1, label=tag)
        if "FT-101" in tags:
            t, v = ser("PUMP_RUN")
            ax.plot(t, [x * 30 for x in v], lw=0.8, color="gray", ls=":", label="pump run x30")
        for y, lab, col in lims:
            ax.axhline(y, color=col, ls="--", lw=0.7)
            ax.text(t[-1], y, f" {lab}", color=col, fontsize=7, va="center")
        for fname, a, b in windows:
            ax.axvspan(a, b, color="orange", alpha=0.10)
        ax.set_title(ttl, fontsize=9, loc="left")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, loc="upper left")
    for fname, a, b in windows:
        axes[0].text(a, axes[0].get_ylim()[1], fname, rotation=90, fontsize=6, va="top", ha="left", color="darkorange")
    axes[-1].set_xlabel("Time (s)  -  orange bands = injected faults")
    fig.suptitle(f"Project 006 simulator - scenario '{title}' (SIMULATED DATA)", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=100)
    plt.close(fig)


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if name not in SCENARIOS:
        sys.exit(f"Unknown scenario '{name}'. Choose from: {', '.join(SCENARIOS)}")
    plat, hist, windows, esd = run(name)
    print(f"Scenario '{name}' finished at t = {plat.t:.0f} s")
    print("Historian rows:", hist.count())
    print("Alarm KPI:", plat.alarms.kpi())
    print("\nAlarm / event log (oldest first):")
    for e in reversed(hist.events(limit=10 ** 6)):
        val = "" if e["value"] is None else f"{e['value']:.1f}"
        print(f"  t={e['t']:7.0f} s  {e['alarm_id']:<11} {e['event']:<17} {e['priority']:<9} value={val}")
    if esd:
        print("\nESD reset attempts (time, accepted):", esd)
    print("Total export volume:", round(plat.flow_total_m3, 2), "m3")
    hist.close()
