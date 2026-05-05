# BHIV Governed Signal Execution Engine

> *Keep it simple. Keep it deterministic. Make it real.*

A governed signal processing engine for BHIV (Biotech / HMI) systems. Accepts structured biosignals, evaluates them against deterministic rules, and executes downstream actions — device state transitions, alerts, audit logging.

**Decisions are made by rules, not LLMs.**

---

## Architecture

```
Structured Signal (JSON)
         │
         ▼
   Rule Engine          ← deterministic, no LLM, same input = same output
         │
         ▼
   Decision             ← ALLOW | ESCALATE | SUSPEND | BLOCK
         │
   ┌─────┼──────────────┐
   ▼     ▼              ▼
Device  Alert        Audit Log
State   Queue        (append-only,
Machine (P0/P1/P2)    hash-chained)
         │
         ▼
   LLM Explainer     ← optional narrator, cannot influence decision
```

---

## Signal types supported

| Type | Key metric | Thresholds |
|---|---|---|
| `LFP` | Beta power (dB) | >35 → ESCALATE, >50 → SUSPEND |
| `EMG` | Tremor index (RMS) | >0.6 → ESCALATE, >0.9 → BLOCK |
| `ACCEL` | Resultant (m/s²) | >2.5 → ESCALATE, >4.0 → SUSPEND |
| `DEVICE_ALERT` | Interlock ID | IL-1.1→BLOCK, IL-1.2→SUSPEND, IL-1.3→ESCALATE… |
| `DRUG_DELIVERY` | Daily dose / rate | ≥90mg → ESCALATE, ≥100mg → BLOCK, >8mg/hr → BLOCK |

All thresholds from: BHIV-CT-001, BHIV-HMI-SAFETY-001, BHIV-SIG-003.

---

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # OPENROUTER_API_KEY optional (only for LLM explanations)

# Terminal 1 — Backend
uvicorn api.main:app --reload --port 8000

# Terminal 2 — Frontend
streamlit run frontend/app.py
```

Open: http://localhost:8501

---

## API

### `POST /signal`
Submit a structured signal. Returns decision + execution outcomes.

```json
{
  "signal_id": "uuid",
  "signal_type": "LFP",
  "patient_id": "PT-0042",
  "device_id": "HMI-DEV-001",
  "timestamp_utc": "2024-06-01T10:00:00Z",
  "lfp": { "beta_power_db": 53.0, "sqi": 0.88, "channel": 1 }
}
```

Response:
```json
{
  "decision": "SUSPEND",
  "flags": ["CRITICAL_MOTOR_SIGNAL"],
  "triggers": [{ "rule_id": "LFP-SUSPEND", "measured_value": 53.0, "threshold_value": 50.0, "unit": "dB" }],
  "rationale": "Beta power 53.0 dB exceeds critical threshold 50.0 dB...",
  "explanation": "...(LLM narrator)...",
  "device_state": { "state": "SUSPENDED", "manual_reset_required": false },
  "alert": { "priority": "P1", "paging_action": "ALERT_CLINICIAN" },
  "audit_hash": "a3f8c12d"
}
```

### `GET /devices` — All device states
### `POST /devices/{id}/reset` — Manual reset for BLOCKED device
### `GET /alerts` — Alert queue
### `POST /alerts/{id}/acknowledge` — Clinician acknowledgment
### `GET /audit` — Audit log

---

## See also

→ **[REVIEW_PACKET.md](./REVIEW_PACKET.md)** — Architecture rationale, design decisions, honest gap assessment.
