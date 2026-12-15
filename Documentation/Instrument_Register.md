# Instrument Register (all instruments simulated)

| Tag | Service | Type | Range | Signal | Alarms / trips |
|---|---|---|---|---|---|
| PT-101 | Export pipeline pressure | Pressure transmitter | 0-100 bar g | 4-20 mA | LL 30, L 40, H 80, HH 90 (HH -> ESD), signal-fault alarm |
| TT-101 | Separator temperature | Temperature transmitter | 0-150 degC | 4-20 mA | L 55, H 85, HH 95 |
| LT-101 | Separator liquid level | Level transmitter | 0-100 % | 4-20 mA | LL 10, L 20, H 80, HH 90; pump start 70 %, stop 30 %, dry-run interlock 10 % |
| FT-101 | Export flow | DP flow transmitter, square-root extraction | 0-40 m3/h | 4-20 mA (linear in DP) | H 35; low-flow cut-off 5 % |
| GT-101 | Gas near separator | Point gas detector | 0-100 %LEL | 4-20 mA | H 20, HH 40 (HH -> ESD) |
| M-301 | Export pump motor 37 kW, 415 V, 50 Hz, FLC 63 A | Multifunction meter + overload relay | - | digital (simulated) | I > 110 % FLC (5 s), V < 90 %, f < 49.5 Hz, unbalance > 10 %, thermal trip |
| LT-201 | Diesel day tank (MATLAB Stage 2) | Ultrasonic level transmitter | 0.5-4.5 m from sensor | echo time | LL 10, L 20, H 85, HH 92 %; fill pump start 30 %, stop 80 % |

Transmitter electrical model: signal = 4 + 16 x (value - LRV)/(URV - LRV) mA, noise 0.008 mA RMS, saturation 3.8-20.5 mA
(NAMUR NE43), 12-bit analogue input over 0-24 mA (1 LSB = 0.00586 mA, which is 0.0366 bar on a 0-100 bar span).
