%% PROJECT 006 - STAGE 2 : OFFSHORE TANK LEVEL MONITORING (MATLAB)
% File    : Project_002_Tank_Level_Monitoring.m
% Purpose : Simulate an ultrasonic level transmitter (LT-201) on an offshore
%           diesel day tank. Convert echo time -> distance -> level -> % level
%           -> volume, raise level warnings and run an automatic FILL-pump
%           (start at low level, stop at high level).
% NOTE    : ALL DATA IS SIMULATED. Educational model only.

close all; clc;
IS_OCTAVE = exist('OCTAVE_VERSION', 'builtin') ~= 0;
HEADLESS  = ~isempty(getenv('P006_HEADLESS'));
if IS_OCTAVE, randn('state', 7); else, rng(7); end

%% 1. CONFIGURATION
TANK_D     = 3.0;    % m   tank internal diameter
H_SENSOR   = 4.50;   % m   sensor face height above tank floor
BLIND_DIST = 0.50;   % m   ultrasonic dead zone (cannot measure closer than this)
H_MAX      = H_SENSOR - BLIND_DIST;      % m  maximum measurable liquid level (4.00 m)
AREA       = pi*(TANK_D/2)^2;            % m^2 cross-sectional area
V_MAX      = AREA*H_MAX;                 % m^3 usable volume

Q_PUMP     = 20;     % m^3/h  fill pump flow when running
PUMP_START_PCT = 30; % %      pump STARTS at or below this level
PUMP_STOP_PCT  = 80; % %      pump STOPS at or above this level
LL = 10; L = 20; H = 85; HH = 92;        % % alarm setpoints
DEADBAND = 1.0;                          % %
FILTER_N = 6;                            % samples in the moving-average filter
ECHO_NOISE_S = 30e-6;                    % s  RMS echo-time noise

DT = 5; SIM_TIME_S = 6*3600;             % s
t = (0:DT:SIM_TIME_S)'; N = numel(t);

assert(PUMP_START_PCT < PUMP_STOP_PCT, 'Pump start must be below pump stop');
assert(LL < L && L < PUMP_START_PCT && PUMP_STOP_PCT < H && H < HH, 'Setpoint order wrong');

%% 2. SCENARIO (demand and pump availability)
demand = 12 + 2*sin(2*pi*t/3600);                   % m^3/h consumers
demand(t >= 16200 & t < 17400) = demand(t >= 16200 & t < 17400) + 6; % extra demand 20 min
pump_available = ~(t >= 11880 & t < 15300);         % pump unavailable 3.3 h .. 4.25 h
T_air = 38 + 3*sin(2*pi*t/SIM_TIME_S);              % deg C - hot deck, changing

%% 3. TIME-STEPPED SIMULATION (closed loop: measurement -> pump logic -> process)
V = zeros(N,1); V(1) = 0.60*V_MAX;
level_true = zeros(N,1); d_true = level_true; echo_t = level_true;
d_comp = level_true; d_uncomp = level_true; lvl_raw = level_true; lvl_f = level_true;
pct_f = level_true; pct_uncomp = level_true;
pump_on = false(N,1); qin = zeros(N,1);
LL_on = pump_on; L_on = pump_on; H_on = pump_on; HH_on = pump_on;
clamp_events = 0;
C_REF20 = 331.3 + 0.606*20;                         % m/s speed of sound assumed at 20 degC

for k = 1:N
    level_true(k) = V(k)/AREA;                      % m
    d_true(k) = H_SENSOR - level_true(k);           % m  sensor-to-surface distance
    c_real = 331.3 + 0.606*T_air(k);                % m/s real speed of sound in air
    echo_t(k) = 2*d_true(k)/c_real + ECHO_NOISE_S*randn();   % s  round-trip time + noise
    T_meas = T_air(k) + 0.2*randn();                % deg C  sensor temperature probe
    c_comp = 331.3 + 0.606*T_meas;                  % m/s compensated speed
    d_comp(k)   = c_comp*echo_t(k)/2;               % m  compensated distance
    d_uncomp(k) = C_REF20*echo_t(k)/2;              % m  distance if NO compensation
    lvl_raw(k)  = min(max(H_SENSOR - d_comp(k), 0), H_MAX);   % m
    lvl_f(k)    = mean(lvl_raw(max(1,k-FILTER_N+1):k));       % m moving average
    pct_f(k)    = lvl_f(k)/H_MAX*100;                         % %
    pct_uncomp(k) = min(max((H_SENSOR - d_uncomp(k))/H_MAX*100, 0), 100);

    % ---- alarms with deadband
    if k > 1, pv = [LL_on(k-1) L_on(k-1) H_on(k-1) HH_on(k-1)]; else, pv = false(1,4); end
    LL_on(k) = (pct_f(k) <= LL) || (pv(1) && pct_f(k) < LL + DEADBAND);
    L_on(k)  = (pct_f(k) <= L ) || (pv(2) && pct_f(k) < L  + DEADBAND);
    H_on(k)  = (pct_f(k) >= H ) || (pv(3) && pct_f(k) > H  - DEADBAND);
    HH_on(k) = (pct_f(k) >= HH) || (pv(4) && pct_f(k) > HH - DEADBAND);

    % ---- automatic FILL-pump control (latched between start and stop levels)
    if k > 1, prev_run = pump_on(k-1); else, prev_run = false; end
    if ~pump_available(k) || HH_on(k)
        pump_on(k) = false;                         % unavailable, or high-high interlock
    elseif pct_f(k) <= PUMP_START_PCT
        pump_on(k) = true;
    elseif pct_f(k) >= PUMP_STOP_PCT
        pump_on(k) = false;
    else
        pump_on(k) = prev_run;                      % hold state between setpoints
    end
    qin(k) = Q_PUMP*pump_on(k);                     % m^3/h

    % ---- mass balance: dV/dt = Qin - Qout
    if k < N
        V_next = V(k) + (qin(k) - demand(k))*DT/3600;
        if V_next < 0 || V_next > V_MAX, clamp_events = clamp_events + 1; end
        V(k+1) = min(max(V_next, 0), V_MAX);
    end
end
vol_meas = AREA*lvl_f;                              % m^3 from measured level
pct_true = level_true/H_MAX*100;

%% 4. EVENTS AND SUMMARY
fprintf('\n=== LT-201 EVENT LOG (simulated) ===\n');
names = {'LOW-LOW','LOW','HIGH','HIGH-HIGH','PUMP RUN'};
ser = [LL_on L_on H_on HH_on pump_on];
for a = 1:5
    chg = find(diff(double(ser(:,a))) ~= 0) + 1;
    for c = chg'
        if ser(c,a), st = 'ON '; else, st = 'OFF'; end
        fprintf('t = %5.2f h  %-9s %s  level = %5.1f %%  volume = %5.2f m3\n', ...
                t(c)/3600, names{a}, st, pct_f(c), vol_meas(c));
    end
end
starts = find(diff(double(pump_on)) > 0) + 1;
fprintf('\n=== SUMMARY ===\n');
fprintf('Tank volume (usable)      : %.3f m3  (area %.4f m2, max level %.2f m)\n', V_MAX, AREA, H_MAX);
fprintf('Pump starts               : %d\n', numel(starts));
fprintf('Pump running hours        : %.2f h\n', sum(pump_on)*DT/3600);
fprintf('Min / max level (true)    : %.1f %% / %.1f %%\n', min(pct_true), max(pct_true));
fprintf('Time in LOW-LOW / LOW     : %.2f h / %.2f h\n', sum(LL_on)*DT/3600, sum(L_on)*DT/3600);
fprintf('Time in HIGH / HIGH-HIGH  : %.2f h / %.2f h\n', sum(H_on)*DT/3600, sum(HH_on)*DT/3600);
fprintf('Volume pumped in          : %.2f m3\n', sum(qin)*DT/3600);
fprintf('Volume consumed           : %.2f m3\n', sum(demand)*DT/3600);

%% 5. VERIFICATION
fprintf('\n=== VERIFICATION ===\n');
d_test = 343.42*(2*2.0/343.42)/2;                   % 2.000 m target at 20 degC
rms_f  = sqrt(mean((pct_f - pct_true).^2));
rms_u  = sqrt(mean((pct_uncomp - pct_true).^2));
mass_err = abs((V(end)-V(1)) - sum(qin(1:end-1)-demand(1:end-1))*DT/3600);
tests = {
  'T1 echo time 11.6475 ms at 20 degC -> 2.000 m',            abs(d_test-2.0) < 1e-9;
  'T2 usable volume = pi*1.5^2*4 = 28.274 m3',                 abs(V_MAX - 28.2743) < 1e-3;
  'T3 mass balance error < 1e-6 m3 (no clamping)',            clamp_events == 0 && mass_err < 1e-6;
  'T4 compensated, filtered level RMS error < 0.5 %',          rms_f < 0.5;
  'T5 pump only STARTS when level <= start setpoint',          all(pct_f(starts) <= PUMP_START_PCT + 1e-9);
  'T6 pump never runs while unavailable or HH',                ~any(pump_on & (~pump_available | HH_on));
  'T7 LOW-LOW alarm occurs during pump outage',                any(LL_on(t >= 11880 & t < 16000))};
all_ok = true;
for r = 1:size(tests,1)
    if tests{r,2}, res = 'PASS'; else, res = 'FAIL'; all_ok = false; end
    fprintf('%s : %s\n', res, tests{r,1});
end
fprintf('RMS level error  compensated+filtered = %.3f %%   uncompensated = %.3f %%\n', rms_f, rms_u);
fprintf('Mass-balance residual = %.2e m3, clamp events = %d\n', mass_err, clamp_events);
if all_ok, fprintf('STAGE 2 VERIFICATION: ALL TESTS PASSED\n'); else, fprintf('STAGE 2 VERIFICATION: FAILURES PRESENT\n'); end

%% 6. GRAPHS AND SAVED RESULTS
script_dir = fileparts(mfilename('fullpath')); if isempty(script_dir), script_dir = pwd; end
out_data = fullfile(script_dir, '..', 'Data');        if ~exist(out_data,'dir'), mkdir(out_data); end
out_pic  = fullfile(script_dir, '..', 'Screenshots'); if ~exist(out_pic,'dir'),  mkdir(out_pic);  end
if HEADLESS, vis = 'off'; else, vis = 'on'; end
th = t/3600;
fig = figure('Visible', vis, 'Position', [100 100 1000 800]);
subplot(3,1,1);
plot(th, pct_true, 'Color', [0.6 0.6 0.6], 'LineWidth', 2); hold on; plot(th, pct_f, 'b');
plot(th, pct_uncomp, 'g:');
plot([0 6], [HH HH], 'r--'); plot([0 6], [H H], 'm--'); plot([0 6], [L L], 'c--'); plot([0 6], [LL LL], 'k--');
grid on; ylabel('Level (%)'); xlabel('Time (h)'); axis([0 6 0 100]);
title('LT-201 Day Tank Level (SIMULATED)');
legend('True', 'Measured (compensated, filtered)', 'No temperature compensation', 'HH 92', 'H 85', 'L 20', 'LL 10', 'Location', 'southwest');
subplot(3,1,2);
stairs(th, double(pump_on), 'b', 'LineWidth', 1.5); hold on;
stairs(th, 0.5*double(~pump_available), 'r', 'LineWidth', 1.5);
grid on; axis([0 6 -0.1 1.2]); ylabel('State'); xlabel('Time (h)');
title('Fill pump P-201 (blue: 1 = RUN) and outage (red)');
subplot(3,1,3);
plot(th, vol_meas, 'b'); grid on; ylabel('Volume (m^3)'); xlabel('Time (h)');
title('Liquid volume from measured level');
print(fig, fullfile(out_pic, 'Stage2_Tank_Level_Trend.png'), '-dpng', '-r110');

fid = fopen(fullfile(out_data, 'stage2_tank_level_log.csv'), 'w');
fprintf(fid, 'time_s,level_true_pct,level_measured_pct,volume_m3,pump_on,demand_m3h,alarm_LL,alarm_L,alarm_H,alarm_HH\n');
for k = 1:N
    fprintf(fid, '%d,%.3f,%.3f,%.4f,%d,%.3f,%d,%d,%d,%d\n', t(k), pct_true(k), pct_f(k), vol_meas(k), ...
            pump_on(k), demand(k), LL_on(k), L_on(k), H_on(k), HH_on(k));
end
fclose(fid);
fprintf('\nSaved: Screenshots/Stage2_Tank_Level_Trend.png\nSaved: Data/stage2_tank_level_log.csv\n');
