# execution/alert_queue.py
# In-memory alert queue. ESCALATE/SUSPEND/BLOCK decisions push alerts here.
# Downstream consumers (clinician dashboard, paging system) poll this queue.
# In production: replace with Redis pub/sub, PagerDuty webhook, or message bus.

import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone
from collections import deque
from engine.signal_schema import DecisionType
from config import ALERT_QUEUE_MAX

_queue: deque = deque(maxlen=ALERT_QUEUE_MAX)

# Priority mapping — drives paging urgency in production
_PRIORITY = {
    DecisionType.ESCALATE: "P2",
    DecisionType.SUSPEND:  "P1",
    DecisionType.BLOCK:    "P0",
    DecisionType.ALLOW:    None,   # no alert for ALLOW
}

_PAGING_ACTION = {
    "P0": "PAGE_ONCALL_IMMEDIATELY",
    "P1": "ALERT_CLINICIAN",
    "P2": "NOTIFY_CLINICIAN",
}


def push(
    signal_id: str,
    device_id: str,
    patient_id: str,
    decision: DecisionType,
    flags: list[str],
    rationale: str,
) -> dict | None:
    """
    Push an alert to the queue if the decision warrants one.
    Returns the alert record, or None for ALLOW decisions.
    """
    priority = _PRIORITY.get(decision)
    if priority is None:
        return None

    alert = {
        "alert_id": f"ALT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')[:18]}",
        "signal_id": signal_id,
        "device_id": device_id,
        "patient_id": patient_id,
        "decision": decision.value,
        "priority": priority,
        "paging_action": _PAGING_ACTION[priority],
        "flags": flags,
        "rationale": rationale,
        "raised_at_utc": datetime.now(timezone.utc).isoformat(),
        "acknowledged": False,
        "acknowledged_by": None,
        "acknowledged_at": None,
    }
    _queue.appendleft(alert)
    return alert


def acknowledge(alert_id: str, operator_id: str) -> dict | None:
    """Mark an alert as acknowledged by a clinician/operator."""
    for alert in _queue:
        if alert["alert_id"] == alert_id:
            alert["acknowledged"] = True
            alert["acknowledged_by"] = operator_id
            alert["acknowledged_at"] = datetime.now(timezone.utc).isoformat()
            return alert
    return None


def get_all() -> list[dict]:
    return list(_queue)


def get_unacknowledged() -> list[dict]:
    return [a for a in _queue if not a["acknowledged"]]


def clear() -> int:
    count = len(_queue)
    _queue.clear()
    return count
