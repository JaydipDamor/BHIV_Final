# REVIEW_PACKET.md
## BHIV Governed Signal Execution Engine — Task 3 (Final)

---

## 1. What Changed from Task 2 — and Why

Task 2 was penalised for being "declarative, not enforced." This is a precise and correct critique.

A flag that exists but causes nothing is documentation, not governance. This system fixes that.

| Task 2 | Task 3 |
|---|---|
| Text query → RAG → answer | Structured signal → rule engine → action |
| Confidence from retrieval scores | No confidence score — decisions are deterministic |
| Flags raised but nothing happens | Every decision fires real downstream actions |
| LLM makes or informs decisions | LLM is narrator only — rules make decisions |
| Standalone answer tool | System component with defined inputs, outputs, and consumers |

---

## 2. Architecture — What Is This System Component

```
[Signal Source]           Structured JSON signal (LFP, EMG, ACCEL, DEVICE_ALERT, DRUG_DELIVERY)
      │
      ▼
[Rule Engine]             Deterministic evaluation against BHIV thresholds
      │                   No LLM. No randomness. Same input → same output. Always.
      │
      ▼
[Decision]                Typed enum: ALLOW | ESCALATE | SUSPEND | BLOCK
      │
      ├──→ [Device State Machine]    State transitions: ACTIVE → ESCALATED → SUSPENDED → BLOCKED
      │                              BLOCKED requires manual reset — cannot auto-recover
      │
      ├──→ [Alert Queue]             ESCALATE/SUSPEND/BLOCK push prioritised alerts (P0/P1/P2)
      │                              Downstream consumers (paging systems, dashboards) read here
      │
      ├──→ [Audit Log]               Append-only, hash-chained. Every signal logged. Always.
      │
      └──→ [LLM Explainer]           Optional. Narrates the decision in clinical language.
                                     Cannot change, delay, or block the decision.
```

**Where this sits in a real BHIV system:**
- Upstream: HMI device firmware, biosignal acquisition pipeline (BioAcq-9000)
- Downstream: Clinician paging (PagerDuty), HMI device control loop, EHR audit trail, drug delivery pump controller

---

## 3. What "Enforced Governance" Means Here

Task 2 had flags. This system has consequences.

| Decision | What actually happens |
|---|---|
| `ALLOW` | Signal logged. Device state unchanged. No alert. |
| `ESCALATE` | Signal logged. Device state → ESCALATED. P2 alert pushed. Clinician notified. |
| `SUSPEND` | Signal logged. Device state → SUSPENDED. P1 alert pushed. Closed-loop control halted. |
| `BLOCK` | Signal logged. Device state → BLOCKED. P0 alert pushed. Device locked. Manual reset required. Subsequent signals rejected until reset. |

This is what enforced means: the decision has consequences that are executed immediately and cannot be bypassed by the next signal.

---

## 4. The Rule Engine Is Intentionally Dumb

This is a design choice, not a limitation.

The rule engine is a set of if-statements derived directly from the BHIV clinical trial protocol, HMI safety interlock specification, and biosignal processing guidelines. It has no ML, no probabilistic reasoning, and no LLM.

Why:
- **Determinism is required.** IEC 62304 and 21 CFR Part 11 require that clinical software produces consistent, reproducible outputs. A model that "usually" makes the right call is not acceptable here.
- **Auditability.** Every decision must be explainable by pointing to a specific rule and a specific measured value. "The model said so" is not an audit trail.
- **Safety.** The rule engine cannot hallucinate. It cannot be confused by ambiguous inputs. It evaluates what it receives against defined thresholds and emits a typed decision.

The LLM exists to explain decisions to clinicians in plain language — not to make them.

---

## 5. The LLM Role — Precisely Defined

The LLM (via OpenRouter) is called after the rule engine has already decided. Its only job is to produce a 2–3 sentence clinical explanation of what happened and what the clinician should do.

Critically:
- If the LLM fails, times out, or is unavailable: the system continues normally. Explanation is `""`. The decision, execution, and audit log are unaffected.
- The LLM cannot modify the decision, re-evaluate thresholds, or influence device state.
- The LLM output is labelled "Clinical explanation (LLM)" — clearly separated from "System rationale" which is deterministic.

---

## 6. Signal Types and Rule Coverage

| Signal Type | Source | Rules Applied |
|---|---|---|
| `LFP` | Implanted HMI electrode | Beta power > 35 dB → ESCALATE, > 50 dB → SUSPEND, SQI check |
| `EMG` | Surface electrode | Tremor > 0.6 RMS → ESCALATE, > 0.9 RMS → BLOCK, SQI check |
| `ACCEL` | MEMS accelerometer | Resultant > 2.5 m/s² → ESCALATE, > 4.0 → SUSPEND, SQI check |
| `DEVICE_ALERT` | HMI firmware | IL-1.1 to IL-2.4 mapped to BLOCK/SUSPEND/ESCALATE per spec |
| `DRUG_DELIVERY` | Pump controller | ≥ 90 mg daily → ESCALATE, ≥ 100 mg → BLOCK, rate > 8 mg/hr → BLOCK |

All thresholds are sourced from: `clinical_trial_protocol.md`, `hmi_safety_interlocks.md`, `biosignal_processing_guidelines.md`.

---

## 7. What Is Still Missing (Honest)

This is a demonstration system. To be production-ready:

- **Persistent storage:** Device state and alert queue are in-memory. A real system needs a database with replication and failover.
- **Authentication:** No operator identity verification. Real system needs SSO + role-based access (clinician vs engineer vs admin).
- **Hardware integration:** Signal ingestion is via REST API. Real system would consume from a message bus (Kafka, MQTT) directly connected to the HMI device.
- **Model validation:** Rule thresholds are taken from the synthetic protocol documents. Real deployment requires clinical validation against patient data and IRB approval.
- **IEC 62304 compliance:** Full software lifecycle documentation, V&V testing, risk management file.
- **Real-time streaming:** Current system is request-response. Real biosignal processing requires a streaming pipeline (e.g. 1000 Hz LFP → Kafka → rule engine → sub-10ms decision).

These are not excuses. They are the honest next steps for a real deployment.

---

## 8. Setup

```bash
pip install -r requirements.txt
cp .env.example .env    # Add OPENROUTER_API_KEY (optional — only for explanations)

# Terminal 1
uvicorn api.main:app --reload --port 8000

# Terminal 2
streamlit run frontend/app.py
```

Open: http://localhost:8501

---

## 9. Repository Structure

```
bhiv-execution/
├── REVIEW_PACKET.md
├── README.md
├── config.py                        ← All thresholds and settings (single source of truth)
├── engine/
│   ├── signal_schema.py             ← Typed signal input + decision schemas (Pydantic)
│   ├── rule_engine.py               ← Deterministic rule evaluation (no LLM)
│   └── explainer.py                 ← LLM narrator (optional, non-blocking)
├── execution/
│   ├── device_state.py              ← Device state machine (ACTIVE/ESCALATED/SUSPENDED/BLOCKED)
│   ├── audit_logger.py              ← Append-only, hash-chained audit log
│   ├── alert_queue.py               ← In-memory alert queue with priority and acknowledgment
│   └── executor.py                  ← Coordinates execution of all actions after decision
├── api/
│   └── main.py                      ← FastAPI: /signal, /devices, /alerts, /audit
├── frontend/
│   └── app.py                       ← Streamlit: Signal Injector, Device States, Alert Queue, Audit Log
├── data/
│   └── signal_samples/
│       └── test_signals.json        ← Sample signals covering all decision paths
├── requirements.txt
├── .env.example
├── Makefile
└── .gitignore
```
