# engine/explainer.py
# LLM is used ONLY to explain decisions already made by the rule engine.
# It cannot change, override, or influence the decision.
# If LLM fails, the system continues normally — explanation is optional.

import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx
from engine.signal_schema import IncomingSignal, DecisionType
from engine.rule_engine import RuleResult
from config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, LLM_MODEL

_SYSTEM_PROMPT = """You are a clinical systems narrator for a BHIV HMI device governance engine.

A deterministic rule engine has already made a decision about an incoming biosignal.
Your job is to explain that decision clearly to a clinician — in 2–3 sentences.

Rules:
- Do NOT second-guess, override, or re-evaluate the decision.
- State what happened, why the rule triggered, and what the clinician should do next.
- Be precise and clinical. No hedging. No "I think" or "possibly".
- Reference the specific threshold values from the trigger data.
"""


def explain(signal: IncomingSignal, result: RuleResult) -> str:
    """
    Generate a plain-language explanation of the rule engine's decision.
    Returns empty string if LLM is unavailable — system continues without it.
    """
    if not OPENROUTER_API_KEY:
        return ""

    triggers_text = "\n".join([
        f"- Rule {t.rule_id}: measured {t.measured_value} {t.unit} "
        f"(threshold: {t.threshold_value} {t.unit})"
        for t in result.triggers
    ]) or "No threshold triggers — signal within normal range."

    prompt = f"""Signal received:
- Type: {signal.signal_type}
- Device: {signal.device_id}
- Patient: {signal.patient_id}

Rule engine decision: {result.decision.value}
Flags raised: {', '.join(result.flags) or 'None'}
Triggers:
{triggers_text}
System rationale: {result.rationale}

Explain this decision to the attending clinician in 2–3 sentences:"""

    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.post(
                OPENROUTER_BASE_URL,
                json={
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": _SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    "max_tokens": 200,
                    "temperature": 0.1,
                },
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/bhiv-execution",
                    "X-Title": "BHIV Execution Engine",
                },
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return ""   # Explanation is optional — never blocks execution
