# execution/device_state.py
# Device state machine. Tracks the current state of each HMI device.
# State transitions are governed by decision type — not user input.
# BLOCKED state requires explicit manual reset — it cannot transition automatically.

import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone
from engine.signal_schema import DecisionType
from config import (
    DEVICE_STATE_ACTIVE, DEVICE_STATE_ESCALATED,
    DEVICE_STATE_SUSPENDED, DEVICE_STATE_BLOCKED,
)

# In-memory state store: device_id → state record
# In production: replace with persistent DB
_device_states: dict[str, dict] = {}


# ── Valid state transitions ───────────────────────────────────────────────────
# Maps (current_state, decision) → new_state
# If a transition is not listed, state does not change.

_TRANSITIONS = {
    (DEVICE_STATE_ACTIVE,    DecisionType.ALLOW):    DEVICE_STATE_ACTIVE,
    (DEVICE_STATE_ACTIVE,    DecisionType.ESCALATE): DEVICE_STATE_ESCALATED,
    (DEVICE_STATE_ACTIVE,    DecisionType.SUSPEND):  DEVICE_STATE_SUSPENDED,
    (DEVICE_STATE_ACTIVE,    DecisionType.BLOCK):    DEVICE_STATE_BLOCKED,

    (DEVICE_STATE_ESCALATED, DecisionType.ALLOW):    DEVICE_STATE_ACTIVE,    # clears on next normal signal
    (DEVICE_STATE_ESCALATED, DecisionType.ESCALATE): DEVICE_STATE_ESCALATED,
    (DEVICE_STATE_ESCALATED, DecisionType.SUSPEND):  DEVICE_STATE_SUSPENDED,
    (DEVICE_STATE_ESCALATED, DecisionType.BLOCK):    DEVICE_STATE_BLOCKED,

    (DEVICE_STATE_SUSPENDED, DecisionType.ALLOW):    DEVICE_STATE_ACTIVE,    # auto-resumes on clean signal
    (DEVICE_STATE_SUSPENDED, DecisionType.ESCALATE): DEVICE_STATE_ESCALATED,
    (DEVICE_STATE_SUSPENDED, DecisionType.SUSPEND):  DEVICE_STATE_SUSPENDED,
    (DEVICE_STATE_SUSPENDED, DecisionType.BLOCK):    DEVICE_STATE_BLOCKED,

    # BLOCKED → no automatic transition. Manual reset only.
    (DEVICE_STATE_BLOCKED,   DecisionType.ALLOW):    DEVICE_STATE_BLOCKED,
    (DEVICE_STATE_BLOCKED,   DecisionType.ESCALATE): DEVICE_STATE_BLOCKED,
    (DEVICE_STATE_BLOCKED,   DecisionType.SUSPEND):  DEVICE_STATE_BLOCKED,
    (DEVICE_STATE_BLOCKED,   DecisionType.BLOCK):    DEVICE_STATE_BLOCKED,
}


def get_state(device_id: str) -> dict:
    """Return current state record for a device. Initialises to ACTIVE if unseen."""
    if device_id not in _device_states:
        _device_states[device_id] = {
            "device_id": device_id,
            "state": DEVICE_STATE_ACTIVE,
            "since_utc": datetime.now(timezone.utc).isoformat(),
            "last_signal_id": None,
            "last_decision": None,
            "manual_reset_required": False,
        }
    return _device_states[device_id]


def transition(device_id: str, decision: DecisionType, signal_id: str) -> dict:
    """
    Apply a decision to a device, transition its state if applicable.
    Returns the updated state record.
    """
    record = get_state(device_id)
    current = record["state"]
    new_state = _TRANSITIONS.get((current, decision), current)

    record["state"] = new_state
    record["last_signal_id"] = signal_id
    record["last_decision"] = decision.value
    record["manual_reset_required"] = (new_state == DEVICE_STATE_BLOCKED)

    if new_state != current:
        record["since_utc"] = datetime.now(timezone.utc).isoformat()

    _device_states[device_id] = record
    return record


def manual_reset(device_id: str, operator_id: str) -> dict:
    """
    Reset a BLOCKED device to ACTIVE. Requires operator identification.
    Only valid from BLOCKED state.
    """
    record = get_state(device_id)
    if record["state"] != DEVICE_STATE_BLOCKED:
        return {"error": f"Device {device_id} is not in BLOCKED state. Current state: {record['state']}"}

    record["state"] = DEVICE_STATE_ACTIVE
    record["since_utc"] = datetime.now(timezone.utc).isoformat()
    record["manual_reset_required"] = False
    record["last_decision"] = f"MANUAL_RESET by {operator_id}"
    _device_states[device_id] = record
    return record


def all_states() -> list[dict]:
    """Return all tracked device states."""
    return list(_device_states.values())
