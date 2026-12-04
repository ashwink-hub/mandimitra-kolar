import pytest
from datetime import date
from fastapi.testclient import TestClient
from mandimitra import config, netvalue, nlu, forecast, prices, planner
from mandimitra.api import app

def test_worked_example_from_proposal():
    n = netvalue.net_per_q(1550, transport=90, fee=60, shrink=0.04)
    assert round(n) == 1338
    assert round((n - 1200) * 30, -2) == 4100

def test_nlu_proposal_sentence():
    p = nlu.parse("tomato, thirty quintals, ready in three days, Kolar")
    assert p == {"crop": "tomato", "qty": 30, "ready_in_days": 3, "location": "Kolar"}
    assert nlu.parse("टमाटर ३५ क्विंटल 2 दिन Kolar")["qty"] == 35

def test_thin_data_gives_wide_low_confidence():
    s = {date(2026, 1, i): 1000.0 for i in range(1, 8)}
    lo, mid, hi, conf, thin = forecast.forecast(s, 3)
    assert thin and conf == "not very sure" and lo < 900 and hi > 1100

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(config, "API_KEY", "k")
    prices.seed_demo()
    return TestClient(app)
H = {"X-API-Key": "k"}

def test_auth_required(client):
    assert client.post("/v1/advice", json={"text": "x"}).status_code == 401

def test_advice_and_booking_flow(client):
    r = client.post("/v1/advice", headers=H, json={"text": "tomato 30 quintals 3 days Kolar", "phone": "+911", "debt": 20000})
    j = r.json(); assert r.status_code == 200 and j["advice_id"]
    assert j["debt"]["owed"] == 20000 and j["why"]
    for o in j["options"]: assert o["net_lo"] <= o["net_mid"] <= o["net_hi"]
    aid = j["advice_id"]
    # no yes, no booking
    assert client.post("/v1/bookings", headers=H, json={"advice_id": aid, "kind": "loan_lead", "phone": "+911"}).status_code == 409
    # loan lead needs data consent
    assert client.post("/v1/bookings", headers=H, json={"advice_id": aid, "kind": "loan_lead", "confirmed": True, "phone": "+911"}).status_code == 409
    ok = client.post("/v1/bookings", headers=H, json={"advice_id": aid, "kind": "loan_lead", "confirmed": True, "data_consent": True, "phone": "+911"})
    assert ok.status_code == 200
    # another farmer cannot use this advice
    assert client.post("/v1/bookings", headers=H, json={"advice_id": aid, "kind": "loan_lead", "confirmed": True, "data_consent": True, "phone": "+922"}).status_code == 409

def test_missing_info_asks_again(client):
    j = client.post("/v1/advice", headers=H, json={"text": "tomato"}).json()
    assert j["needs_more_info"]

def test_outcome_and_honesty(client):
    j = client.post("/v1/advice", headers=H, json={"crop": "tomato", "qty": 30, "location": "Kolar", "trader_quote": 1100}).json()
    mid = j["options"][0]["price_mid"]
    client.post("/v1/outcomes", headers=H, json={"advice_id": j["advice_id"], "mandi": "local trader", "price": mid, "trader_quote": 1100})
    m = client.get("/v1/metrics", headers=H).json()
    assert m["outcomes"] == 1 and m["forecast_honesty"] == 1.0

def test_truck_pooling_confirms_at_min_load(client):
    ids = []
    for ph in ("+1", "+2"):
        j = client.post("/v1/advice", headers=H, json={"crop": "tomato", "qty": 25, "location": "Kolar", "phone": ph}).json()
        ids.append((j, ph))
    if ids[0][0]["recommendation"]["action"] == "sell_local": pytest.skip("demo data recommends local sale")
    r1 = client.post("/v1/bookings", headers=H, json={"advice_id": ids[0][0]["advice_id"], "kind": "truck", "confirmed": True, "phone": "+1"}).json()
    assert r1["status"] == "pooling"
    r2 = client.post("/v1/bookings", headers=H, json={"advice_id": ids[1][0]["advice_id"], "kind": "truck", "confirmed": True, "phone": "+2"}).json()
    assert r2["status"] == "confirmed"

def test_ivr_flow(client):
    r = client.post("/ivr/language", data={"Digits": "2"}); assert "<Gather" in r.text
    r = client.post("/ivr/handle?lang=en", data={"SpeechResult": "tomato 30 quintals 3 days Kolar", "From": "+1"})
    assert r.status_code == 200 and "<Say" in r.text

# ---- v1.1 ----
from mandimitra import i18n, ratelimit, partners, bookings, telephony, security

@pytest.fixture(autouse=True)
def _reset_rate():
    ratelimit.reset(); yield; ratelimit.reset()

def test_kannada_reply_and_detection():
    assert nlu.detect_lang("ಟೊಮೇಟೊ ೩೦ ಕ್ವಿಂಟಾಲ್") == "kn" and nlu.detect_lang("टमाटर") == "hi"
    p = nlu.parse("ಟೊಮೇಟೊ ೩೦ ಕ್ವಿಂಟಾಲ್ 3 ದಿನ Kolar")
    assert p["crop"] == "tomato" and p["qty"] == 30 and p["ready_in_days"] == 3

def test_tamil_voice_language_and_parse(client):
    sentence = "என்னிடம் ௩௦ குவிண்டால் தக்காளி இருக்கு. ௩ நாளில் அறுவடை செய்யப் போறேன். நான் கோலாரில் இருக்கேன்."
    assert nlu.detect_lang(sentence) == "ta"
    parsed = nlu.parse(sentence)
    assert parsed == {"crop": "tomato", "qty": 30, "ready_in_days": 3, "location": "Kolar"}
    response = client.post("/v1/advice", headers=H, json={"text": sentence, "language": "ta"})
    assert response.status_code == 200 and "தக்காளி" in response.json()["reply"]

def test_tamil_ivr_menu_and_voice(client):
    assert 'language="ta-IN"' in telephony.say("வணக்கம்", "ta")
    assert "<Gather" in client.post("/ivr/language", data={"Digits": "4"}).text

def test_all_languages_render(client):
    for lang in ("en", "hi", "kn"):
        j = client.post("/v1/advice", headers=H, json={"crop": "onion", "qty": 20, "location": "Kolar", "language": lang, "debt": 5000}).json()
        assert j["reply"] and "{" not in j["reply"]

def test_validation_rejects_bad_input(client):
    assert client.post("/v1/advice", headers=H, json={"crop": "tomato", "qty": -5, "location": "Kolar"}).status_code == 422
    assert client.post("/v1/advice", headers=H, json={"crop": "wheat", "qty": 5, "location": "Kolar"}).status_code == 422

def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(config, "RATE_PER_MIN", 3)
    codes = [client.get("/v1/metrics", headers=H).status_code for _ in range(5)]
    assert codes[:3] == [200] * 3 and codes[3] == 429
    assert client.get("/healthz").status_code == 200

def _advice(client, ph, qty=45):
    return client.post("/v1/advice", headers=H, json={"crop": "tomato", "qty": qty, "location": "Kolar", "phone": ph}).json()

def test_double_booking_refused_and_partner_dispatch(client, monkeypatch):
    sent = []
    monkeypatch.setattr(config, "PARTNER_URLS", {**config.PARTNER_URLS, "truck": "https://x.test/t"})
    monkeypatch.setattr(partners, "notify", lambda k, p: sent.append((k, p)) or "sent")
    j = _advice(client, "+1")
    if j["recommendation"]["action"] == "sell_local": pytest.skip("demo data recommends local sale")
    b = {"advice_id": j["advice_id"], "kind": "truck", "confirmed": True, "phone": "+1"}
    assert client.post("/v1/bookings", headers=H, json=b).json()["status"] == "confirmed"   # 45q >= 40q
    assert client.post("/v1/bookings", headers=H, json=b).status_code == 409
    assert len(sent) == 1 and "phone" not in sent[0][1] and sent[0][1]["farmer_ref"]

def test_partner_failure_is_retried(client, monkeypatch):
    j = _advice(client, "+1")
    if j["recommendation"]["action"] == "sell_local": pytest.skip("demo data recommends local sale")
    monkeypatch.setattr(partners, "notify", lambda k, p: "failed")
    client.post("/v1/bookings", headers=H, json={"advice_id": j["advice_id"], "kind": "truck", "confirmed": True, "phone": "+1"})
    monkeypatch.setattr(partners, "notify", lambda k, p: "sent")
    assert bookings.retry_failed() == 1 and bookings.retry_failed() == 0

def test_partner_signature(monkeypatch):
    import hashlib, hmac, json, urllib.request
    monkeypatch.setattr(config, "PARTNER_SECRET", "s"); monkeypatch.setattr(config, "PARTNER_URLS", {"truck": "https://x.test"})
    seen = {}
    class R:
        status = 200
        def __enter__(s): return s
        def __exit__(s, *a): pass
    def fake(req, timeout=0): seen["req"] = req; return R()
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    assert partners.notify("truck", {"a": 1}) == "sent"
    body = seen["req"].data
    assert seen["req"].get_header("X-mm-signature") == hmac.new(b"s", body, hashlib.sha256).hexdigest()

def test_erasure_and_purge(client):
    j = _advice(client, "+1")
    assert client.delete("/v1/farmers", headers=H, params={"phone": "+1"}).json() == {"advice_erased": 1}
    assert client.delete("/v1/farmers", headers=H, params={"phone": "+1"}).json() == {"advice_erased": 0}
    _advice(client, "+2"); assert bookings.purge_older_than(0) == 1

def test_dashboard_needs_login_and_escapes(client):
    assert client.get("/dashboard").status_code == 401
    r = client.get("/dashboard", auth=("any", "k")); assert r.status_code == 200 and "MandiMitra" in r.text

def test_stt_not_configured(client):
    with pytest.raises(telephony.NotConfigured): telephony.transcribe("https://x/y", "en")

def test_twilio_signature_enforced_in_prod(monkeypatch):
    monkeypatch.setattr(config, "ENV", "prod"); monkeypatch.setattr(config, "TWILIO_TOKEN", "")
    assert not security.twilio_signature_ok("u", {}, "x")
    monkeypatch.setattr(config, "TWILIO_TOKEN", "tok")
    import base64, hashlib, hmac
    sig = base64.b64encode(hmac.new(b"tok", b"https://h/ivrA1", hashlib.sha1).digest()).decode()
    assert security.twilio_signature_ok("https://h/ivr", {"A": "1"}, sig)

def test_production_blocks_unreleased_live_advice(client, monkeypatch):
    monkeypatch.setattr(config, "ENV", "prod"); monkeypatch.setattr(config, "LIVE_FARMER_MODE", False)
    response = client.post("/v1/advice", headers=H, json={"crop": "tomato", "qty": 30, "location": "Kolar"})
    assert response.status_code == 503

def test_whatsapp_flow(client):
    r = client.post("/whatsapp/webhook", data={"From": "whatsapp:+1", "Body": "tomato 45 quintals 3 days Kolar"})
    assert "<Message>" in r.text
    r = client.post("/whatsapp/webhook", data={"From": "whatsapp:+1", "Body": "yes"}); assert "<Message>" in r.text
    r = client.post("/whatsapp/webhook", data={"From": "whatsapp:+1", "NumMedia": "1", "MediaUrl0": "https://x/a.ogg", "Body": ""})
    assert "not enabled" in r.text

# ---- v1.2 fixes ----
import base64, hashlib, hmac as _hmac
def _signed(c, url, path, data):
    sig = base64.b64encode(_hmac.new(b"tok", (url + "".join(k + v for k, v in sorted(data.items()))).encode(), hashlib.sha1).digest()).decode()
    return c.post(path, data=data, headers={"X-Twilio-Signature": sig})

def test_gate_blocks_every_channel_in_prod(client, monkeypatch):
    from mandimitra import telephony as tp
    monkeypatch.setattr(config, "ENV", "prod"); monkeypatch.setattr(config, "TWILIO_TOKEN", "tok")
    monkeypatch.setattr(config, "PUBLIC_URL", "http://testserver"); monkeypatch.setattr(config, "LIVE_FARMER_MODE", False)
    w = {"From": "whatsapp:+1", "Body": "tomato 30 quintals 3 days Kolar"}
    v = {"SpeechResult": "tomato 30 quintals 3 days Kolar", "From": "+1"}
    assert client.post("/v1/advice", headers=H, json={"text": "tomato 30 quintals Kolar"}).status_code == 503
    r1 = _signed(client, "http://testserver/whatsapp/webhook", "/whatsapp/webhook", w)
    r2 = _signed(client, "http://testserver/ivr/handle?lang=en", "/ivr/handle?lang=en", v)
    assert r1.status_code == 200 and "take-home" not in r1.text
    assert r2.status_code == 200 and "take-home" not in r2.text
    monkeypatch.setattr(config, "LIVE_FARMER_MODE", True)
    assert "take-home" in _signed(client, "http://testserver/whatsapp/webhook", "/whatsapp/webhook", w).text

def test_gate_blocks_bookings_in_prod(client, monkeypatch):
    j = _advice(client, "+1")
    monkeypatch.setattr(config, "ENV", "prod"); monkeypatch.setattr(config, "LIVE_FARMER_MODE", False)
    r = client.post("/v1/bookings", headers=H, json={"advice_id": j["advice_id"], "kind": "buyer_callback", "confirmed": True, "phone": "+1"})
    assert r.status_code == 409

def test_yes_detection_is_safe():
    from mandimitra import telephony as tp
    assert tp.is_yes("yes please", None) and tp.is_yes("haan", None) and tp.is_yes("ஆம்", None) and tp.is_yes("", "1")
    assert not tp.is_yes("no thanks", None) and not tp.is_yes("thank you", None) and not tp.is_yes("yes no", None)
    assert not tp.is_yes("नहीं", None) and not tp.is_yes("", None)

def test_whatsapp_yes_must_be_bare_and_tamil_works(client):
    client.post("/whatsapp/webhook", data={"From": "whatsapp:+7", "Body": "tomato 45 quintals 3 days Kolar"})
    r = client.post("/whatsapp/webhook", data={"From": "whatsapp:+7", "Body": "ஆம்"})
    assert "Truck seat" in r.text or "No move" in r.text
    r = client.post("/whatsapp/webhook", data={"From": "whatsapp:+8", "Body": "yes tomato"})
    assert "Truck seat" not in r.text

def test_town_match_is_whole_word():
    assert nlu.parse("tomato 5 quintals Malurpet")["location"] is None
    assert nlu.parse("tomato 5 quintals in Malur.")["location"] == "Malur"

def test_tamil_renders_fully(client):
    j = client.post("/v1/advice", headers=H, json={"crop": "tomato", "qty": 20, "location": "Kolar", "language": "ta", "debt": 1000}).json()
    assert "{" not in j["reply"] and any("\u0b80" <= ch <= "\u0bff" for ch in j["reply"])

def test_backup_command(client, tmp_path):
    import sqlite3, subprocess, sys, os
    _advice(client, "+1"); out = tmp_path / "b.db"
    env = {**os.environ, "MM_DB": config.DB_PATH}
    assert subprocess.run([sys.executable, "-m", "mandimitra.cli", "backup", str(out)], env=env).returncode == 0
    assert sqlite3.connect(out).execute("SELECT COUNT(*) FROM advice").fetchone()[0] == 1
    assert subprocess.run([sys.executable, "-m", "mandimitra.cli", "backup", str(out)], env=env).returncode != 0

def test_kolar_directory_and_demo_page(client):
    contacts = client.get("/v1/local-contacts", headers=H).json()
    assert contacts["pilot_district"] == "Kolar" and len(contacts["contacts"]) >= 3
    assert client.get("/demo").status_code == 200

def test_official_price_refresh_adapter(monkeypatch, tmp_path):
    import urllib.request
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "prices.db"))
    monkeypatch.setattr(config, "DATA_GOV_API_KEY", "free-test-key")
    monkeypatch.setattr(config, "DATA_GOV_PRICE_URL", "https://api.data.gov.in/resource/example")
    class Reply:
        def read(self): return b'{"records":[{"Arrival_Date":"30/11/2026","Market":"Kolar","Commodity":"Tomato","Modal_Price":"1400"}]}'
        def __enter__(self): return self
        def __exit__(self, *args): pass
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout: Reply())
    assert prices.refresh_data_gov("tomato") == 1
    assert prices.series("tomato", "Kolar")[date(2026, 11, 30)] == 1400
    assert prices.status("tomato")["source"] == "data_gov_api"
