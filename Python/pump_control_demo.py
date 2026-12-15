"""Stage 3 demonstration: prints a scan-by-scan trace of the PLC-style pump logic.

Run:  python pump_control_demo.py
Each row is one PLC scan. Columns are the inputs the PLC reads and the outputs it writes.
"""
from pump_control import PumpController, PumpInputs


def trace(title, ctrl, steps):
    print(f"\n=== {title} ===")
    print(f"{'scan':>4} {'mode':<6} {'level%':>6} {'START':>5} {'STOP':>4} {'ESTOP_OK':>8} {'OVLD':>4} {'FB':>3} {'RESET':>5} | {'RUN_CMD':>7} {'STATE':<16} {'FAULT'}")
    for n, kw in enumerate(steps):
        inp = PumpInputs(**kw)
        out = ctrl.scan(inp, 1.0)
        print(f"{n:>4} {out.mode:<6} {inp.level_pct:>6.1f} {int(inp.start_pb):>5} {int(inp.stop_pb):>4} "
              f"{int(inp.estop_healthy):>8} {int(inp.overload_tripped):>4} {int(inp.run_feedback):>3} {int(inp.fault_reset_pb):>5} | "
              f"{int(out.run_cmd):>7} {out.state:<16} {out.fault_text}")


if __name__ == "__main__":
    A = dict(auto_mode=True)
    trace("A. AUTO mode, DRAIN duty (start 70 %, stop 30 %)", PumpController("DRAIN", 70, 30), [
        {**A, "level_pct": 50}, {**A, "level_pct": 69.9}, {**A, "level_pct": 70.0},
        {**A, "level_pct": 60, "run_feedback": True}, {**A, "level_pct": 40, "run_feedback": True},
        {**A, "level_pct": 30, "run_feedback": True}, {**A, "level_pct": 45}])
    M = dict(auto_mode=False, level_pct=50)
    trace("B. MANUAL mode: START / STOP push-buttons with seal-in", PumpController(), [
        {**M}, {**M, "start_pb": True}, {**M, "run_feedback": True}, {**M, "run_feedback": True, "stop_pb": True}, {**M}])
    trace("C. Motor overload trip, latch and reset", PumpController(), [
        {**A, "level_pct": 75}, {**A, "level_pct": 75, "run_feedback": True},
        {**A, "level_pct": 75, "run_feedback": True, "overload_tripped": True},
        {**A, "level_pct": 75}, {**A, "level_pct": 75, "overload_tripped": True, "fault_reset_pb": True},
        {**A, "level_pct": 75, "fault_reset_pb": True}, {**A, "level_pct": 75, "run_feedback": True}])
    trace("D. Emergency stop: loop opens, latches, needs RESET before restart", PumpController(), [
        {**A, "level_pct": 75}, {**A, "level_pct": 75, "run_feedback": True},
        {**A, "level_pct": 75, "run_feedback": True, "estop_healthy": False},
        {**A, "level_pct": 75}, {**A, "level_pct": 75, "fault_reset_pb": True}, {**A, "level_pct": 40}])
    trace("E. Fail-to-start: run commanded but no feedback for 3 scans", PumpController(feedback_timeout_s=3), [
        {**A, "level_pct": 75}, {**A, "level_pct": 75}, {**A, "level_pct": 75}, {**A, "level_pct": 75}])
    trace("F. Dry-run interlock (level <= 10 % inhibits the pump)", PumpController(), [
        {**M, "start_pb": True}, {**M, "level_pct": 9, "run_feedback": True}, {**M, "level_pct": 12},
        {**M, "level_pct": 16, "start_pb": True}])
