%% PROJECT 006 - STAGE 4 : INDUSTRIAL MOTOR ELECTRICAL MONITORING (MATLAB)
% File    : Project_004_Motor_Monitoring.m
% Purpose : Simulate a 415 V, 50 Hz, 37 kW three-phase induction motor driving
%           an export pump (M-301). Monitor voltage, current, frequency,
%           power factor, active/reactive/apparent power, energy, status,
%           thermal overload and abnormal current.
% NOTE    : ALL DATA IS SIMULATED. The thermal model is a simplified teaching
%           model (shortened time constant), NOT a certified motor protection relay.

close all; clc;
IS_OCTAVE = exist('OCTAVE_VERSION', 'builtin') ~= 0;
HEADLESS  = ~isempty(getenv('P006_HEADLESS'));
if IS_OCTAVE, randn('state', 11); else, rng(11); end

%% 1. NAMEPLATE AND SETTINGS
V_L_NOM = 415;       % V   nominal line-to-line voltage
F_NOM   = 50;        % Hz
P_RATED_KW = 37;     % kW  rated SHAFT power
LOAD_PTS = [0.25 0.50 0.75 1.00 1.25];     % shaft load as fraction of rating
EFF_PTS  = [0.880 0.925 0.935 0.930 0.920];% efficiency at those loads
PF_PTS   = [0.620 0.800 0.860 0.880 0.890];% power factor at those loads
I_FLC    = 63;       % A   nameplate full-load current
START_MULT = 6;      % -   direct-on-line starting current = 6 x FLC
T_ACC = 2.0;         % s   time constant of the starting-current decay
PF_START = 0.30;     % -   power factor during starting

TAU_HEAT = 60;       % s   thermal time constant (SHORTENED for the demo)
TAU_COOL = 180;      % s   cooling time constant when stopped
THETA_TRIP = 1.21;   % -   thermal trip level (= 110 % current held indefinitely)
THETA_RESTART = 0.45;% -   hot-restart lockout: restart only below this thermal level

I_HIGH_PU  = 1.10;   T_HIGH_DELAY = 5;     % high-current warning: >110 % for 5 s
START_INHIBIT = 10;  % s   high-current alarm ignored during start
V_LOW_PU = 0.90; V_HIGH_PU = 1.10;         % voltage window
F_LOW = 49.5; F_HIGH = 50.5;               % Hz frequency window
UNBAL_WARN = 10;     % %   current unbalance warning

DT = 0.1; SIM_TIME_S = 540;
t = (0:DT:SIM_TIME_S)'; N = numel(t);

%% 2. SCENARIO
load_cmd = 0.70*ones(N,1);                                  % shaft load (per unit of rating)
m = (t >= 60  & t < 100); load_cmd(m) = 0.70 + 0.60*(t(m)-60)/40;   % ramp to 130 %
load_cmd(t >= 100 & t < 200) = 1.30;                        % sustained overload (jammed pump)
load_cmd(t >= 200) = 0.80;                                  % normal load once the jam is cleared
v_sag = ones(N,1);  v_sag(t >= 380 & t < 400) = 0.87;       % supply sag
freq_line = F_NOM*ones(N,1); freq_line(t >= 420 & t < 430) = 49.0;
phase_loss = (t >= 460 & t < 480);                          % Ic drops: single-phasing symptom
RESTART_T = 240;                                            % operator presses START (allowed only when cool)

%% 3. TIME-STEPPED SIMULATION
status = zeros(N,1);        % 0 STOPPED, 1 STARTING, 2 RUNNING, 3 HIGH CURRENT, 4 TRIPPED
Vab = zeros(N,1); Vbc = Vab; Vca = Vab; Vavg = Vab;
Ia = Vab; Ib = Vab; Ic = Vab; Iavg = Vab; pf = Vab;
P_kW = Vab; Q_kvar = Vab; S_kVA = Vab; theta = Vab; freq = Vab; unbal = Vab; E_kWh = Vab;
running = true; tripped = false; t_start = 0; th = 0; high_timer = 0;
t_restarted = NaN; theta_at_restart = NaN;   % recorded for verification
for k = 1:N
    tk = t(k);
    % ---- operator restart after cool-down
    if tripped && tk >= RESTART_T && th < THETA_RESTART
        tripped = false; running = true; t_start = tk;
        t_restarted = tk; theta_at_restart = th;
    end
    % ---- supply: line voltages with small natural imbalance and noise
    Vl = V_L_NOM*v_sag(k);
    Vab(k) = Vl*(1.006 + 0.001*randn()); Vbc(k) = Vl*(0.998 + 0.001*randn()); Vca(k) = Vl*(0.996 + 0.001*randn());
    Vavg(k) = (Vab(k)+Vbc(k)+Vca(k))/3;
    freq(k) = freq_line(k) + 0.01*randn();

    if running
        ld = load_cmd(k);
        eta_k = interp1(LOAD_PTS, EFF_PTS, min(ld,1.25), 'linear', 'extrap');
        pf_k  = interp1(LOAD_PTS, PF_PTS,  min(ld,1.25), 'linear', 'extrap');
        Pin_W = ld*P_RATED_KW*1000/eta_k;                   % W electrical input
        I_run = Pin_W/(sqrt(3)*Vavg(k)*pf_k);               % A  from P = sqrt(3)*V*I*pf
        w = exp(-(tk - t_start)/T_ACC);                     % starting-transient weight (1 -> 0)
        I_k  = w*START_MULT*I_FLC + (1-w)*I_run;
        pf(k) = w*PF_START + (1-w)*pf_k;
        d = 0.004*randn(1,3);                               % natural phase differences
        if phase_loss(k), d(3) = d(3) - 0.30; end           % Ic low during phase-loss event
        Ia(k) = I_k*(1+d(1)); Ib(k) = I_k*(1+d(2)); Ic(k) = I_k*(1+d(3));
    else
        Ia(k) = 0; Ib(k) = 0; Ic(k) = 0; pf(k) = 0;
    end
    Iavg(k) = (Ia(k)+Ib(k)+Ic(k))/3;

    % ---- three-phase power
    S_kVA(k) = sqrt(3)*Vavg(k)*Iavg(k)/1000;
    P_kW(k)  = S_kVA(k)*pf(k);
    Q_kvar(k) = sqrt(max(S_kVA(k)^2 - P_kW(k)^2, 0));
    if k > 1, E_kWh(k) = E_kWh(k-1) + P_kW(k)*DT/3600; end
    if Iavg(k) > 0, unbal(k) = max(abs([Ia(k) Ib(k) Ic(k)] - Iavg(k)))/Iavg(k)*100; end

    % ---- thermal model:  d(theta)/dt = (x^2 - theta)/tau   with x = I/I_FLC
    x = Iavg(k)/I_FLC;
    if running, th = th + ((x^2 - th)/TAU_HEAT)*DT; else, th = th - (th/TAU_COOL)*DT; end
    theta(k) = th;
    if running && th >= THETA_TRIP && (tk - t_start) > START_INHIBIT
        running = false; tripped = true;                    % overload relay trips the contactor
    end

    % ---- status logic
    if tripped,                               status(k) = 4;
    elseif ~running,                          status(k) = 0;
    elseif (tk - t_start) < START_INHIBIT,    status(k) = 1;
    else
        if Iavg(k) > I_HIGH_PU*I_FLC, high_timer = high_timer + DT; else, high_timer = 0; end
        if high_timer >= T_HIGH_DELAY, status(k) = 3; else, status(k) = 2; end
    end
end

%% 4. ALARM EVENTS
status_names = {'STOPPED','STARTING','RUNNING','HIGH CURRENT','TRIPPED (OVERLOAD)'};
fprintf('\n=== M-301 STATUS CHANGES (simulated) ===\n');
chg = [1; find(diff(status) ~= 0) + 1];
for c = chg'
    fprintf('t = %6.1f s  %-20s  I = %6.1f A  theta = %.2f\n', t(c), status_names{status(c)+1}, Iavg(c), theta(c));
end
run_mask = status >= 2 & status <= 3;
uv = run_mask & (Vavg < V_LOW_PU*V_L_NOM); ov = run_mask & (Vavg > V_HIGH_PU*V_L_NOM);
fl = (freq < F_LOW) | (freq > F_HIGH);
ub = run_mask & (unbal > UNBAL_WARN);
fprintf('\nUndervoltage samples : %d (%.1f s)   Overvoltage samples : %d\n', sum(uv), sum(uv)*DT, sum(ov));
fprintf('Frequency-out-of-window samples : %d (%.1f s)\n', sum(fl), sum(fl)*DT);
fprintf('Current-unbalance > %d %% samples : %d (%.1f s)\n', UNBAL_WARN, sum(ub), sum(ub)*DT);
fprintf('Peak starting current   : %.1f A (%.2f x FLC)\n', max(Iavg(1:100)), max(Iavg(1:100))/I_FLC);
fprintf('Peak running current (first run): %.1f A\n', max(Iavg(t > 20 & t < 230)));
fprintf('Energy consumed         : %.3f kWh\n', E_kWh(end));

%% 5. VERIFICATION
fprintf('\n=== VERIFICATION ===\n');
% hand calculation at rated conditions
Pin_rated = P_RATED_KW*1000/0.930;
I_rated_calc = Pin_rated/(sqrt(3)*V_L_NOM*0.880);
S_chk = sqrt(3)*415*62.9/1000; P_chk = S_chk*0.88; Q_chk = sqrt(S_chk^2-P_chk^2);
pw_err = max(abs(P_kW.^2 + Q_kvar.^2 - S_kVA.^2));
[~, k_first_trip] = max(status == 4);
tests = {
  'T1 rated current from P=sqrt(3)VIcos(phi) within 1 % of 63 A', abs(I_rated_calc-I_FLC)/I_FLC < 0.01;
  'T2 power triangle  P^2 + Q^2 = S^2  (all samples)',            pw_err < 1e-6;
  'T3 hand check at 415 V, 62.9 A, pf 0.88: P = 39.8 kW',         abs(P_chk - 39.78) < 0.1;
  'T4 starting current peak between 5 and 6.5 x FLC',             max(Iavg(1:20)) > 5*I_FLC && max(Iavg(1:20)) < 6.5*I_FLC;
  'T5 thermal trip occurs during sustained overload',             t(k_first_trip) > 100 && t(k_first_trip) < 240;
  'T6 no trip before overload begins',                            ~any(status(t < 100) == 4);
  'T6b hot-restart lockout: restart only after cooling (theta < 0.45)', theta_at_restart < THETA_RESTART && t_restarted > RESTART_T;
  'T7 undervoltage detected during sag',                          any(uv(t >= 380 & t < 400));
  'T8 frequency alarm detected during dip',                       any(fl(t >= 420 & t < 430));
  'T9 current unbalance detected during phase-loss event',        any(ub(t >= 460 & t < 480))};
all_ok = true;
for r = 1:size(tests,1)
    if tests{r,2}, res = 'PASS'; else, res = 'FAIL'; all_ok = false; end
    fprintf('%s : %s\n', res, tests{r,1});
end
fprintf('Hand calc: I_rated = %.2f A, S = %.2f kVA, P = %.2f kW, Q = %.2f kvar\n', I_rated_calc, S_chk, P_chk, Q_chk);
fprintf('First thermal trip at t = %.1f s\n', t(k_first_trip));
if all_ok, fprintf('STAGE 4 VERIFICATION: ALL TESTS PASSED\n'); else, fprintf('STAGE 4 VERIFICATION: FAILURES PRESENT\n'); end

%% 6. GRAPHS AND SAVED RESULTS
script_dir = fileparts(mfilename('fullpath')); if isempty(script_dir), script_dir = pwd; end
out_data = fullfile(script_dir, '..', 'Data');        if ~exist(out_data,'dir'), mkdir(out_data); end
out_pic  = fullfile(script_dir, '..', 'Screenshots'); if ~exist(out_pic,'dir'),  mkdir(out_pic);  end
if HEADLESS, vis = 'off'; else, vis = 'on'; end
fig = figure('Visible', vis, 'Position', [100 100 1100 900]);
subplot(3,2,1); plot(t, Vab, 'r', t, Vbc, 'g', t, Vca, 'b'); grid on; ylabel('Voltage (V)'); xlabel('Time (s)');
title('Line voltages'); legend('Vab', 'Vbc', 'Vca', 'Location', 'south');
subplot(3,2,2); plot(t, Ia, 'r', t, Ib, 'g', t, Ic, 'b'); hold on; plot([0 SIM_TIME_S], [I_FLC I_FLC], 'k--');
grid on; ylabel('Current (A)'); xlabel('Time (s)'); title('Phase currents (dashed = FLC 63 A)');
subplot(3,2,3); plot(t, P_kW, 'b', t, Q_kvar, 'r', t, S_kVA, 'k'); grid on; ylabel('kW / kvar / kVA'); xlabel('Time (s)');
title('Active, reactive, apparent power'); legend('P (kW)', 'Q (kvar)', 'S (kVA)', 'Location', 'north');
subplot(3,2,4); plot(t, pf, 'b'); grid on; ylabel('Power factor'); xlabel('Time (s)'); title('Power factor'); axis([0 SIM_TIME_S 0 1]);
subplot(3,2,5); plot(t, theta, 'r'); hold on; plot([0 SIM_TIME_S], [THETA_TRIP THETA_TRIP], 'k--');
grid on; ylabel('Thermal level (pu)'); xlabel('Time (s)'); title('Thermal model (dashed = trip 1.21)');
subplot(3,2,6); stairs(t, status, 'b'); grid on; ylabel('Status code'); xlabel('Time (s)'); axis([0 SIM_TIME_S -0.5 4.5]);
title('0 stop, 1 start, 2 run, 3 high current, 4 tripped');
print(fig, fullfile(out_pic, 'Stage4_Motor_Monitoring.png'), '-dpng', '-r100');

fid = fopen(fullfile(out_data, 'stage4_motor_log.csv'), 'w');
fprintf(fid, 'time_s,Vab_V,Vbc_V,Vca_V,Ia_A,Ib_A,Ic_A,freq_Hz,pf,P_kW,Q_kvar,S_kVA,theta,status\n');
for k = 1:10:N      % log every 1 s
    fprintf(fid, '%.1f,%.1f,%.1f,%.1f,%.2f,%.2f,%.2f,%.3f,%.3f,%.2f,%.2f,%.2f,%.3f,%d\n', t(k), Vab(k), Vbc(k), Vca(k), ...
            Ia(k), Ib(k), Ic(k), freq(k), pf(k), P_kW(k), Q_kvar(k), S_kVA(k), theta(k), status(k));
end
fclose(fid);
fprintf('\nSaved: Screenshots/Stage4_Motor_Monitoring.png\nSaved: Data/stage4_motor_log.csv\n');
