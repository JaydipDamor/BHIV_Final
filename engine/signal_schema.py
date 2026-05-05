# engine/signal_schema.py
# Defines typed signal input schemas. The system accepts structured signals,
# not natural language queries. This is what makes it a system component.

from pydantic import BaseModel, Field, field_validator
from typing import Optional, Literal
from enum import Enum


class SignalType(str, Enum):
    LFP            = "LFP"
    EMG            = "EMG"
    ACCEL          = "ACCEL"
    DEVICE_ALERT   = "DEVICE_ALERT"
    DRUG_DELIVERY  = "DRUG_DELIVERY"


# ── Individual signal payloads ────────────────────────────────────────────────

class LFPPayload(BaseModel):
    """Local Field Potential signal — from implanted HMI device."""
    beta_power_db: float = Field(..., description="Beta band power in dB (13–30 Hz)")
    gamma_power_db: Optional[float] = Field(None, description="Gamma band power in dB (30–100 Hz)")
    sqi: float = Field(..., ge=0.0, le=1.0, description="Signal Quality Index")
    channel: int = Field(1, description="Recording channel ID")


class EMGPayload(BaseModel):
    """Electromyography signal — tremor detection."""
    tremor_index_rms: float = Field(..., ge=0.0, description="Tremor RMS (3–7 Hz band)")
    sqi: float = Field(..., ge=0.0, le=1.0, description="Signal Quality Index")
    channel: int = Field(1)


class ACCELPayload(BaseModel):
    """Accelerometry signal — motion artifact and tremor."""
    resultant_ms2: float = Field(..., ge=0.0, description="Resultant vector magnitude in m/s²")
    sqi: float = Field(..., ge=0.0, le=1.0, description="Signal Quality Index")


class DeviceAlertPayload(BaseModel):
    """Hardware/firmware interlock alert from HMI device."""
    interlock_id: str = Field(..., description="Interlock identifier e.g. IL-1.1")
    trigger_value: float = Field(..., description="Measured value that triggered the alert")
    trigger_unit: str = Field(..., description="Unit of trigger_value e.g. mA, °C, V")


class DrugDeliveryPayload(BaseModel):
    """Drug delivery status signal."""
    current_rate_mg_hr: float = Field(..., ge=0.0, description="Current infusion rate mg/hr")
    cumulative_daily_mg: float = Field(..., ge=0.0, description="Total delivered today in mg")
    delivery_active: bool = Field(..., description="Whether pump is currently running")


# ── Unified signal envelope ───────────────────────────────────────────────────

class IncomingSignal(BaseModel):
    """
    The unified signal envelope. Every signal entering the engine
    must conform to this structure. No free text accepted.
    """
    signal_id: str = Field(..., description="Unique signal identifier (UUID)")
    signal_type: SignalType
    patient_id: str = Field(..., description="De-identified patient ID")
    device_id: str = Field(..., description="HMI device serial number")
    timestamp_utc: str = Field(..., description="ISO 8601 UTC timestamp")

    # Exactly one of these must be populated (matches signal_type)
    lfp:           Optional[LFPPayload]          = None
    emg:           Optional[EMGPayload]          = None
    accel:         Optional[ACCELPayload]        = None
    device_alert:  Optional[DeviceAlertPayload]  = None
    drug_delivery: Optional[DrugDeliveryPayload] = None

    @field_validator("signal_id")
    @classmethod
    def signal_id_nonempty(cls, v):
        if not v.strip():
            raise ValueError("signal_id cannot be empty")
        return v


# ── Decision types ────────────────────────────────────────────────────────────

class DecisionType(str, Enum):
    ALLOW    = "ALLOW"     # Signal within normal range, proceed
    ESCALATE = "ESCALATE"  # Threshold crossed, clinician alert required
    SUSPEND  = "SUSPEND"   # Halt drug delivery / closed-loop control
    BLOCK    = "BLOCK"     # Hard stop, manual reset required


# ── Rule trigger — what caused the decision ───────────────────────────────────

class RuleTrigger(BaseModel):
    rule_id: str
    description: str
    measured_value: float
    threshold_value: float
    unit: str
