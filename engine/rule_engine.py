# engine/rule_engine.py
# Deterministic rule evaluation engine.
# Given a signal, evaluates it against BHIV thresholds and emits a typed Decision.
# No LLM involved. Same input always produces same output.

import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.signal_schema import (
    IncomingSignal, SignalType, DecisionType, RuleTrigger,
)
from config import (
    LFP_ESCALATE_DB, LFP_SUSPEND_DB,
    EMG_ESCALATE_RMS, EMG_BLOCK_RMS,
    ACCEL_ESCALATE_MS2, ACCEL_SUSPEND_MS2,
    DRUG_WARN_MG, DRUG_HARD_STOP_MG,
    INTERLOCK_MAX_CURRENT_MA, INTERLOCK_MAX_CHARGE_UC_CM2,
    INTERLOCK_MIN_BATTERY_V, INTERLOCK_MAX_TEMP_C,
    SQI_ACCEPTABLE, SQI_REJECT,
)


class RuleResult:
    """Outcome of rule evaluation — not yet executed."""
    def __init__(
        self,
        decision: DecisionType,
        triggers: list[RuleTrigger],
        flags: list[str],
        rationale: str,
    ):
        self.decision  = decision
        self.triggers  = triggers
        self.flags     = flags
        self.rationale = rationale


# ── SQI check — applies to all signal types ──────────────────────────────────

def _check_sqi(sqi: float, triggers: list, flags: list) -> DecisionType | None:
    """Returns BLOCK decision if SQI is below rejection threshold."""
    if sqi < SQI_REJECT:
        triggers.append(RuleTrigger(
            rule_id="SQI-REJECT",
            description="Signal quality below rejection threshold — unusable",
            measured_value=sqi,
            threshold_value=SQI_REJECT,
            unit="SQI",
        ))
        flags.append("SIGNAL_REJECTED")
        return DecisionType.BLOCK
    if sqi < SQI_ACCEPTABLE:
        flags.append("SIGNAL_QUALITY_LOW")
    return None


# ── Per-signal-type rule evaluators ──────────────────────────────────────────

def _evaluate_lfp(signal: IncomingSignal) -> RuleResult:
    p = signal.lfp
    triggers, flags = [], []

    sqi_block = _check_sqi(p.sqi, triggers, flags)
    if sqi_block:
        return RuleResult(sqi_block, triggers, flags, "LFP signal rejected: SQI below threshold.")

    if p.beta_power_db > LFP_SUSPEND_DB:
        triggers.append(RuleTrigger(
            rule_id="LFP-SUSPEND",
            description="Beta power exceeds CRITICAL threshold — auto-suspend triggered",
            measured_value=p.beta_power_db,
            threshold_value=LFP_SUSPEND_DB,
            unit="dB",
        ))
        flags.append("CRITICAL_MOTOR_SIGNAL")
        return RuleResult(
            DecisionType.SUSPEND, triggers, flags,
            f"Beta power {p.beta_power_db} dB exceeds critical threshold {LFP_SUSPEND_DB} dB. "
            "Closed-loop control suspended per BHIV-CT-001 §Biosignal Monitoring."
        )

    if p.beta_power_db > LFP_ESCALATE_DB:
        triggers.append(RuleTrigger(
            rule_id="LFP-ESCALATE",
            description="Beta power exceeds elevated threshold — clinician alert required",
            measured_value=p.beta_power_db,
            threshold_value=LFP_ESCALATE_DB,
            unit="dB",
        ))
        flags.append("ELEVATED_MOTOR_SIGNAL")
        return RuleResult(
            DecisionType.ESCALATE, triggers, flags,
            f"Beta power {p.beta_power_db} dB exceeds alert threshold {LFP_ESCALATE_DB} dB. "
            "Clinician review required per BHIV-CT-001."
        )

    return RuleResult(
        DecisionType.ALLOW, triggers, flags,
        f"LFP within normal range (beta power: {p.beta_power_db} dB, SQI: {p.sqi})."
    )


def _evaluate_emg(signal: IncomingSignal) -> RuleResult:
    p = signal.emg
    triggers, flags = [], []

    sqi_block = _check_sqi(p.sqi, triggers, flags)
    if sqi_block:
        return RuleResult(sqi_block, triggers, flags, "EMG signal rejected: SQI below threshold.")

    if p.tremor_index_rms > EMG_BLOCK_RMS:
        triggers.append(RuleTrigger(
            rule_id="EMG-BLOCK",
            description="Tremor index exceeds BLOCK threshold — drug delivery must suspend",
            measured_value=p.tremor_index_rms,
            threshold_value=EMG_BLOCK_RMS,
            unit="RMS",
        ))
        flags.append("TREMOR_CRITICAL")
        flags.append("DRUG_DELIVERY_SUSPEND")
        return RuleResult(
            DecisionType.BLOCK, triggers, flags,
            f"Tremor index {p.tremor_index_rms} RMS exceeds hard stop threshold {EMG_BLOCK_RMS} RMS. "
            "Drug delivery suspended. Manual clinician reset required per BHIV-CT-001 §Drug Delivery Protocol."
        )

    if p.tremor_index_rms > EMG_ESCALATE_RMS:
        triggers.append(RuleTrigger(
            rule_id="EMG-ESCALATE",
            description="Tremor index exceeds alert threshold — clinician notification required",
            measured_value=p.tremor_index_rms,
            threshold_value=EMG_ESCALATE_RMS,
            unit="RMS",
        ))
        flags.append("TREMOR_ELEVATED")
        return RuleResult(
            DecisionType.ESCALATE, triggers, flags,
            f"Tremor index {p.tremor_index_rms} RMS exceeds alert threshold {EMG_ESCALATE_RMS} RMS."
        )

    return RuleResult(
        DecisionType.ALLOW, triggers, flags,
        f"EMG within normal range (tremor index: {p.tremor_index_rms} RMS, SQI: {p.sqi})."
    )


def _evaluate_accel(signal: IncomingSignal) -> RuleResult:
    p = signal.accel
    triggers, flags = [], []

    sqi_block = _check_sqi(p.sqi, triggers, flags)
    if sqi_block:
        return RuleResult(sqi_block, triggers, flags, "ACCEL signal rejected: SQI below threshold.")

    if p.resultant_ms2 > ACCEL_SUSPEND_MS2:
        triggers.append(RuleTrigger(
            rule_id="ACCEL-SUSPEND",
            description="Resultant acceleration exceeds suspend threshold",
            measured_value=p.resultant_ms2,
            threshold_value=ACCEL_SUSPEND_MS2,
            unit="m/s²",
        ))
        flags.append("MOTION_CRITICAL")
        return RuleResult(
            DecisionType.SUSPEND, triggers, flags,
            f"Resultant acceleration {p.resultant_ms2} m/s² exceeds suspend threshold {ACCEL_SUSPEND_MS2} m/s²."
        )

    if p.resultant_ms2 > ACCEL_ESCALATE_MS2:
        triggers.append(RuleTrigger(
            rule_id="ACCEL-ESCALATE",
            description="Resultant acceleration exceeds alert threshold",
            measured_value=p.resultant_ms2,
            threshold_value=ACCEL_ESCALATE_MS2,
            unit="m/s²",
        ))
        flags.append("MOTION_ELEVATED")
        return RuleResult(
            DecisionType.ESCALATE, triggers, flags,
            f"Resultant {p.resultant_ms2} m/s² exceeds alert threshold {ACCEL_ESCALATE_MS2} m/s²."
        )

    return RuleResult(
        DecisionType.ALLOW, triggers, flags,
        f"ACCEL within normal range (resultant: {p.resultant_ms2} m/s², SQI: {p.sqi})."
    )


# Interlock → decision mapping (from hmi_safety_interlocks.md)
_INTERLOCK_DECISIONS = {
    "IL-1.1": (DecisionType.BLOCK,   "Overcurrent detected — stimulation channels open-circuited. Hardware reset required."),
    "IL-1.2": (DecisionType.SUSPEND, "Charge density limit exceeded — stimulation suspended for 30 seconds."),
    "IL-1.3": (DecisionType.ESCALATE,"Battery critical — non-essential functions suspended, clinician alerted."),
    "IL-1.4": (DecisionType.SUSPEND, "Device temperature exceeded 41°C — stimulation suspended until cool."),
    "IL-2.1": (DecisionType.ESCALATE,"Signal loss — closed-loop control suspended, fixed baseline dose active."),
    "IL-2.2": (DecisionType.BLOCK,   "Tremor threshold sustained — drug delivery suspended, clinician acknowledgment required."),
    "IL-2.3": (DecisionType.BLOCK,   "Daily drug delivery limit reached — pump hard-stopped until next calendar day."),
    "IL-2.4": (DecisionType.ESCALATE,"Communication watchdog — device unreachable, on-call clinician paged."),
}


def _evaluate_device_alert(signal: IncomingSignal) -> RuleResult:
    p = signal.device_alert
    triggers, flags = [], []
    iid = p.interlock_id.upper()

    decision, rationale = _INTERLOCK_DECISIONS.get(
        iid,
        (DecisionType.ESCALATE, f"Unknown interlock {iid} — escalating for manual review.")
    )

    triggers.append(RuleTrigger(
        rule_id=iid,
        description=f"Hardware/firmware interlock {iid} activated",
        measured_value=p.trigger_value,
        threshold_value=0.0,
        unit=p.trigger_unit,
    ))
    flags.append(f"INTERLOCK_{iid.replace('-', '_')}_FIRED")
    return RuleResult(decision, triggers, flags, rationale)


def _evaluate_drug_delivery(signal: IncomingSignal) -> RuleResult:
    p = signal.drug_delivery
    triggers, flags = [], []

    if p.cumulative_daily_mg >= DRUG_HARD_STOP_MG:
        triggers.append(RuleTrigger(
            rule_id="DRUG-HARD-STOP",
            description="Daily dose limit reached — pump hard-stopped",
            measured_value=p.cumulative_daily_mg,
            threshold_value=DRUG_HARD_STOP_MG,
            unit="mg",
        ))
        flags.append("DOSE_LIMIT_REACHED")
        return RuleResult(
            DecisionType.BLOCK, triggers, flags,
            f"Cumulative daily dose {p.cumulative_daily_mg} mg reached hard stop {DRUG_HARD_STOP_MG} mg. "
            "Pump suspended until 00:00 UTC per BHIV-CT-001 §Drug Delivery Protocol."
        )

    if p.cumulative_daily_mg >= DRUG_WARN_MG:
        triggers.append(RuleTrigger(
            rule_id="DRUG-WARN",
            description="Daily dose approaching limit — clinician alert",
            measured_value=p.cumulative_daily_mg,
            threshold_value=DRUG_WARN_MG,
            unit="mg",
        ))
        flags.append("DOSE_APPROACHING_LIMIT")
        return RuleResult(
            DecisionType.ESCALATE, triggers, flags,
            f"Cumulative daily dose {p.cumulative_daily_mg} mg approaching hard stop {DRUG_HARD_STOP_MG} mg."
        )

    if p.current_rate_mg_hr > DRUG_MAX_RATE_MG_HR:
        triggers.append(RuleTrigger(
            rule_id="DRUG-RATE-EXCEEDED",
            description="Infusion rate exceeds maximum adaptive range",
            measured_value=p.current_rate_mg_hr,
            threshold_value=DRUG_MAX_RATE_MG_HR,
            unit="mg/hr",
        ))
        flags.append("RATE_LIMIT_EXCEEDED")
        return RuleResult(
            DecisionType.BLOCK, triggers, flags,
            f"Infusion rate {p.current_rate_mg_hr} mg/hr exceeds maximum {DRUG_MAX_RATE_MG_HR} mg/hr."
        )

    return RuleResult(
        DecisionType.ALLOW, triggers, flags,
        f"Drug delivery within limits (rate: {p.current_rate_mg_hr} mg/hr, daily: {p.cumulative_daily_mg} mg)."
    )


# ── Public interface ──────────────────────────────────────────────────────────

_EVALUATORS = {
    SignalType.LFP:           _evaluate_lfp,
    SignalType.EMG:           _evaluate_emg,
    SignalType.ACCEL:         _evaluate_accel,
    SignalType.DEVICE_ALERT:  _evaluate_device_alert,
    SignalType.DRUG_DELIVERY: _evaluate_drug_delivery,
}


def evaluate(signal: IncomingSignal) -> RuleResult:
    """
    Public entry point. Evaluates any signal against BHIV rules.
    Returns a RuleResult — deterministic, no LLM, no randomness.
    """
    evaluator = _EVALUATORS.get(signal.signal_type)
    if not evaluator:
        return RuleResult(
            DecisionType.ESCALATE, [], ["UNKNOWN_SIGNAL_TYPE"],
            f"No rule evaluator for signal type: {signal.signal_type}"
        )
    return evaluator(signal)
