# api/main.py
# FastAPI — exposes the signal ingestion + execution pipeline as a REST API.

import sys, os, time
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional

from engine.signal_schema import IncomingSignal, DecisionType
from engine.rule_engine import evaluate, RuleResult
from engine.explainer import explain
from execution.executor import execute
from execution import device_state, audit_logger, alert_queue
from config import APP_VERSION, LLM_MODEL

app = FastAPI(
    title="BHIV Governed Signal Execution Engine",
    description=(
        "Signal ingestion → deterministic governance → execution. "
        "Decisions are made by rules, not LLMs."
    ),
    version=APP_VERSION,
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ── Response schema ───────────────────────────────────────────────────────────

class TriggerOut(BaseModel):
    rule_id: str
    description: str
    measured_value: float
    threshold_value: float
    unit: str

class DeviceStateOut(BaseModel):
    device_id: str
    state: str
    since_utc: str
    last_signal_id: Optional[str]
    last_decision: Optional[str]
    manual_reset_required: bool

class AlertOut(BaseModel):
    alert_id: str
    priority: str
    paging_action: str
    raised_at_utc: str

class SignalResponse(BaseModel):
    """Full governed output — every field is meaningful, none are conversational."""
    signal_id: str
    signal_type: str
    device_id: str
    patient_id: str

    # ── Decision (made by rule engine, not LLM) ───────────────────────────
    decision: str
    flags: list[str]
    triggers: list[TriggerOut]
    rationale: str                  # system-generated, deterministic
    explanation: str                # LLM-generated, optional narrator

    # ── Execution outcomes ────────────────────────────────────────────────
    device_state: DeviceStateOut
    blocked_by_device_state: bool
    alert: Optional[AlertOut]
    audit_hash: str

    # ── Timing ───────────────────────────────────────────────────────────
    rule_eval_ms: float
    execution_ms: float
    llm_ms: float


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {
        "service": "BHIV Governed Signal Execution Engine",
        "version": APP_VERSION,
        "model": LLM_MODEL,
        "note": "Decisions are deterministic (rule engine). LLM is narrator only.",
    }


@app.post("/signal", response_model=SignalResponse)
def ingest_signal(signal: IncomingSignal):
    """
    Main pipeline endpoint.
    Accepts a structured signal, evaluates against BHIV rules,
    executes governance actions, returns full decision output.
    """
    # ── 1. Rule evaluation (deterministic) ───────────────────────────────────
    t0 = time.time()
    result = evaluate(signal)
    rule_ms = round((time.time() - t0) * 1000, 1)

    # ── 2. Execution ─────────────────────────────────────────────────────────
    t1 = time.time()
    exec_result = execute(signal, result)
    exec_ms = round((time.time() - t1) * 1000, 1)

    # ── 3. LLM explanation (optional, non-blocking) ───────────────────────────
    t2 = time.time()
    explanation = explain(signal, result) if not exec_result.blocked_by_device_state else (
        "Signal rejected — device is in BLOCKED state. Manual reset required."
    )
    llm_ms = round((time.time() - t2) * 1000, 1)

    return SignalResponse(
        signal_id=signal.signal_id,
        signal_type=signal.signal_type.value,
        device_id=signal.device_id,
        patient_id=signal.patient_id,
        decision=result.decision.value,
        flags=result.flags,
        triggers=[TriggerOut(**t.model_dump()) for t in result.triggers],
        rationale=result.rationale,
        explanation=explanation,
        device_state=DeviceStateOut(**exec_result.new_device_state),
        blocked_by_device_state=exec_result.blocked_by_device_state,
        alert=AlertOut(
            alert_id=exec_result.alert["alert_id"],
            priority=exec_result.alert["priority"],
            paging_action=exec_result.alert["paging_action"],
            raised_at_utc=exec_result.alert["raised_at_utc"],
        ) if exec_result.alert else None,
        audit_hash=exec_result.audit_hash,
        rule_eval_ms=rule_ms,
        execution_ms=exec_ms,
        llm_ms=llm_ms,
    )


@app.get("/devices")
def list_devices():
    """Return current state of all tracked HMI devices."""
    return device_state.all_states()


@app.post("/devices/{device_id}/reset")
def reset_device(device_id: str, operator_id: str = "unknown"):
    """Manually reset a BLOCKED device. Requires operator ID."""
    result = device_state.manual_reset(device_id, operator_id)
    if "error" in result:
        raise HTTPException(400, result["error"])
    audit_logger.write({
        "event": "MANUAL_RESET",
        "device_id": device_id,
        "operator_id": operator_id,
        "new_state": result["state"],
    })
    return result


@app.get("/alerts")
def list_alerts(unacknowledged_only: bool = False):
    """Return alert queue. Filter to unacknowledged only if needed."""
    alerts = alert_queue.get_unacknowledged() if unacknowledged_only else alert_queue.get_all()
    return {"count": len(alerts), "alerts": alerts}


@app.post("/alerts/{alert_id}/acknowledge")
def acknowledge_alert(alert_id: str, operator_id: str = "unknown"):
    """Acknowledge an alert."""
    result = alert_queue.acknowledge(alert_id, operator_id)
    if not result:
        raise HTTPException(404, f"Alert {alert_id} not found.")
    return result


@app.get("/audit")
def audit_log(limit: int = 50):
    """Return recent audit log entries."""
    return {"entries": audit_logger.read_recent(limit)}
