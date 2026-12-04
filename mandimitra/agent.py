import json
import os
import urllib.request
from datetime import datetime, timezone
from . import nlu, planner, i18n

LYZR_CHAT_URL = os.getenv("MM_LYZR_CHAT_URL", "https://agent-prod.studio.lyzr.ai/v3/inference/chat/")
LYZR_API_KEY = os.getenv("MM_LYZR_API_KEY", "")
LYZR_AGENT_ID = os.getenv("MM_LYZR_AGENT_ID", "")

# In-memory multi-turn case store keyed by session_id (stateless when session_id is omitted)
_CASES: dict[str, dict] = {}


def _now():
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


def _lyzr_chat(message: str, session_id: str, user_id: str = "demo_farmer") -> str | None:
    """Calls Lyzr Agent Studio v3 inference API when configured; returns None on failure."""
    api_key = os.getenv("MM_LYZR_API_KEY", LYZR_API_KEY)
    agent_id = os.getenv("MM_LYZR_AGENT_ID", LYZR_AGENT_ID)
    if not (api_key and agent_id):
        return None
    payload = json.dumps({
        "user_id": user_id,
        "agent_id": agent_id,
        "session_id": session_id,
        "message": message,
    }).encode("utf-8")
    req = urllib.request.Request(
        LYZR_CHAT_URL,
        data=payload,
        headers={"Content-Type": "application/json", "x-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("response") or data.get("message")


def _extract_with_lyzr(text: str, session_id: str, trace: list) -> dict:
    """Fallback NLU via Lyzr when local rules miss messy/code-mixed speech."""
    prompt = (
        "Extract JSON only with keys: crop (tomato|onion|potato|chilli|null), "
        "qty (number in quintals or null), ready_in_days (int, default 0), "
        "location (town name or null). Input: " + text
    )
    try:
        raw = _lyzr_chat(prompt, session_id=session_id)
        if not raw:
            return {}
        start, end = raw.find("{"), raw.rfind("}")
        if start != -1 and end != -1:
            parsed = json.loads(raw[start : end + 1])
            trace.append({"t": _now(), "step": "lyzr_nlu", "status": "ok", "detail": f"Lyzr extracted {parsed}"})
            return parsed
    except Exception as exc:
        trace.append({
            "t": _now(),
            "step": "failure_recovery",
            "status": "recovered",
            "detail": f"Lyzr NLU unavailable ({type(exc).__name__}); fell back to local parser.",
        })
    return {}


def run_turn(text: str, language: str = "en", trader_quote=None, debt=None, session_id: str | None = None, demo: bool = True):
    """Bounded Agentic Orchestrator: Plan -> Memory -> Tools -> Guardrail -> Synthesis."""
    trace = []
    case = dict(_CASES.get(session_id, {})) if session_id else {}

    # 1. Parse current turn & merge with Case Memory
    p = nlu.parse(text)
    trace.append({"t": _now(), "step": "tool:nlu_parse", "status": "ok", "detail": f"Parsed {p}"})

    missing = [k for k in ("crop", "qty", "location") if not (p.get(k) or case.get(k))]
    if missing and os.getenv("MM_LYZR_API_KEY", LYZR_API_KEY):
        lyzr_p = _extract_with_lyzr(text, session_id or "stateless", trace)
        for k in ("crop", "qty", "location", "ready_in_days"):
            if not p.get(k) and lyzr_p.get(k) is not None:
                p[k] = lyzr_p[k]

    # Merge into case memory
    merged = {
        "crop": p.get("crop") or case.get("crop"),
        "qty": p.get("qty") or case.get("qty"),
        "location": p.get("location") or case.get("location"),
        "ready_in_days": p.get("ready_in_days") if p.get("ready_in_days") else case.get("ready_in_days", 0),
        "trader_quote": trader_quote if trader_quote is not None else case.get("trader_quote"),
        "debt": debt if debt is not None else case.get("debt"),
    }
    if session_id:
        _CASES[session_id] = merged
        trace.append({"t": _now(), "step": "case_memory", "status": "ok", "detail": f"Session {session_id}: {merged}"})

    # 2. Check if critical slots are still missing -> ask targeted follow-up
    still_missing = [k for k in ("crop", "qty", "location") if not merged.get(k)]
    if still_missing:
        trace.append({"t": _now(), "step": "plan", "status": "needs_info", "detail": f"Missing {still_missing}; asking farmer."})
        return {
            "needs_more_info": True,
            "reply": i18n.need(language),
            "parsed": merged,
            "case_memory": merged,
            "agent_trace": trace,
        }

    # 3. Execute deterministic financial & forecasting tools
    trace.append({"t": _now(), "step": "tool:forecast_and_netvalue", "status": "running", "detail": "Running seasonal quantile forecast, spoilage curve, and debt math."})
    res = planner.advise(merged, "", demo=demo)
    if "error" in res:
        trace.append({"t": _now(), "step": "failure_recovery", "status": "fallback", "detail": f"Planner returned {res['error']}; routing to human callback."})
        return {
            "needs_more_info": True,
            "reply": i18n.nodata(language),
            "error": res["error"],
            "case_memory": merged,
            "agent_trace": trace,
        }

    # 4. Guardrail check: never auto-book without explicit farmer confirmation
    trace.append({
        "t": _now(),
        "step": "guardrail:human_approval",
        "status": "enforced",
        "detail": f"Recommended '{res['recommendation']['action']}'. External booking locked until explicit farmer 'YES'.",
    })

    # 5. Synthesize reply (deterministic template, optionally refined by Lyzr when enabled)
    reply = i18n.render(res, language)
    if os.getenv("MM_LYZR_API_KEY", LYZR_API_KEY):
        try:
            synth_prompt = (
                f"Rephrase this farm selling advice warmly in {language} in under 2 short sentences. "
                f"Do NOT change any numbers or rupees: {reply}"
            )
            lyzr_reply = _lyzr_chat(synth_prompt, session_id=session_id or "stateless")
            if lyzr_reply:
                reply = lyzr_reply.strip()
                trace.append({"t": _now(), "step": "lyzr_synthesis", "status": "ok", "detail": "Response phrased by Lyzr Agent."})
        except Exception as exc:
            trace.append({
                "t": _now(),
                "step": "failure_recovery",
                "status": "recovered",
                "detail": f"Lyzr synthesis failed ({type(exc).__name__}); used verified local template.",
            })

    return {
        "reply": reply,
        "sms_fallback": i18n.render_sms(res, language),
        "parsed": merged,
        "case_memory": merged,
        "agent_trace": trace,
        **res,
    }