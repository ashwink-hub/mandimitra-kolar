import pytest
from fastapi.testclient import TestClient
from mandimitra import config, db, prices, ratelimit
from mandimitra.api import app

@pytest.fixture()
def demo(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "d.db"))
    monkeypatch.setattr(config, "ENV", "prod")          # worst case: production image
    monkeypatch.setattr(config, "API_KEY", "secret")
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "LIVE_FARMER_MODE", False)
    ratelimit.reset(); prices.seed_demo()
    return TestClient(app)

def test_demo_works_without_key_but_live_api_stays_gated(demo):
    r = demo.post("/demo/api/advice", json={"text": "tomato 30 quintals 3 days Kolar"})
    assert r.status_code == 200 and r.json()["demo"] and "reply" in r.json()
    assert demo.post("/v1/advice", json={"text": "tomato 30 quintals Kolar"}).status_code == 401
    assert demo.post("/v1/advice", headers={"X-API-Key": "secret"}, json={"text": "tomato 30 quintals Kolar"}).status_code == 503

def test_demo_never_persists(demo):
    demo.post("/demo/api/advice", json={"text": "tomato 30 quintals Kolar"})
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) n FROM advice").fetchone()["n"] == 0
        assert c.execute("SELECT COUNT(*) n FROM bookings").fetchone()["n"] == 0

def test_demo_disabled_in_prod_unless_flag(demo, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert demo.get("/demo").status_code == 404
    assert demo.post("/demo/api/advice", json={"text": "tomato 30 quintals Kolar"}).status_code == 404

def test_seed_refused_in_prod_without_demo_flag_or_in_live_mode(demo, monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", False)
    with pytest.raises(RuntimeError): prices.seed_demo()
    monkeypatch.setattr(config, "DEMO_MODE", True); monkeypatch.setattr(config, "LIVE_FARMER_MODE", True)
    with pytest.raises(RuntimeError): prices.seed_demo()

@pytest.mark.parametrize("text,lang", [
    ("tomato 30 quintals 3 days Kolar", "en"),
    ("என்னிடம் ௩௦ குவிண்டால் தக்காளி இருக்கு. ௩ நாளில் அறுவடை செய்யப் போறேன். நான் கோலாரில் இருக்கேன்.", "ta"),
    ("ಟೊಮೇಟೊ 30 ಕ್ವಿಂಟಾಲ್ 3 ದಿನ ಕೋಲಾರ", "kn"),
    ("टमाटर 30 क्विंटल 3 दिन कोलार", "hi")])
def test_all_four_languages_give_advice(demo, text, lang):
    j = demo.post("/demo/api/advice", json={"text": text, "language": lang}).json()
    assert not j.get("needs_more_info") and j["parsed"]["qty"] == 30 and j["price_data"]["source"] == "synthetic_demo"

def test_missing_info_asks_instead_of_guessing(demo):
    j = demo.post("/demo/api/advice", json={"text": "I have some tomatoes"}).json()
    assert j["needs_more_info"]

def test_booking_simulation_enforces_rules(demo):
    ok = {"kind": "truck", "action": "move", "confirmed": True}
    assert demo.post("/demo/api/simulate-booking", json={**ok, "confirmed": False}).status_code == 409
    assert demo.post("/demo/api/simulate-booking", json={**ok, "action": "sell_local"}).status_code == 409
    assert demo.post("/demo/api/simulate-booking", json={**ok, "kind": "storage"}).status_code == 409
    assert demo.post("/demo/api/simulate-booking", json={**ok, "kind": "loan_lead"}).status_code == 409
    r = demo.post("/demo/api/simulate-booking", json=ok).json()
    assert r["simulated"] and "SIMULATION" in r["message"]

def test_demo_rate_limit(demo, monkeypatch):
    monkeypatch.setattr(config, "DEMO_RATE_PER_MIN", 3)
    codes = [demo.get("/demo/api/contacts").status_code for _ in range(5)]
    assert codes[:3] == [200] * 3 and 429 in codes[3:]

def test_page_and_contacts_have_verification_warnings(demo):
    assert "Demo only" in demo.get("/demo").text
    cs = demo.get("/demo/api/contacts").json()["contacts"]
    assert cs and all(c["source"].startswith("http") and "verify" in c["status"].lower() or "confirm" in c["status"].lower() or "independently" in c["status"].lower() for c in cs)
