# Testing Records

"Developer run" = executed in the development sandbox on 15 Dec 2026 (Python 3.12.3, GNU Octave 8.4.0 - **Octave, not MATLAB**).
"Your run" columns are **blank on purpose**: fill them in after running the programmes yourself.
Raw logs are in `Documentation/Run_Logs/`.

| ID | Item | Command | Developer run | Your run (date / PASS-FAIL / notes) |
|---|---|---|---|---|
| S1 | Stage 1 MATLAB script (6 checks) | Run `Project_001_Pipeline_Monitoring.m` | 6/6 PASS (Octave) | |
| S2 | Stage 2 MATLAB script (7 checks) | Run `Project_002_Tank_Level_Monitoring.m` | 7/7 PASS (Octave) | |
| S4 | Stage 4 MATLAB script (10 checks) | Run `Project_004_Motor_Monitoring.m` | 10/10 PASS (Octave) | |
| P1 | Python unit + integration tests | `python -m pytest tests -q` | 64 passed | |
| P2 | Stage 3 scan traces A-F | `python pump_control_demo.py` | see run log | |
| P3 | Scenario `normal` (30 min) | `python run_headless.py normal` | 0 alarms | |
| P4 | Scenario `demo` (63 min) | `python run_headless.py demo` | 18 alarm activations, 2 ESD trips, 1 motor trip | |
| P5 | Dashboard in a real browser | `streamlit run scada_dashboard.py` | **NOT done by developer** (only headless AppTest) | |
| P6 | CODESYS Structured Text | import `PLC/Pump_Control.st` | **NOT compiled or tested** | |
