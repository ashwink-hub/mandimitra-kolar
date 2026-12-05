import contextlib, hmac, html, json, logging, time
from pathlib import Path
from typing import Literal, Optional
from xml.sax.saxutils import escape
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field
from . import config, planner, bookings, contacts, db, nlu, prices, ratelimit, telephony as tp, i18n
from .security import farmer_id, twilio_signature_ok
from . import config, planner, bookings, contacts, db, nlu, prices, ratelimit, telephony as tp, i18n, agent

logging.basicConfig(level=logging.INFO, format='{"t":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}')
log = logging.getLogger("mandimitra")


@contextlib.asynccontextmanager
async def lifespan(_app):
    # Ephemeral free hosts lose the DB on restart: re-seed synthetic prices (demo mode only, never live mode).
    if config.demo_enabled() and not config.LIVE_FARMER_MODE and not prices.has_prices():
        prices.seed_demo()
        log.info("demo prices seeded (synthetic)")
    yield


app = FastAPI(title="MandiMitra", version="1.3-hackathon", lifespan=lifespan)


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.url.path != "/healthz" and not ratelimit.allow(request.client.host if request.client else "?"):
        return JSONResponse({"detail": "Too many requests"}, status_code=429)
    t = time.monotonic()
    try:
        resp = await call_next(request)
    except Exception:
        log.exception("unhandled error on %s", request.url.path)  # path only: no phone numbers in logs
        return JSONResponse({"detail": "Internal error"}, status_code=500)
    log.info("%s %s %s %dms", request.method, request.url.path, resp.status_code, (time.monotonic() - t) * 1000)
    return resp


def auth(x_api_key: str = Header(default="")):
    if config.API_KEY and not hmac.compare_digest(x_api_key, config.API_KEY):
        raise HTTPException(401, "Bad API key")


Lang = Literal["en", "hi", "kn", "ta"]
Crop = Literal["tomato", "onion", "potato", "chilli"]


class AdviceIn(BaseModel):
    text: Optional[str] = Field(None, max_length=500)
    crop: Optional[Crop] = None
    qty: Optional[float] = Field(None, gt=0, le=10000)
    ready_in_days: int = Field(0, ge=0, le=30)
    location: Optional[str] = Field(None, max_length=60)
    language: Lang = "en"
    phone: str = Field("", max_length=20)
    trader_quote: Optional[float] = Field(None, gt=0, le=100000)
    debt: Optional[float] = Field(None, ge=0, le=100000000)


class BookIn(BaseModel):
    advice_id: int
    kind: Literal["truck", "storage", "buyer_callback", "loan_lead"]
    confirmed: bool = False
    data_consent: bool = False
    phone: str = Field("", max_length=20)


class OutcomeIn(BaseModel):
    advice_id: int
    mandi: str = Field(max_length=60)
    price: float = Field(gt=0, le=100000)
    trader_quote: Optional[float] = Field(None, gt=0, le=100000)


@app.get("/healthz")
def healthz():
    with db.conn() as c:
        c.execute("SELECT 1")
    return {
        "ok": True,
        "live_farmer_mode": config.LIVE_FARMER_MODE,
        "data_status": config.DATA_STATUS,
        "model_calibrated": config.MODEL_CALIBRATED,
        "translations_reviewed": config.TRANSLATIONS_REVIEWED,
    }


@app.get("/v1/price-status", dependencies=[Depends(auth)])
def price_status():
    return {"prices": prices.status(), "automatic_refresh": config.LIVE_PRICE_REFRESH}


@app.post("/v1/prices/refresh", dependencies=[Depends(auth)])
def refresh_prices(crop: Crop):
    try:
        return {"rows_loaded": prices.refresh_data_gov(crop), "price_data": prices.status(crop)}
    except prices.PriceFeedError as error:
        raise HTTPException(503, str(error))


@app.get("/v1/local-contacts", dependencies=[Depends(auth)])
def local_contacts():
    return {
        "pilot_district": config.PILOT_DISTRICT,
        "contacts": contacts.local_contacts(),
        "notice": "Directory entries are not verified partners and cannot confirm a booking.",
    }


@app.get("/v1/pools", dependencies=[Depends(auth)])
def pools():
    return {"pools": bookings.active_pools()}


_DEMO_FILE = Path(__file__).parent / "static" / "demo.html"
DEMO_NOTICE = (
    "DEMO ONLY: estimates, directory contacts and booking requests are unverified. "
    "Nothing is stored, sent to a partner, or booked."
)


def _demo_guard(request: Request):
    if not config.demo_enabled():
        raise HTTPException(404, "Not found")
    ip = request.client.host if request.client else "?"
    if not ratelimit.allow("demo:" + ip, config.DEMO_RATE_PER_MIN):
        raise HTTPException(429, "Too many requests")


class DemoAdviceIn(BaseModel):
    text: str = Field(..., min_length=3, max_length=300)
    language: Lang = "en"
    trader_quote: Optional[float] = Field(None, gt=0, le=100000)
    debt: Optional[float] = Field(None, ge=0, le=100000000)
    session_id: Optional[str] = Field(None, max_length=64)


class DemoBookIn(BaseModel):
    kind: Literal["truck", "storage", "buyer_callback", "loan_lead"]
    action: Literal["sell_local", "move", "hold"]
    qty: float = Field(10.0, gt=0, le=10000)
    mandi: str = Field("Yeshwanthpur", max_length=60)
    has_storage: bool = False
    confirmed: bool = False
    data_consent: bool = False


@app.get("/demo", response_class=HTMLResponse)
def demo(request: Request):
    _demo_guard(request)
    return HTMLResponse(_DEMO_FILE.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@app.post("/demo/api/advice")
def demo_advice(b: DemoAdviceIn, request: Request):
    """Public, stateless unless session_id is passed. Runs the bounded Agentic orchestrator."""
    _demo_guard(request)
    out = agent.run_turn(
        b.text,
        language=b.language,
        trader_quote=b.trader_quote,
        debt=b.debt,
        session_id=b.session_id,
        demo=True,
    )
    return {"demo": True, "notice": DEMO_NOTICE, **out}

@app.get("/demo/api/contacts")
def demo_contacts(request: Request):
    _demo_guard(request)
    return {"pilot_district": config.PILOT_DISTRICT, "contacts": contacts.local_contacts(), "notice": DEMO_NOTICE}


@app.post("/demo/api/simulate-booking")
def demo_book(b: DemoBookIn, request: Request):
    """Mirrors the real booking rules (explicit yes, move needed, consent for loans) with truck-pool & consent simulation."""
    _demo_guard(request)
    if not b.confirmed:
        raise HTTPException(409, "Farmer has not said yes")
    if b.kind in ("truck", "storage") and b.action == "sell_local":
        raise HTTPException(409, "No move was recommended for this lot")
    if b.kind == "storage" and not b.has_storage:
        raise HTTPException(409, "No verified storage option")
    if b.kind == "loan_lead" and not b.data_consent:
        raise HTTPException(409, "Consent to share data with a lender is required")

    out = {
        "simulated": True,
        "status": "pooling" if b.kind == "truck" else "requested",
        "message": "SIMULATION: no truck, storage, buyer or lender was contacted and nothing was saved.",
        "notice": DEMO_NOTICE,
    }
    if b.kind == "truck":
        existing_q = 18.0
        target_q = float(config.MIN_TRUCK_LOAD_Q)
        pooled_q = round(existing_q + b.qty, 1)
        out["status"] = "confirmed" if pooled_q >= target_q else "pooling"
        out["pool"] = {
            "mandi": b.mandi,
            "existing_quintals": existing_q,
            "added_quintals": b.qty,
            "pooled_quintals": pooled_q,
            "target_quintals": target_q,
            "fill_pct": min(100, int(round(pooled_q / max(1.0, target_q) * 100))),
        }
    if b.kind == "loan_lead":
        out["consent_receipt"] = {
            "purpose": "loan_lead_warehouse_receipt",
            "shared_with": "verified_lender_only",
            "trader_access": "blocked",
            "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
    return out
_NEURAL_VOICES = {
    "ta": "ta-IN-PallaviNeural",
    "kn": "kn-IN-SapnaNeural",
    "hi": "hi-IN-SwaraNeural",
    "en": "en-IN-NeerjaNeural",
}


@app.get("/demo/api/tts")
async def demo_tts(request: Request, text: str = Query(..., min_length=1, max_length=600), lang: Lang = "en"):
    """Generates natural neural MP3 speech (Edge Neural TTS) with automatic gTTS fallback."""
    _demo_guard(request)
    from io import BytesIO

    try:
        import edge_tts

        voice = _NEURAL_VOICES.get(lang, "en-IN-NeerjaNeural")
        comm = edge_tts.Communicate(text=text, voice=voice, rate="-4%")
        audio = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio.extend(chunk["data"])
        if audio:
            return Response(bytes(audio), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
    except Exception:
        pass

    from gtts import gTTS

    buf = BytesIO()
    gTTS(text=text, lang=lang, tld="co.in").write_to_fp(buf)
    return Response(buf.getvalue(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})
@app.post("/v1/advice", dependencies=[Depends(auth)])
def advice(b: AdviceIn):
    if not config.advice_enabled():
        raise HTTPException(503, "Live farmer advice is disabled until readiness checks are completed")
    if b.text:
        reply, res = planner.advise_from_text(b.text, b.phone, b.language, b.trader_quote, b.debt)
        if res:
            return {"reply": reply, "sms_fallback": i18n.render_sms(res, b.language), **res}
        return {"reply": reply, "needs_more_info": True}
    if not (b.crop and b.qty and b.location):
        raise HTTPException(422, "crop, qty and location required")
    res = planner.advise(b.model_dump(), b.phone)
    if "error" in res:
        raise HTTPException(422, res["error"])
    return {"reply": i18n.render(res, b.language), "sms_fallback": i18n.render_sms(res, b.language), **res}


@app.post("/v1/bookings", dependencies=[Depends(auth)])
def book(b: BookIn):
    try:
        return bookings.book(b.kind, b.advice_id, farmer_id(b.phone), b.confirmed, b.data_consent)
    except bookings.Refused as e:
        raise HTTPException(409, str(e))


@app.post("/v1/outcomes", dependencies=[Depends(auth)])
def outcome(b: OutcomeIn):
    try:
        bookings.record_outcome(b.advice_id, b.mandi, b.price, b.trader_quote)
    except bookings.Refused as e:
        raise HTTPException(404, str(e))
    return {"ok": True}


@app.get("/v1/metrics", dependencies=[Depends(auth)])
def metrics():
    return bookings.metrics()


@app.delete("/v1/farmers", dependencies=[Depends(auth)])
def erase(phone: str = Query(..., max_length=20)):
    return {"advice_erased": bookings.delete_farmer(farmer_id(phone))}


@app.post("/missed-call", dependencies=[Depends(auth)])
def missed_call(phone: str = Query(..., max_length=20)):
    try:
        tp.request_callback(phone)
    except Exception:
        raise HTTPException(502, "Callback provider error")
    return {"ok": True}


_basic = HTTPBasic(auto_error=False)


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(cred: Optional[HTTPBasicCredentials] = Depends(_basic)):
    """For FPO staff and Kisan Mitras. Log in with any username and the API key as password."""
    if config.API_KEY and not (cred and hmac.compare_digest(cred.password, config.API_KEY)):
        raise HTTPException(401, "Login required", headers={"WWW-Authenticate": 'Basic realm="MandiMitra"'})
    with db.conn() as c:
        adv = c.execute("SELECT ts,crop,qty,result FROM advice ORDER BY id DESC LIMIT 20").fetchall()
        bk = c.execute(
            "SELECT ts,kind,mandi,target_date,qty,status,partner_status FROM bookings ORDER BY id DESC LIMIT 20"
        ).fetchall()
    e = lambda v: html.escape(str(v))
    ar = "".join(
        f"<tr><td>{e(r['ts'][:16])}</td><td>{e(r['crop'])}</td><td>{e(r['qty'])}</td>"
        f"<td>{e(json.loads(r['result'])['recommendation']['action'])}</td></tr>"
        for r in adv
    )
    br = "".join("<tr>" + "".join(f"<td>{e(r[k])}</td>" for k in r.keys()) + "</tr>" for r in bk)
    return (
        f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
        f"<title>MandiMitra</title><style>body{{font:15px system-ui;margin:1rem;max-width:900px}}"
        f"td,th{{border-bottom:1px solid #ccc;padding:4px 8px;text-align:left}}</style>"
        f"<h1>MandiMitra</h1><pre>{e(json.dumps(bookings.metrics(), indent=1))}</pre>"
        f"<h2>Recent advice</h2><table><tr><th>Time (UTC)<th>Crop<th>Quintals<th>Action</tr>{ar}</table>"
        f"<h2>Bookings</h2><table><tr><th>Time<th>Kind<th>Mandi<th>Date<th>Quintals<th>Status<th>Partner</tr>{br}</table>"
    )


async def _form(request: Request):
    f = dict((await request.form()).items())
    url = config.PUBLIC_URL.rstrip("/") + request.url.path + (("?" + request.url.query) if request.url.query else "")
    if not twilio_signature_ok(url, {k: str(v) for k, v in f.items()}, request.headers.get("X-Twilio-Signature", "")):
        raise HTTPException(403, "Bad signature")
    return f


def _xml(s):
    return Response(s, media_type="application/xml")


def _phone(f):
    return f.get("To", "") if str(f.get("Direction", "")).startswith("outbound") else f.get("From", "")


@app.post("/ivr/incoming")
async def ivr_incoming(request: Request):
    await _form(request)
    return _xml(
        tp.twiml(
            '<Gather input="dtmf" numDigits="1" action="/ivr/language" method="POST">'
            + tp.say("हिंदी के लिए 1 दबाएँ।", "hi")
            + tp.say("For English, press 2.", "en")
            + tp.say("ಕನ್ನಡಕ್ಕೆ 3 ಒತ್ತಿ.", "kn")
            + tp.say("தமிழுக்கு 4 அழுத்தவும்.", "ta")
            + "</Gather>"
        )
    )


@app.post("/ivr/language")
async def ivr_language(request: Request):
    f = await _form(request)
    lang = {"1": "hi", "3": "kn", "4": "ta"}.get(f.get("Digits"), "en")
    return _xml(tp.twiml(tp.gather_speech(i18n.need(lang), lang, f"/ivr/handle?lang={lang}")))


@app.post("/ivr/handle")
async def ivr_handle(request: Request, lang: Lang = "en"):
    f = await _form(request)
    reply, res = planner.advise_from_text(f.get("SpeechResult", ""), _phone(f), lang)
    if res is None or res["recommendation"]["action"] == "sell_local":
        return _xml(tp.twiml(tp.say(reply, lang)))
    return _xml(tp.twiml(tp.gather_speech(reply, lang, f"/ivr/confirm?lang={lang}&advice_id={res['advice_id']}")))


@app.post("/ivr/confirm")
async def ivr_confirm(request: Request, advice_id: int, lang: Lang = "en"):
    f = await _form(request)
    ok, no = tp.OK[lang]
    if not tp.is_yes(f.get("SpeechResult"), f.get("Digits")):
        return _xml(tp.twiml(tp.say(no, lang)))
    try:
        bookings.book("truck", advice_id, farmer_id(_phone(f)), True)
    except bookings.Refused:
        return _xml(tp.twiml(tp.say(no, lang)))
    return _xml(tp.twiml(tp.say(ok, lang)))


def _msg(text):
    return _xml(tp.twiml(f"<Message>{escape(text)}</Message>"))


@app.post("/whatsapp/webhook")
async def whatsapp(request: Request):
    f = await _form(request)
    phone = f.get("From", "").replace("whatsapp:", "")
    fid = farmer_id(phone)
    body = (f.get("Body") or "").strip()
    lang = nlu.detect_lang(body)
    if int(f.get("NumMedia", 0) or 0) > 0 and f.get("MediaUrl0"):
        try:
            body = tp.transcribe(f["MediaUrl0"], "en")
            lang = nlu.detect_lang(body)
        except tp.NotConfigured:
            return _msg("Voice notes are not enabled yet. Please type your message.")
        except Exception:
            return _msg("Sorry, I could not understand the voice note. Please type your message.")
    if body.strip(" .!").lower() in tp.YES_WORDS:
        aid = bookings.latest_advice_id(fid)
        if not aid:
            return _msg(i18n.need(lang))
        try:
            out = bookings.book("truck", aid, fid, True)
        except bookings.Refused as e:
            return _msg(str(e))
        return _msg(f"Truck seat {out['status']} for {out['mandi']} on {out['target_date']}.")
    return _msg(planner.advise_from_text(body, phone, lang)[0])
    # --- ROUND 2: MARKET INTELLIGENCE, FORECAST VALIDATION, WHAT-IF SIMULATOR & BENEFIT TRACKER ---

class WhatIfReq(BaseModel):
    crop: str = "tomato"
    qty: float = Field(gt=0, default=30.0)
    trader_quote: float = Field(ge=0, default=1200.0)
    alt_mandi_price: float = Field(ge=0, default=1600.0)
    transport_per_q: float = Field(ge=0, default=90.0)
    commission_pct: float = Field(ge=0, lt=1, default=0.0)
    mandi_fee_per_q: float = Field(ge=0, default=60.0)
    handling_per_q: float = Field(ge=0, default=0.0)
    spoilage_pct: float = Field(ge=0, lt=90, default=5.0)
    storage_per_q_day: float = Field(ge=0, default=18.0)
    hold_days: int = Field(ge=0, le=30, default=0)
    debt_owed: float = Field(ge=0, default=0.0)
    annual_interest_rate: float = Field(ge=0, le=1.0, default=0.18)


def _market_intelligence_payload(crop: str, official_only: bool = False):
    from . import geo, prices
    if crop not in ("tomato", "onion", "potato", "chilli"):
        raise HTTPException(400, "Unsupported crop")
    markets = [prices.market_snapshot(crop, m.name, official_only=official_only) for m in geo.mandis()]
    available = [m for m in markets if m.get("freshness") != "unavailable"]
    return {
        "crop": crop,
        "official_only": official_only,
        "markets_with_data": len(available),
        "markets": markets,
        "status": prices.status(crop),
    }


def _forecast_validation_payload(crop: str, mandi: str, official_only: bool = False):
    from . import forecast as fc, prices
    s = prices.series(crop, mandi, official_only=official_only)
    if not s:
        return {"crop": crop, "mandi": mandi, "observations": 0, "horizons": {}, "note": "No price history available"}
    horizons = {}
    for h in (1, 3, 7):
        res = fc.evaluate_backtest(s, horizon=h, sample_days=60)
        if res["tested"] > 0:
            horizons[f"{h}d"] = res
    return {
        "crop": crop,
        "mandi": mandi,
        "observations": len(s),
        "latest_date": max(s).isoformat(),
        "official_only": official_only,
        "horizons": horizons,
    }


def _what_if_payload(w: WhatIfReq):
    from . import netvalue as nv
    shrink = w.spoilage_pct / 100.0
    storage_cost = w.storage_per_q_day * w.hold_days
    financing_cost = w.alt_mandi_price * w.annual_interest_rate * w.hold_days / 365.0

    local_bd = nv.net_breakdown(w.trader_quote, qty=w.qty)
    alt_bd = nv.net_breakdown(
        w.alt_mandi_price,
        qty=w.qty,
        transport=w.transport_per_q,
        fee=w.mandi_fee_per_q,
        shrink=shrink,
        storage=storage_cost,
        interest=financing_cost,
        commission_pct=w.commission_pct,
        handling=w.handling_per_q,
    )
    downside_bd = nv.net_breakdown(
        w.alt_mandi_price * 0.85,
        qty=w.qty,
        transport=w.transport_per_q,
        fee=w.mandi_fee_per_q,
        shrink=min(0.9, shrink * 1.5),
        storage=storage_cost,
        interest=financing_cost,
        commission_pct=w.commission_pct,
        handling=w.handling_per_q,
    )
    best_bd = nv.net_breakdown(
        w.alt_mandi_price * 1.15,
        qty=w.qty,
        transport=w.transport_per_q,
        fee=w.mandi_fee_per_q,
        shrink=shrink,
        storage=storage_cost,
        interest=financing_cost,
        commission_pct=w.commission_pct,
        handling=w.handling_per_q,
    )

    fixed_per_q = w.transport_per_q + w.mandi_fee_per_q + w.handling_per_q + storage_cost + financing_cost
    denom = max((1.0 - shrink) * (1.0 - w.commission_pct), 1e-6)
    break_even_price = round((w.trader_quote + fixed_per_q) / denom, 2)

    return {
        "label": "ILLUSTRATIVE USER SIMULATION — NOT A LIVE FORECAST",
        "crop": w.crop,
        "qty_quintals": w.qty,
        "local_trader": local_bd,
        "alternative_option": alt_bd,
        "scenarios": {
            "conservative_downside_net_lot_rs": downside_bd["net_lot_rs"],
            "expected_net_lot_rs": alt_bd["net_lot_rs"],
            "optimistic_upside_net_lot_rs": best_bd["net_lot_rs"],
        },
        "additional_realization_lot_rs": round(alt_bd["net_lot_rs"] - local_bd["net_lot_rs"], 2),
        "break_even_mandi_price_per_q": break_even_price,
        "after_debt_local_rs": round(local_bd["net_lot_rs"] - w.debt_owed, 2),
        "after_debt_alt_rs": round(alt_bd["net_lot_rs"] - w.debt_owed, 2),
    }


def _storage_partners_payload():
    from . import geo
    return [
        {
            "partner_id": s.partner_id,
            "name": s.name,
            "address": s.address,
            "facility_type": s.facility_type,
            "cold": s.cold,
            "supported_crops": list(s.supported_crops),
            "cost_per_q_day": s.cost,
            "capacity_q": s.cap,
            "available_q": s.available_cap,
            "verification_status": s.verification_status,
            "verification_date": s.verification_date or None,
            "last_availability_check": s.last_availability_check or None,
            "is_actionable": s.is_actionable(),
            "availability_notice": s.availability_notice(),
            "notes": s.notes,
        }
        for s in geo.stores()
    ]


@app.get("/v1/market-intelligence", dependencies=[Depends(auth)])
def v1_market_intelligence(crop: str = "tomato", official_only: bool = False):
    return _market_intelligence_payload(crop.lower(), official_only=official_only)


@app.get("/demo/api/market-intelligence")
def demo_market_intelligence(crop: str = "tomato", official_only: bool = False):
    return _market_intelligence_payload(crop.lower(), official_only=official_only)


@app.get("/v1/forecast-validation", dependencies=[Depends(auth)])
def v1_forecast_validation(crop: str = "tomato", mandi: str = "Chintamani", official_only: bool = False):
    return _forecast_validation_payload(crop.lower(), mandi, official_only=official_only)


@app.get("/demo/api/forecast-validation")
def demo_forecast_validation(crop: str = "tomato", mandi: str = "Chintamani", official_only: bool = False):
    return _forecast_validation_payload(crop.lower(), mandi, official_only=official_only)


@app.post("/v1/what-if", dependencies=[Depends(auth)])
def v1_what_if(body: WhatIfReq):
    return _what_if_payload(body)


@app.post("/demo/api/what-if")
def demo_what_if(body: WhatIfReq):
    return _what_if_payload(body)


@app.get("/v1/partners/storage", dependencies=[Depends(auth)])
def v1_storage_partners():
    return {"partners": _storage_partners_payload()}


@app.get("/demo/api/partners/storage")
def demo_storage_partners():
    return {"partners": _storage_partners_payload()}


@app.get("/v1/benefit-summary", dependencies=[Depends(auth)])
def v1_benefit_summary(include_simulated: bool = False):
    return bookings.benefit_summary(include_simulated=include_simulated)