import json
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient

from mandimitra import api, bookings, config, db, forecast, geo, i18n, netvalue, nlu, planner, prices


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test_round2.db")
    monkeypatch.setattr(config, "DB_PATH", db_file)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return db_file


def test_netvalue_validation_and_no_double_spoilage():
    with pytest.raises(ValueError):
        netvalue.net_per_q(-100)
    with pytest.raises(ValueError):
        netvalue.net_per_q(1000, transport=-50)
    with pytest.raises(ValueError):
        netvalue.net_per_q(1000, shrink=1.0)
    with pytest.raises(ValueError):
        netvalue.net_breakdown(1000, qty=0)

    # 10q @ Rs 2000/q, 10% shrink -> 9q sellable (Rs 18,000 gross) - Rs 100/q transport (Rs 1,000) = Rs 17,000 net
    bd = netvalue.net_breakdown(2000.0, qty=10.0, transport=100.0, shrink=0.10)
    assert bd["sellable_qty_q"] == 9.0
    assert bd["gross_lot_rs"] == 18000.0
    assert bd["total_expenses_lot_rs"] == 1000.0
    assert bd["net_lot_rs"] == 17000.0


def test_prices_source_contamination_prevented(isolated_db):
    today = date(2026, 11, 30)
    prices.seed_demo(today=today)
    assert prices.series("tomato", "Kolar", official_only=True) == {}

    # Upgrading tomato to operator_csv must wipe old synthetic tomato rows across all mandis
    prices.upsert([(today.isoformat(), "Kolar", "tomato", 1450.0)], source="operator_csv")
    prices._mark("tomato", "operator_csv", "test import")

    assert prices.series("tomato", "Kolar", official_only=True) == {today: 1450.0}
    assert prices.series("tomato", "Yeshwanthpur", official_only=True) == {}


def test_forecast_walk_forward_baselines():
    start = date(2026, 8, 1)
    series = {start + timedelta(days=i): 1200.0 + (i % 7) * 25.0 for i in range(80)}
    bt = forecast.evaluate_backtest(series, horizon=3, sample_days=30)
    assert bt["tested"] >= 20
    assert bt["hit_rate_pct"] is not None
    assert bt["model"]["mae"] is not None
    assert bt["model"]["rmse"] is not None
    assert bt["baselines"]["last_observed"]["mae"] is not None
    assert bt["baselines"]["moving_avg_7"]["mae"] is not None


def test_storage_partner_verification_tiers():
    stores = geo.stores()
    assert len(stores) >= 4
    for s in stores:
        assert s.verification_status == "directory_listed"
        assert s.is_actionable() is False
        assert "Simulated availability" in s.availability_notice()


def test_truck_pooling_capacity_and_overbooking_refused(isolated_db):
    res_stub = json.dumps({
        "recommendation": {"action": "move"},
        "best": {"mandi": "Yeshwanthpur", "hold_days": 0, "net_mid": 1600.0},
    })
    with db.conn() as c:
        a1 = c.execute(
            "INSERT INTO advice(ts,farmer,crop,qty,ready_date,ranges,result) VALUES(?,?,?,?,?,?,?)",
            ("2026-12-01T00:00:00+00:00", "f1", "tomato", 60.0, "2026-12-05", "{}", res_stub),
        ).lastrowid
        a2 = c.execute(
            "INSERT INTO advice(ts,farmer,crop,qty,ready_date,ranges,result) VALUES(?,?,?,?,?,?,?)",
            ("2026-12-01T00:00:00+00:00", "f2", "tomato", 50.0, "2026-12-05", "{}", res_stub),
        ).lastrowid

    b1 = bookings.book("truck", a1, "f1", confirmed=True)
    assert b1["status"] == "confirmed"
    assert b1["remaining_capacity_quintals"] == config.MAX_TRUCK_LOAD_Q - 60.0

    with pytest.raises(bookings.Refused, match="Vehicle capacity exceeded"):
        bookings.book("truck", a2, "f2", confirmed=True)


def test_benefit_tracker_separates_simulated_from_real(isolated_db):
    res_stub = json.dumps({
        "recommendation": {"action": "move"},
        "best": {"mandi": "Yeshwanthpur", "hold_days": 0, "net_mid": 1600.0},
    })
    with db.conn() as c:
        aid = c.execute(
            "INSERT INTO advice(ts,farmer,crop,qty,ready_date,ranges,result) VALUES(?,?,?,?,?,?,?)",
            ("2026-12-01T00:00:00+00:00", "f1", "tomato", 10.0, "2026-12-05", "{}", res_stub),
        ).lastrowid

    real = bookings.record_outcome(
        aid, "Yeshwanthpur", price=1700.0, trader_quote=1300.0,
        actual_transport=1000.0, actual_commission=500.0, simulated=False,
    )
    assert real["actual_net_realization_rs"] == 15500.0
    assert real["additional_net_vs_trader_rs"] == 2500.0

    bookings.record_outcome(aid, "Yeshwanthpur", price=2500.0, trader_quote=1300.0, simulated=True)

    summary = bookings.benefit_summary(include_simulated=False)
    assert summary["completed_sales"] == 1
    assert summary["simulated_outcomes_excluded"] == 1
    assert summary["total_additional_net_rs"] == 2500.0


def test_planner_urgent_cash_excludes_hold(isolated_db):
    today = date(2026, 11, 30)
    prices.seed_demo(today=today)
    res = planner.advise(
        {"crop": "tomato", "qty": 20, "location": "Kolar", "ready_in_days": 0, "urgent_cash": True},
        today=today,
        demo=True,
    )
    assert res["urgent_cash"] is True
    assert all(opt["hold_days"] == 0 for opt in res["options"])
    assert len(res["reasons_wrong"]) >= 3


def test_tamil_kilo_nlu_and_rendering():
    p = nlu.parse("500 கிலோ தக்காளி 2 நாள் கோலார்")
    assert p["crop"] == "tomato"
    assert p["qty"] == 5.0

    fake_res = {
        "crop": "tomato",
        "qty": 5.0,
        "best": {"mandi": "Yeshwanthpur", "hold_days": 0, "net_lo": 1400.0, "net_mid": 1600.0, "net_hi": 1800.0},
        "recommendation": {"action": "move", "gain_on_lot": 1500.0, "confidence": "somewhat sure"},
    }
    msg = i18n.render(fake_res, "ta")
    assert "500 கிலோ" in msg
    assert "₹16" in msg
    assert "குவிண்டால்" not in msg


def test_round2_api_endpoints(isolated_db):
    prices.seed_demo(today=date(2026, 11, 30))
    client = TestClient(api.app)

    r_mi = client.get("/demo/api/market-intelligence?crop=tomato")
    assert r_mi.status_code == 200
    assert r_mi.json()["markets_with_data"] >= 1

    r_fv = client.get("/demo/api/forecast-validation?crop=tomato&mandi=Kolar")
    assert r_fv.status_code == 200
    assert "3d" in r_fv.json()["horizons"]

    r_wi = client.post("/demo/api/what-if", json={"crop": "tomato", "qty": 30, "trader_quote": 1200, "alt_mandi_price": 1600})
    assert r_wi.status_code == 200
    assert "ILLUSTRATIVE USER SIMULATION" in r_wi.json()["label"]
    assert r_wi.json()["break_even_mandi_price_per_q"] > 1200

    r_st = client.get("/demo/api/partners/storage")
    assert r_st.status_code == 200
    assert len(r_st.json()["partners"]) >= 4