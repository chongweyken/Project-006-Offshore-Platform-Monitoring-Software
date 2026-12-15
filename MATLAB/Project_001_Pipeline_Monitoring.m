%% PROJECT 006 - STAGE 1 : OFFSHORE PIPELINE PRESSURE MONITORING (MATLAB)
% File    : Project_001_Pipeline_Monitoring.m
% Purpose : Simulate a pressure transmitter (PT-101) on an offshore export
%           pipeline, convert the 4-20 mA loop signal to pressure, detect
%           alarm conditions and save graphs + data.
% Run     : open in MATLAB and press Run (or: >> Project_001_Pipeline_Monitoring)
% NOTE    : ALL DATA IS SIMULATED. This is an educational model, not a
%           certified measurement or safety system.

close all; clc;
IS_OCTAVE = exist('OCTAVE_VERSION', 'builtin') ~= 0;
HEADLESS  = ~isempty(getenv('P006_HEADLESS'));      % set by the test harness only
if IS_OCTAVE, randn('state', 42); else, rng(42); end % repeatable noise

%% 1. CONFIGURATION (engineering units are in comments)
P_MIN = 0;      % bar g   - transmitter calibrated range, lower value (LRV)
P_MAX = 100;    % bar g   - transmitter calibrated range, upper value (URV)
I_MIN = 4;      % mA      - output at LRV
I_MAX = 20;     % mA      - output at URV
NAMUR_LOW  = 3.8;   % mA  - below this = transmitter failure / wire break (NE43)
NAMUR_HIGH = 20.5;  % mA  - above this = transmitter failure / short circuit
ADC_BITS  = 12;     % -    - PLC / RTU analogue input resolution
ADC_RANGE = 24;     % mA   - input card measures 0..24 mA

P_NOM = 60;     % bar g - normal operating pressure
P_LL = 30; P_L = 40; P_H = 80; P_HH = 90;   % bar g alarm setpoints
DEADBAND = 1.0; % bar   - prevents alarm chatter near a setpoint

SIM_TIME_S = 600;   % s
DT = 1;             % s sample time
PRESSURE_NOISE_MA = 0.008;   % mA RMS electrical noise on the loop

%% 2. VALIDATE INPUTS
assert(P_MAX > P_MIN, 'P_MAX must be greater than P_MIN');
assert(P_LL < P_L && P_L < P_H && P_H < P_HH, 'Alarm limits must be ordered LL<L<H<HH');
assert(DT > 0 && SIM_TIME_S > 0, 'Time settings must be positive');

%% 3. SIMULATE THE TRUE PROCESS PRESSURE
t = (0:DT:SIM_TIME_S)';  N = numel(t);
p_base = P_NOM + 2.0*sin(2*pi*t/120);          % +/-2 bar pump pulsation, 120 s period

surge = zeros(N,1);                            % downstream blockage: pressure surge
m = (t >= 150 & t < 200); surge(m) = 34*(t(m)-150)/50;       % ramp up
m = (t >= 200 & t < 230); surge(m) = 34;                      % hold
m = (t >= 230);           surge(m) = 34*exp(-(t(m)-230)/15);  % relief / recovery

leak = zeros(N,1);                             % pipeline leak: pressure loss
m = (t >= 380 & t < 420); leak(m) = -35*(t(m)-380)/40;
m = (t >= 420 & t < 470); leak(m) = -35;
m = (t >= 470 & t < 500); leak(m) = -35*(1-(t(m)-470)/30);

p_true = p_base + surge + leak;                % bar g

%% 4. SIMULATE THE TRANSMITTER, LOOP AND ADC
% 4-20 mA scaling:  I = 4 + 16 * (P - Pmin)/(Pmax - Pmin)
i_loop = I_MIN + (I_MAX-I_MIN)*(p_true-P_MIN)/(P_MAX-P_MIN);
i_loop = i_loop + PRESSURE_NOISE_MA*randn(N,1);
i_loop = min(max(i_loop, NAMUR_LOW), NAMUR_HIGH);   % transmitter saturation limits

wire_break = (t >= 540 & t < 560);             % simulated open circuit
i_loop(wire_break) = 0;                        % 0 mA = loop broken

adc_counts = round(i_loop/ADC_RANGE*(2^ADC_BITS-1));     % quantisation
i_meas     = adc_counts*ADC_RANGE/(2^ADC_BITS-1);        % mA seen by the PLC

%% 5. CONVERT mA BACK TO PRESSURE (what the SCADA does)
% P = Pmin + (I - 4)/16 * (Pmax - Pmin)
p_meas = P_MIN + (i_meas-I_MIN)/(I_MAX-I_MIN)*(P_MAX-P_MIN);
sensor_fault = (i_meas < NAMUR_LOW) | (i_meas > NAMUR_HIGH);
p_meas(sensor_fault) = NaN;                    % never display a bad value as good

%% 6. ALARM DETECTION WITH DEADBAND
HH_on = false(N,1); H_on = HH_on; L_on = HH_on; LL_on = HH_on;
for k = 1:N
    if k > 1, prev = [HH_on(k-1) H_on(k-1) L_on(k-1) LL_on(k-1)];
    else,     prev = false(1,4); end
    if sensor_fault(k)                          % hold last alarm state on bad signal
        HH_on(k) = prev(1); H_on(k) = prev(2); L_on(k) = prev(3); LL_on(k) = prev(4);
        continue
    end
    pk = p_meas(k);
    HH_on(k) = (pk >= P_HH) || (prev(1) && pk > P_HH - DEADBAND);
    H_on(k)  = (pk >= P_H ) || (prev(2) && pk > P_H  - DEADBAND);
    L_on(k)  = (pk <= P_L ) || (prev(3) && pk < P_L  + DEADBAND);
    LL_on(k) = (pk <= P_LL) || (prev(4) && pk < P_LL + DEADBAND);
end

%% 7. EVENT LOG
fprintf('\n=== PT-101 EVENT LOG (simulated) ===\n');
names  = {'HIGH-HIGH','HIGH','LOW','LOW-LOW','SENSOR FAULT'};
series = [HH_on H_on L_on LL_on sensor_fault];
for a = 1:5
    chg = find(diff(double(series(:,a))) ~= 0) + 1;
    for c = chg'
        if series(c,a), st = 'ACTIVE'; else, st = 'CLEARED'; end
        fprintf('t = %4d s  %-12s %-8s  P = %6.2f bar  I = %6.3f mA\n', ...
                t(c), names{a}, st, p_meas(c), i_meas(c));
    end
end

%% 8. SUMMARY
valid = ~sensor_fault;
fprintf('\n=== SUMMARY ===\n');
fprintf('Max pressure (true)     : %7.2f bar g\n', max(p_true));
fprintf('Min pressure (true)     : %7.2f bar g\n', min(p_true));
fprintf('Time in HIGH alarm      : %7.0f s\n', sum(H_on)*DT);
fprintf('Time in HIGH-HIGH alarm : %7.0f s\n', sum(HH_on)*DT);
fprintf('Time in LOW alarm       : %7.0f s\n', sum(L_on)*DT);
fprintf('Time in LOW-LOW alarm   : %7.0f s\n', sum(LL_on)*DT);
fprintf('Sensor-fault samples    : %7d\n', sum(sensor_fault));

%% 9. VERIFICATION OF THE MATHEMATICS
fprintf('\n=== VERIFICATION ===\n');
test_p = [0 25 50 75 100];  expected_mA = [4 8 12 16 20];
calc_mA = I_MIN + (I_MAX-I_MIN)*(test_p-P_MIN)/(P_MAX-P_MIN);
back_p  = P_MIN + (calc_mA-I_MIN)/(I_MAX-I_MIN)*(P_MAX-P_MIN);
lsb_mA  = ADC_RANGE/(2^ADC_BITS-1);
lsb_bar = lsb_mA/(I_MAX-I_MIN)*(P_MAX-P_MIN);
tests = {
  'T1 scaling 0/25/50/75/100 bar -> 4/8/12/16/20 mA', all(abs(calc_mA-expected_mA) < 1e-9);
  'T2 mA -> bar round trip error < 1e-9 bar',          max(abs(back_p-test_p)) < 1e-9;
  'T3 ADC error <= 0.5 LSB on all samples',            max(abs(i_meas(valid)-i_loop(valid))) <= lsb_mA/2 + 1e-9;
  'T4 |measured - true| < 0.25 bar when healthy',      max(abs(p_meas(valid)-p_true(valid))) < 0.25;
  'T5 wire break detected on every faulted sample',    all(sensor_fault(wire_break)) && ~any(sensor_fault(~wire_break));
  'T6 HH alarm raised during surge, L/LL during leak', any(HH_on(t>=150 & t<300)) && any(LL_on(t>=380 & t<500))};
all_ok = true;
for r = 1:size(tests,1)
    if tests{r,2}, res = 'PASS'; else, res = 'FAIL'; all_ok = false; end
    fprintf('%s : %s\n', res, tests{r,1});
end
fprintf('ADC resolution: 1 LSB = %.4f mA = %.4f bar\n', lsb_mA, lsb_bar);
fprintf('Max |measured - true| (healthy) = %.4f bar\n', max(abs(p_meas(valid)-p_true(valid))));
if all_ok, fprintf('STAGE 1 VERIFICATION: ALL TESTS PASSED\n'); else, fprintf('STAGE 1 VERIFICATION: FAILURES PRESENT\n'); end

%% 10. GRAPHS AND SAVED RESULTS
script_dir = fileparts(mfilename('fullpath')); if isempty(script_dir), script_dir = pwd; end
out_data = fullfile(script_dir, '..', 'Data');        if ~exist(out_data,'dir'), mkdir(out_data); end
out_pic  = fullfile(script_dir, '..', 'Screenshots'); if ~exist(out_pic,'dir'),  mkdir(out_pic);  end

if HEADLESS, vis = 'off'; else, vis = 'on'; end
fig = figure('Visible', vis, 'Position', [100 100 1000 700]);
subplot(2,1,1);
plot(t, p_true, 'Color', [0.6 0.6 0.6], 'LineWidth', 2); hold on;
plot(t, p_meas, 'b', 'LineWidth', 1);
plot([0 SIM_TIME_S], [P_HH P_HH], 'r--'); plot([0 SIM_TIME_S], [P_H P_H], 'm--');
plot([0 SIM_TIME_S], [P_L P_L], 'c--');   plot([0 SIM_TIME_S], [P_LL P_LL], 'k--');
grid on; xlabel('Time (s)'); ylabel('Pressure (bar g)');
title('PT-101 Pipeline Pressure (SIMULATED) - true vs measured');
legend('True process', 'Measured (via 4-20 mA + ADC)', 'HH 90', 'H 80', 'L 40', 'LL 30', 'Location', 'northwest');
subplot(2,1,2);
plot(t, i_meas, 'b', 'LineWidth', 1); hold on;
plot([0 SIM_TIME_S], [NAMUR_LOW NAMUR_LOW], 'r--'); plot([0 SIM_TIME_S], [NAMUR_HIGH NAMUR_HIGH], 'r--');
grid on; xlabel('Time (s)'); ylabel('Loop current (mA)');
title('4-20 mA loop current seen by the PLC (red = NE43 fault limits 3.8 / 20.5 mA)');
print(fig, fullfile(out_pic, 'Stage1_Pressure_Trend.png'), '-dpng', '-r110');

fid = fopen(fullfile(out_data, 'stage1_pressure_log.csv'), 'w');
fprintf(fid, 'time_s,p_true_bar,loop_current_mA,adc_counts,p_measured_bar,sensor_fault,alarm_HH,alarm_H,alarm_L,alarm_LL\n');
for k = 1:N
    fprintf(fid, '%d,%.3f,%.4f,%d,%.3f,%d,%d,%d,%d,%d\n', t(k), p_true(k), i_meas(k), adc_counts(k), ...
            p_meas(k), sensor_fault(k), HH_on(k), H_on(k), L_on(k), LL_on(k));
end
fclose(fid);
fprintf('\nSaved: %s\nSaved: %s\n', 'Screenshots/Stage1_Pressure_Trend.png', 'Data/stage1_pressure_log.csv');
