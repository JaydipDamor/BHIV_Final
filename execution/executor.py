# execution/executor.py
# Execution coordinator.
# Takes a RuleResult + original signal, fires all downstream actions.
# This is what makes governance "enforced" rather than "declarative".

import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.signal_schema import IncomingSignal, DecisionType
from engine.rule_engine import RuleResult
from execution import device_state, audit_logger, alert_queue


class ExecutionResult:
    def __init__(
        self,
        signal: IncomingSignal,
        rule_result: RuleResult,
        new_device_state: dict,
        alert: dict | None,
        audit_hash: str,
        blocked_by_device_state: bool = False,
    ):
        self.signal = signal
        self.rule_result = rule_result
        self.new_device_state = new_device_state
        self.alert = alert
        self.audit_hash = audit_hash
        self.blocked_by_device_state = blocked_by_device_state


def execute(signal: IncomingSignal, rule_result: RuleResult) -> ExecutionResult:
    """
    Execute all actions implied by a decision.
    Order:
      1. Check device state — if BLOCKED, reject signal without re-evaluating
      2. Transition device state machine
      3. Push alert to queue (if warranted)
      4. Write to audit log (always)
    """
    # ── Step 1: Gate on current device state ─────────────────────────────────
    current = device_state.get_state(signal.device_id)
    if current["state"] == "BLOCKED" and rule_result.decision != DecisionType.BLOCK:
        # Device is blocked — incoming signal cannot change anything.
        # Only a manual reset can unblock it.
        blocked_audit = audit_logger.write({
            "event": "SIGNAL_REJECTED_DEVICE_BLOCKED",
            "signal_id": signal.signal_id,
            "signal_type": signal.signal_type,
            "device_id": signal.device_id,
            "patient_id": signal.patient_id,
            "timestamp_utc": signal.timestamp_utc,
            "device_state": current["state"],
            "decision": "REJECTED",
            "reason": "Device is in BLOCKED state. Manual reset required before signals are processed.",
        })
        return ExecutionResult(
            signal=signal,
            rule_result=rule_result,
            new_device_state=current,
            alert=None,
            audit_hash=blocked_audit,
            blocked_by_device_state=True,
        )

    # ── Step 2: Transition device state ──────────────────────────────────────
    new_state = device_state.transition(
        device_id=signal.device_id,
        decision=rule_result.decision,
        signal_id=signal.signal_id,
    )

    # ── Step 3: Push alert ───────────────────────────────────────────────────
    alert = alert_queue.push(
        signal_id=signal.signal_id,
        device_id=signal.device_id,
        patient_id=signal.patient_id,
        decision=rule_result.decision,
        flags=rule_result.flags,
        rationale=rule_result.rationale,
    )

    # ── Step 4: Write audit log ───────────────────────────────────────────────
    audit_entry = {
        "event": "SIGNAL_PROCESSED",
        "signal_id": signal.signal_id,
        "signal_type": signal.signal_type,
        "device_id": signal.device_id,
        "patient_id": signal.patient_id,
        "timestamp_utc": signal.timestamp_utc,
        "decision": rule_result.decision.value,
        "flags": rule_result.flags,
        "triggers": [t.model_dump() for t in rule_result.triggers],
        "rationale": rule_result.rationale,
        "device_state_before": current["state"],
        "device_state_after": new_state["state"],
        "alert_id": alert["alert_id"] if alert else None,
    }
    audit_hash = audit_logger.write(audit_entry)

    return ExecutionResult(
        signal=signal,
        rule_result=rule_result,
        new_device_state=new_state,
        alert=alert,
        audit_hash=audit_hash,
        blocked_by_device_state=False,
    )
