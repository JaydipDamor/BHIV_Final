# config.py
# Single source of truth for all thresholds, paths, and settings.
# All rule engine decisions derive from constants defined here.

import os
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────────────────────
#  LFP Thresholds (from clinical_trial_protocol.md + biosignal_processing_guidelines.md)
# ─────────────────────────────────────────────────────────────
LFP_ESCALATE_DB   = 35.0   # beta power > 35 dB → ESCALATE
LFP_SUSPEND_DB    = 50.0   # beta power > 50 dB → SUSPEND

# ─────────────────────────────────────────────────────────────
#  EMG Thresholds
# ─────────────────────────────────────────────────────────────
EMG_ESCALATE_RMS  = 0.6    # tremor index > 0.6 → ESCALATE
EMG_BLOCK_RMS     = 0.9    # tremor index > 0.9 → BLOCK + SUSPEND drug delivery

# ─────────────────────────────────────────────────────────────
#  ACCEL Thresholds
# ─────────────────────────────────────────────────────────────
ACCEL_ESCALATE_MS2 = 2.5   # resultant > 2.5 m/s² → ESCALATE
ACCEL_SUSPEND_MS2  = 4.0   # resultant > 4.0 m/s² → SUSPEND

# ─────────────────────────────────────────────────────────────
#  Drug Delivery Limits (from clinical_trial_protocol.md)
# ─────────────────────────────────────────────────────────────
DRUG_WARN_MG       = 90.0  # daily dose warn at 90mg
DRUG_HARD_STOP_MG  = 100.0 # daily dose hard stop at 100mg
DRUG_MAX_RATE_MG_HR = 8.0  # max adaptive rate
DRUG_MIN_RATE_MG_HR = 1.0  # min adaptive rate

# ─────────────────────────────────────────────────────────────
#  Hardware Interlock Limits (from hmi_safety_interlocks.md)
# ─────────────────────────────────────────────────────────────
INTERLOCK_MAX_CURRENT_MA      = 6.0     # IL-1.1
INTERLOCK_MAX_CHARGE_UC_CM2   = 30.0   # IL-1.2
INTERLOCK_MIN_BATTERY_V       = 3.2    # IL-1.3
INTERLOCK_MAX_TEMP_C          = 41.0   # IL-1.4

# ─────────────────────────────────────────────────────────────
#  Signal Quality
# ─────────────────────────────────────────────────────────────
SQI_ACCEPTABLE    = 0.70   # below → flag SIGNAL_QUALITY_LOW
SQI_REJECT        = 0.50   # below → reject signal entirely

# ─────────────────────────────────────────────────────────────
#  Device State Machine — valid states
# ─────────────────────────────────────────────────────────────
DEVICE_STATE_ACTIVE    = "ACTIVE"
DEVICE_STATE_ESCALATED = "ESCALATED"
DEVICE_STATE_SUSPENDED = "SUSPENDED"
DEVICE_STATE_BLOCKED   = "BLOCKED"   # requires manual reset

# ─────────────────────────────────────────────────────────────
#  Execution
# ─────────────────────────────────────────────────────────────
AUDIT_LOG_PATH    = "./data/audit_logs/audit.jsonl"
ALERT_QUEUE_MAX   = 500    # max in-memory alerts retained

# ─────────────────────────────────────────────────────────────
#  LLM — OpenRouter (explainer only, not decision-maker)
# ─────────────────────────────────────────────────────────────
OPENROUTER_API_KEY  = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1/chat/completions"
LLM_MODEL           = os.getenv("LLM_MODEL", "mistralai/mistral-7b-instruct")

# ─────────────────────────────────────────────────────────────
#  App
# ─────────────────────────────────────────────────────────────
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
APP_VERSION = "1.0.0"
