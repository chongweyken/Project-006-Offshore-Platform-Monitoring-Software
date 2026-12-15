# Project 006 - Offshore Platform Monitoring Software

> **EDUCATIONAL SIMULATION.** Every value in this repository is simulated. The software is **not**
> suitable for real offshore plant operation and none of its logic is a certified safety function.

A personal engineering project that simulates, calculates and monitors selected offshore oil & gas
platform systems: pipeline pressure, separator level and temperature, export flow, pump control,
motor electrical monitoring, gas detection, alarm management and historical logging.
The modules are coupled (pump -> flow -> level, flow -> pressure -> motor load -> current, pressure ->
gas leak rate -> ESD) rather than producing unrelated random numbers.

## Contents

| Stage | Description | Software | File |
|---|---|---|---|
| 1 | Pipeline pressure monitoring, 4-20 mA scaling, alarms | MATLAB | `MATLAB/Project_001_Pipeline_Monitoring.m` |
| 2 | Ultrasonic tank level, volume, warnings, fill-pump control | MATLAB | `MATLAB/Project_002_Tank_Level_Monitoring.m` |
| 3 | PLC-style pump control (manual/auto/overload/E-stop) | Python (+ CODESYS ST) | `Python/pump_control.py`, `PLC/Pump_Control.st` |
| 4 | Three-phase motor monitoring and thermal overload | MATLAB | `MATLAB/Project_004_Motor_Monitoring.m` |
| 5 | Mini SCADA (browser dashboard) | Python + Streamlit | `Python/scada_dashboard.py` (Stage 5 view) |
| 6 | Integrated platform simulator | Python + Streamlit | `Python/simulator.py`, `alarms.py`, `historian.py`, `scada_dashboard.py` |

## Quick start

```bash
git clone https://github.com/<your-username>/Project-006-Offshore-Platform-Monitoring-Software.git
cd Project-006-Offshore-Platform-Monitoring-Software
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cd Python
python -m pytest tests -q            # run the automated tests
python pump_control_demo.py          # Stage 3 scan-by-scan trace
python run_headless.py demo          # 60-minute scenario -> ../Data and ../Screenshots
streamlit run scada_dashboard.py     # opens the dashboard in your browser
```

MATLAB scripts: open a file in MATLAB and press **Run**. Each script prints a verification table,
saves a graph to `Screenshots/` and a CSV to `Data/`.

## Repository layout

```
MATLAB/          Stage 1, 2, 4 scripts
Python/          simulator, alarms, historian, pump control, dashboard, tests
PLC/             Structured Text version of the pump logic (not compiled/tested)
Documentation/   architecture, instrument register, calculations, test records, run logs
Screenshots/     graphs produced by the programmes (add your own browser screenshots here)
Data/            CSV output produced by the programmes
```

## Documentation
See `Documentation/` : `System_Architecture.md`, `Instrument_Register.md`,
`Engineering_Calculations.md`, `Testing_Records.md`.

## Limitations
Simplified process models (single vertical vessel, steady pump/system curve intersection, first-order
lags), teaching time constants (motor thermal time constant shortened), no real I/O, no industrial
protocols (Modbus/OPC UA are discussed in the documentation but not implemented), no certified safety logic.

## Development notes
*(Write here, honestly, how you built the project - for example which parts you wrote yourself, which parts
were generated with AI assistance, and what you changed and tested yourself.)*
