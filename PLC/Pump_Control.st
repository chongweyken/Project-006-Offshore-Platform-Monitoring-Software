(* =====================================================================
   Project 006 - Stage 3 : Pump control in IEC 61131-3 Structured Text
   Target : CODESYS (free soft-PLC) - FUNCTION_BLOCK FB_PumpControl, DRAIN duty
   STATUS : WRITTEN TO MIRROR Python/pump_control.py. NOT COMPILED OR TESTED
            by the author of this file. Import into CODESYS, build, and test
            with the visualisation/force values before relying on it.
   SIMULATION ONLY - not a certified safety function.
   ===================================================================== *)
FUNCTION_BLOCK FB_PumpControl
VAR_INPUT
    bAuto         : BOOL := TRUE;   (* selector: TRUE=AUTO, FALSE=MANUAL *)
    bStartPB      : BOOL;           (* NO push-button *)
    bStopPB       : BOOL;           (* pressed = TRUE *)
    rLevelPct     : REAL;           (* level transmitter, % *)
    bEStopOK      : BOOL := TRUE;   (* NC loop: TRUE = healthy *)
    bOverload     : BOOL;           (* overload relay aux contact, TRUE = tripped *)
    bRunFB        : BOOL;           (* motor running feedback *)
    bResetPB      : BOOL;
END_VAR
VAR_OUTPUT
    bRunCmd       : BOOL;
    bFault        : BOOL;
END_VAR
VAR
    rStartPct     : REAL := 70.0;
    rStopPct      : REAL := 30.0;
    rInterlockPct : REAL := 10.0;
    rInterlockRst : REAL := 15.0;
    bDemand       : BOOL;
    bEStopLatch   : BOOL;
    bLevelIntlk   : BOOL;
    bPrevAuto     : BOOL := TRUE;
    tFB           : TON;            (* fail-to-start timer *)
    bFailStart    : BOOL;
    bSet, bReset  : BOOL;
    bPermissive   : BOOL;
END_VAR

(* RUNG 1 - mode change clears the demand latch *)
IF bAuto <> bPrevAuto THEN bDemand := FALSE; END_IF
bPrevAuto := bAuto;

(* RUNG 1b - E-stop latch: RESET required before restart *)
IF NOT bEStopOK THEN bEStopLatch := TRUE;
ELSIF bEStopLatch AND bResetPB THEN bEStopLatch := FALSE; END_IF

(* RUNG 2 - dry-run interlock with hysteresis *)
IF rLevelPct <= rInterlockPct THEN bLevelIntlk := TRUE;
ELSIF rLevelPct >= rInterlockRst THEN bLevelIntlk := FALSE; END_IF

(* RUNG 3 - fail-to-start: commanded but no feedback for 8 s *)
tFB(IN := bRunCmd AND NOT bRunFB, PT := T#8S);
bFailStart := tFB.Q;

(* RUNG 4 - fault latch, cleared by RESET only when the cause has gone *)
IF bOverload OR bFailStart THEN bFault := TRUE; END_IF
IF bFault AND bResetPB AND NOT bOverload AND NOT bFailStart THEN bFault := FALSE; END_IF

(* RUNG 5 - start/stop demand with seal-in (stop dominant) *)
IF bAuto THEN
    bSet   := rLevelPct >= rStartPct;
    bReset := rLevelPct <= rStopPct;
ELSE
    bSet   := bStartPB;
    bReset := bStopPB;
END_IF
bDemand := (bSet OR bDemand) AND NOT bReset;

(* RUNG 6 - permissives and output *)
IF bEStopLatch THEN bDemand := FALSE; END_IF
bPermissive := NOT bEStopLatch AND NOT bFault AND NOT bLevelIntlk;
bRunCmd := bDemand AND bPermissive;
END_FUNCTION_BLOCK
