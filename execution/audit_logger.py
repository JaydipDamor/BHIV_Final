# execution/audit_logger.py
# Append-only audit log. Every signal processed is logged here.
# In production: replace file write with immutable DB / cloud logging.

import json
import os
import hashlib
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone
from config import AUDIT_LOG_PATH

os.makedirs(os.path.dirname(AUDIT_LOG_PATH), exist_ok=True)


def _last_hash() -> str:
    """Read the hash of the last log entry for chain integrity."""
    if not os.path.exists(AUDIT_LOG_PATH):
        return "GENESIS"
    try:
        with open(AUDIT_LOG_PATH, "rb") as f:
            lines = f.read().splitlines()
        if not lines:
            return "GENESIS"
        last = json.loads(lines[-1])
        return last.get("entry_hash", "UNKNOWN")
    except Exception:
        return "UNKNOWN"


def write(entry: dict) -> str:
    """
    Append a log entry. Adds timestamp, previous hash, and entry hash.
    Returns the entry hash.
    """
    entry["logged_at_utc"] = datetime.now(timezone.utc).isoformat()
    entry["prev_hash"] = _last_hash()

    # Hash covers content + prev_hash for chain integrity
    content = json.dumps(entry, sort_keys=True, default=str)
    entry_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
    entry["entry_hash"] = entry_hash

    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")

    return entry_hash


def read_all() -> list[dict]:
    """Return all audit log entries."""
    if not os.path.exists(AUDIT_LOG_PATH):
        return []
    entries = []
    with open(AUDIT_LOG_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return entries


def read_recent(n: int = 50) -> list[dict]:
    """Return the n most recent log entries."""
    return read_all()[-n:]
