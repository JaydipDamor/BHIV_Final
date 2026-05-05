# frontend/app.py
# BHIV Governed Signal Execution Engine — Operator Console
# Tabs: Signal Injector | Device States | Alert Queue | Audit Log

import streamlit as st
import requests
import uuid
from datetime import datetime, timezone
import sys, os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import BACKEND_URL

st.set_page_config(
    page_title="BHIV Execution Engine",
    page_icon="⬡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown("""
<style>
  .block-container { max-width: 1300px; padding-top: 1.2rem; }
  .decision-ALLOW    { background:#d1fae5; color:#065f46; padding:6px 14px; border-radius:4px; font-weight:700; font-family:monospace; font-size:1.1rem; }
  .decision-ESCALATE { background:#fef3c7; color:#92400e; padding:6px 14px; border-radius:4px; font-weight:700; font-family:monospace; font-size:1.1rem; }
  .decision-SUSPEND  { background:#fee2e2; color:#991b1b; padding:6px 14px; border-radius:4px; font-weight:700; font-family:monospace; font-size:1.1rem; }
  .decision-BLOCK    { background:#1f2937; color:#f9fafb; padding:6px 14px; border-radius:4px; font-weight:700; font-family:monospace; font-size:1.1rem; }
  .state-ACTIVE    { color:#059669; font-weight:700; font-family:monospace; }
  .state-ESCALATED { color:#d97706; font-weight:700; font-family:monospace; }
  .state-SUSPENDED { color:#dc2626; font-weight:700; font-family:monospace; }
  .state-BLOCKED   { color:#111827; font-weight:700; font-family:monospace; }
  .flag-badge { display:inline-block; background:#e5e7eb; border-radius:3px; padding:1px 7px; font-size:0.72rem; font-family:monospace; margin-right:4px; color:#374151; }
  .trigger-row { font-size:0.82rem; font-family:monospace; background:#f8f9fa; padding:6px 10px; border-left:3px solid #6b7280; margin-bottom:4px; }
  .audit-cell { font-size:0.75rem; font-family:monospace; }
  .explanation-box {
  background: #f0f9ff;
  color: #0f172a;
  border-left: 4px solid #0ea5e9;
  padding: 10px 14px;
  font-size: 0.9rem;
  line-height: 1.6;
  border-radius: 2px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
""", unsafe_allow_html=True)


def api(method, path, **kwargs):
    try:
        r = getattr(requests, method)(f"{BACKEND_URL}{path}", timeout=30, **kwargs)
        r.raise_for_status()
        return r.json(), None
    except requests.exceptions.ConnectionError:
        return None, "Cannot reach API. Is the backend running?"
    except Exception as e:
        return None, str(e)


# ── Header ────────────────────────────────────────────────────────────────────
st.markdown("## BHIV Governed Signal Execution Engine")
st.caption("Signal ingestion → deterministic governance → execution. Decisions are made by rules, not LLMs.")
st.divider()

tab1, tab2, tab3, tab4 = st.tabs(["Signal Injector", "Device States", "Alert Queue", "Audit Log"])


# ════════════════════════════════════════════════════════════════════════════
# TAB 1 — Signal Injector
# ════════════════════════════════════════════════════════════════════════════
with tab1:
    st.markdown("### Inject a Signal")
    st.caption("Submit a structured biosignal to the governance engine. The rule engine decides — deterministically.")

    col_form, col_result = st.columns([1, 1], gap="large")

    with col_form:
        device_id  = st.text_input("Device ID", value="HMI-DEV-001")
        patient_id = st.text_input("Patient ID (de-identified)", value="PT-0042")
        sig_type   = st.selectbox("Signal Type", ["LFP", "EMG", "ACCEL", "DEVICE_ALERT", "DRUG_DELIVERY"])

        payload = {}

        if sig_type == "LFP":
            st.markdown("**LFP Parameters**")
            beta = st.slider("Beta Power (dB)", 0.0, 70.0, 28.0, 0.5,
                             help="Alert >35 dB | Suspend >50 dB")
            sqi  = st.slider("Signal Quality Index (SQI)", 0.0, 1.0, 0.92, 0.01)
            payload = {"beta_power_db": beta, "sqi": sqi, "channel": 1}
            st.info(f"Threshold reference: ESCALATE >35 dB | SUSPEND >50 dB")

        elif sig_type == "EMG":
            st.markdown("**EMG Parameters**")
            tremor = st.slider("Tremor Index (RMS)", 0.0, 1.2, 0.35, 0.01,
                               help="Alert >0.6 | Block >0.9")
            sqi    = st.slider("Signal Quality Index (SQI)", 0.0, 1.0, 0.88, 0.01)
            payload = {"tremor_index_rms": tremor, "sqi": sqi, "channel": 1}
            st.info("Threshold reference: ESCALATE >0.6 | BLOCK >0.9")

        elif sig_type == "ACCEL":
            st.markdown("**Accelerometry Parameters**")
            res = st.slider("Resultant Acceleration (m/s²)", 0.0, 6.0, 1.2, 0.1,
                            help="Alert >2.5 | Suspend >4.0")
            sqi = st.slider("Signal Quality Index (SQI)", 0.0, 1.0, 0.90, 0.01)
            payload = {"resultant_ms2": res, "sqi": sqi}
            st.info("Threshold reference: ESCALATE >2.5 | SUSPEND >4.0 m/s²")

        elif sig_type == "DEVICE_ALERT":
            st.markdown("**Device Interlock Alert**")
            iid = st.selectbox("Interlock ID", ["IL-1.1", "IL-1.2", "IL-1.3", "IL-1.4",
                                                "IL-2.1", "IL-2.2", "IL-2.3", "IL-2.4"])
            tval  = st.number_input("Trigger Value", value=7.2)
            tunit = st.text_input("Trigger Unit", value="mA")
            payload = {"interlock_id": iid, "trigger_value": tval, "trigger_unit": tunit}

        elif sig_type == "DRUG_DELIVERY":
            st.markdown("**Drug Delivery Parameters**")
            rate  = st.slider("Current Rate (mg/hr)", 0.0, 12.0, 3.0, 0.1)
            daily = st.slider("Cumulative Daily Dose (mg)", 0.0, 110.0, 45.0, 1.0)
            active = st.checkbox("Delivery Active", value=True)
            payload = {"current_rate_mg_hr": rate, "cumulative_daily_mg": daily, "delivery_active": active}
            st.info("Threshold reference: WARN ≥90 mg | BLOCK ≥100 mg | MAX RATE 8 mg/hr")

        # Quick presets
        st.divider()
        st.markdown("**Quick presets**")
        pcols = st.columns(3)
        if pcols[0].button("Normal LFP", use_container_width=True):
            st.session_state["preset"] = {"type": "LFP", "beta_power_db": 22.0, "sqi": 0.95}
        if pcols[1].button("Critical EMG", use_container_width=True):
            st.session_state["preset"] = {"type": "EMG", "tremor_index_rms": 0.95, "sqi": 0.85}
        if pcols[2].button("IL-1.1 Overcurrent", use_container_width=True):
            st.session_state["preset"] = {"type": "DEVICE_ALERT", "interlock_id": "IL-1.1",
                                          "trigger_value": 7.2, "trigger_unit": "mA"}

        submit = st.button("Submit Signal →", type="primary", use_container_width=True)

    # ── Result panel ──────────────────────────────────────────────────────────
    with col_result:
        if submit or "preset" in st.session_state:
            # Handle preset overrides
            if "preset" in st.session_state:
                p = st.session_state.pop("preset")
                sig_type = p.pop("type")
                payload  = p

            signal_body = {
                "signal_id": str(uuid.uuid4()),
                "signal_type": sig_type,
                "patient_id": patient_id,
                "device_id": device_id,
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                sig_type.lower(): payload,
            }

            with st.spinner("Evaluating signal..."):
                data, err = api("post", "/signal", json=signal_body)

            if err:
                st.error(err)
            else:
                decision = data["decision"]

                # Decision badge
                st.markdown(f'<span class="decision-{decision}">{decision}</span>', unsafe_allow_html=True)
                st.markdown("")

                if data["blocked_by_device_state"]:
                    st.error("Signal rejected — device is in BLOCKED state. Manual reset required.")
                else:
                    # Device state
                    ds = data["device_state"]
                    state_class = f"state-{ds['state']}"
                    st.markdown(f"Device state: <span class='{state_class}'>{ds['state']}</span>", unsafe_allow_html=True)
                    if ds["manual_reset_required"]:
                        st.error("⚠ Manual reset required before device can process new signals.")

                    # Flags
                    flags = data.get("flags", [])
                    if flags:
                        st.markdown("**Flags:** " + " ".join(f'<span class="flag-badge">{f}</span>' for f in flags), unsafe_allow_html=True)

                    # Triggers
                    if data["triggers"]:
                        st.markdown("**Rule triggers:**")
                        for t in data["triggers"]:
                            st.markdown(
                                f'<div class="trigger-row">'
                                f'{t["rule_id"]} — {t["description"]}<br>'
                                f'measured: <b>{t["measured_value"]} {t["unit"]}</b> | '
                                f'threshold: <b>{t["threshold_value"]} {t["unit"]}</b>'
                                f'</div>',
                                unsafe_allow_html=True,
                            )

                    # Alert
                    if data["alert"]:
                        a = data["alert"]
                        st.warning(f"Alert raised: **{a['alert_id']}** | Priority: **{a['priority']}** | Action: **{a['paging_action']}**")

                    # Rationale (deterministic)
                    st.markdown("**System rationale:**")
                    st.markdown(f"> {data['rationale']}")

                    # Explanation (LLM narrator)
                    if data.get("explanation"):
                        st.markdown("**Clinical explanation (LLM):**")
                        st.markdown(f'<div class="explanation-box">{data["explanation"]}</div>', unsafe_allow_html=True)

                # Timing
                st.caption(
                    f"rule: {data['rule_eval_ms']} ms | "
                    f"exec: {data['execution_ms']} ms | "
                    f"llm: {data['llm_ms']} ms | "
                    f"audit: `{data['audit_hash']}`"
                )


# ════════════════════════════════════════════════════════════════════════════
# TAB 2 — Device States
# ════════════════════════════════════════════════════════════════════════════
with tab2:
    st.markdown("### Device State Machine")
    st.caption("Current state of all tracked HMI devices. BLOCKED devices require manual reset.")

    if st.button("Refresh", key="refresh_devices"):
        pass

    data, err = api("get", "/devices")
    if err:
        st.error(err)
    elif not data:
        st.info("No devices tracked yet. Submit a signal to register a device.")
    else:
        for dev in data:
            state = dev["state"]
            c1, c2, c3, c4 = st.columns([2, 2, 3, 2])
            c1.markdown(f"**{dev['device_id']}**")
            c2.markdown(f'<span class="state-{state}">{state}</span>', unsafe_allow_html=True)
            c3.caption(f"Since: {dev['since_utc'][:19].replace('T', ' ')} UTC")

            if state == "BLOCKED":
                op_id = c4.text_input("Operator ID", key=f"op_{dev['device_id']}", placeholder="your-id")
                if c4.button("Manual Reset", key=f"rst_{dev['device_id']}", type="primary"):
                    r, e = api("post", f"/devices/{dev['device_id']}/reset", params={"operator_id": op_id or "unknown"})
                    if e:
                        st.error(e)
                    else:
                        st.success(f"Device {dev['device_id']} reset to ACTIVE.")
                        st.rerun()
            st.divider()


# ════════════════════════════════════════════════════════════════════════════
# TAB 3 — Alert Queue
# ════════════════════════════════════════════════════════════════════════════
with tab3:
    st.markdown("### Alert Queue")
    st.caption("Alerts generated by ESCALATE / SUSPEND / BLOCK decisions. Downstream consumers (clinician paging, dashboards) read from here.")

    col_a, col_b = st.columns([1, 1])
    unack_only = col_a.checkbox("Unacknowledged only", value=True)
    if col_b.button("Refresh alerts"):
        pass

    data, err = api("get", "/alerts", params={"unacknowledged_only": str(unack_only).lower()})
    if err:
        st.error(err)
    elif not data or data["count"] == 0:
        st.info("No alerts in queue.")
    else:
        st.caption(f"{data['count']} alert(s)")
        for alert in data["alerts"]:
            priority_color = {"P0": "🔴", "P1": "🟠", "P2": "🟡"}.get(alert["priority"], "⚪")
            ack = alert.get("acknowledged", False)

            with st.expander(
                f"{priority_color} {alert['alert_id']} | {alert['decision']} | {alert['device_id']} | {alert['raised_at_utc'][:19]} UTC {'✓' if ack else ''}",
                expanded=not ack,
            ):
                c1, c2 = st.columns(2)
                c1.markdown(f"**Priority:** {alert['priority']}")
                c1.markdown(f"**Action:** `{alert['paging_action']}`")
                c1.markdown(f"**Device:** {alert['device_id']}")
                c1.markdown(f"**Patient:** {alert['patient_id']}")
                c2.markdown(f"**Flags:** {' '.join(alert['flags']) or '—'}")
                c2.markdown(f"**Signal ID:** `{alert['signal_id']}`")
                st.markdown(f"**Rationale:** {alert['rationale']}")

                if not ack:
                    op = st.text_input("Your operator ID", key=f"ack_op_{alert['alert_id']}", placeholder="clinician-001")
                    if st.button("Acknowledge", key=f"ack_{alert['alert_id']}"):
                        r, e = api("post", f"/alerts/{alert['alert_id']}/acknowledge",
                                   params={"operator_id": op or "unknown"})
                        if e:
                            st.error(e)
                        else:
                            st.success("Acknowledged.")
                            st.rerun()
                else:
                    st.success(f"Acknowledged by {alert['acknowledged_by']} at {alert['acknowledged_at'][:19]} UTC")


# ════════════════════════════════════════════════════════════════════════════
# TAB 4 — Audit Log
# ════════════════════════════════════════════════════════════════════════════
with tab4:
    st.markdown("### Audit Log")
    st.caption("Append-only. Every signal processed is logged here with cryptographic hash chain.")

    limit = st.slider("Show last N entries", 10, 200, 50)
    if st.button("Refresh log"):
        pass

    data, err = api("get", "/audit", params={"limit": limit})
    if err:
        st.error(err)
    elif not data or not data["entries"]:
        st.info("No audit log entries yet.")
    else:
        entries = list(reversed(data["entries"]))
        for e in entries:
            decision = e.get("decision", e.get("event", "—"))
            dclass = f"decision-{decision}" if decision in ("ALLOW","ESCALATE","SUSPEND","BLOCK","REJECTED") else ""
            with st.expander(
                f"{e.get('logged_at_utc', '')[:19]} | {e.get('event','—')} | {e.get('device_id','—')} | "
                f"{decision} | hash: {e.get('entry_hash','—')}",
                expanded=False,
            ):
                st.json(e)
