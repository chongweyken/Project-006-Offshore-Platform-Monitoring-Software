# Engineering Calculations

| Topic | Formula | Example |
|---|---|---|
| 4-20 mA scaling | I = 4 + 16 (x - LRV)/(URV - LRV) | 50 bar on 0-100 bar -> 12.000 mA |
| mA to value | x = LRV + (I - 4)/16 (URV - LRV) | 16 mA -> 75 bar |
| NAMUR NE43 fault | valid window 3.8-20.5 mA | 0 mA = wire break |
| ADC resolution | LSB = 24 mA / (2^12 - 1) | 0.00586 mA = 0.0366 bar on 0-100 bar |
| Flow from DP | Q = Qmax sqrt((I - 4)/16) | 5 mA on 0-40 m3/h -> 10 m3/h |
| Speed of sound | c = 331.3 + 0.606 T | 20 degC -> 343.42 m/s |
| Ultrasonic distance | d = c t / 2 | t = 11.6475 ms at 20 degC -> 2.000 m |
| Tank area / volume | A = pi D^2/4 ; V = A h | D 3.0 m, h 4.0 m -> 28.274 m3 |
| Mass balance | dV/dt = Qin - Qout | |
| Apparent power | S = sqrt(3) V_LL I_L | 415 V, 62.9 A -> 45.21 kVA |
| Active / reactive power | P = S pf ; Q = sqrt(S^2 - P^2) | pf 0.88 -> 39.79 kW, 21.47 kvar |
| Motor current from shaft power | I = (P_shaft/eta) / (sqrt(3) V pf) | 37 kW, eta 0.93, pf 0.88 -> 62.9 A |
| Current unbalance | max(abs(Ii - Iavg))/Iavg x 100 | 100/100/70 A -> 22.2 % |
| Thermal model | d theta/dt = (x^2 - theta)/tau ; t_trip = tau ln((x^2 - theta0)/(x^2 - 1.21)) | x 1.3, theta0 0.53, tau 60 s -> 52.9 s |
| Pump hydraulic power | P_h[kW] = Q[m3/h] dP[bar]/36 | 30 m3/h, 30 bar -> 25 kW |
| Pump + system curve | pump dP = dP0 (1 - (Q/Qm)^2); system P = Pst + k Q^2 -> Q^2 = (dP0 - (Pst - Psuc))/(dP0/Qm^2 + k) | Q = 24 m3/h, P = 60 bar |
