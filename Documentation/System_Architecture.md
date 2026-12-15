# System Architecture (simulation)

```
 FIELD (simulated)            I/O (simulated)        CONTROL               SUPERVISION
 ------------------           ----------------       -----------------     -------------------------
 Separator V-101  --LT-101--> 4-20 mA + 12-bit ADC   PumpController        AlarmManager (ISA-18.2 style)
 Export line      --PT-101--> 4-20 mA + 12-bit ADC   (PLC scan, 6 rungs)   Historian (SQLite)
 Flow element     --FT-101--> DP 4-20 mA, sqrt       ESD logic (latched)   Streamlit dashboard
 Gas detector     --GT-101--> 4-20 mA                                      (Stage 5 / Stage 6 views)
 Temperature      --TT-101--> 4-20 mA
 Motor M-301      -- multifunction meter (digital, simulated Modbus-like values)
```

## Cause-and-effect chain
1. Wellstream inflow fills separator V-101 (mass balance `dV/dt = Qin - Qout`).
2. Level transmitter -> level controller starts the pump at 70 % and stops it at 30 % (DRAIN duty).
3. Running motor accelerates the pump; flow is the intersection of the pump curve and the system curve.
4. Flow sets pipeline pressure (`P = Pstatic + k*Q^2`); pressure sets pump differential pressure and shaft load.
5. Shaft load sets motor current (`P = sqrt(3) V I pf`); current drives the thermal model; trip -> overload contact -> pump fault latch.
6. Pressure sets the gas-leak source rate; gas HH or pressure HH latches the simulated ESD, which opens the E-stop loop of the pump.

## Software modules
| Module | Responsibility |
|---|---|
| `engineering_calcs.py` | Pure functions: scaling, ultrasonic, tank, three-phase, thermal, pump power |
| `simulator.py` | Process, transmitters, motor model, ESD, wiring of everything together |
| `pump_control.py` | PLC-style scan logic (Stage 3) |
| `alarms.py` | Alarm definitions, deadband, on-delay, acknowledgement, life cycle |
| `historian.py` | SQLite storage of samples and events, CSV export |
| `scada_dashboard.py` | Streamlit user interface |
| `run_headless.py` | Scripted scenarios without a GUI |

## Real-world SCADA architecture (for interviews)
Field instruments (4-20 mA / HART, Foundation Fieldbus, PROFIBUS) -> marshalling cabinets with isolators/barriers
(Ex i in hazardous areas) -> PLC / RTU I/O cards -> control network (Modbus TCP, PROFINET, OPC UA) -> SCADA servers and
operator HMIs -> historian and business network through a firewall/DMZ. The ESD / fire & gas systems run on separate
safety-rated (SIL) logic solvers, independent of the basic process control system. This project's ESD is only a software concept.
