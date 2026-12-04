import json
from datetime import date, datetime, timedelta, timezone
from . import config, geo, prices, spoilage, db, nlu, i18n
from . import forecast as fc, netvalue as nv
from .security import farmer_id

RANK = {"not very sure": 0, "somewhat sure": 1, "fairly sure": 2}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _option(kind, m, km, s, today, ready, hold, origin, crop, qty):
    h = max(1, (today - max(s)).days + ready + hold)
    lo, mid, hi, conf, thin = fc.forecast(s, h, today)
    store = None
    if hold > 0:
        near = [
            x
            for x in geo.stores(only_actionable=config.LIVE_FARMER_MODE, today=today)
            if geo.road_km(origin, (x.lat, x.lon)) <= 30 and x.supports_crop(crop)
        ]
        # Prefer operationally confirmed stores first, then lowest cost
        store = min(near, key=lambda x: (0 if x.is_actionable(today, qty) else 1, x.cost)) if near else None

    transit_hours = km / config.SPEED_KMPH
    transit_loss, storage_loss, shrink = spoilage.loss_breakdown(
        crop, transit_hours, hold, bool(store and store.cold)
    )
    transport = config.TRUCK_BASE + config.TRUCK_PER_KM * km
    storage = store.cost * hold if store else 0.0
    interest = mid * config.LOAN_RATE * hold / 365
    n = nv.net_range(lo, mid, hi, shrink, transport=transport, fee=m.fee, storage=storage, interest=interest)
    breakdown = nv.net_breakdown(
        mid, qty=qty, transport=transport, fee=m.fee, shrink=shrink, storage=storage, interest=interest
    )
    snap = prices.market_snapshot(crop, m.name, today=today)

    return {
        "kind": "hold" if hold else "move",
        "mandi": m.name,
        "hold_days": hold,
        "km": round(km, 1),
        "price_lo": round(lo, 2),
        "price_mid": round(mid, 2),
        "price_hi": round(hi, 2),
        "transport": round(transport, 2),
        "transport_assumptions": {
            "model": "Pooled truck estimate (calibrate with local transporter quotes)",
            "base_rs_per_q": config.TRUCK_BASE,
            "per_km_rs_per_q": config.TRUCK_PER_KM,
            "road_km_est": round(km, 1),
            "vehicle_min_load_q": config.MIN_TRUCK_LOAD_Q,
            "vehicle_max_load_q": config.MAX_TRUCK_LOAD_Q,
        },
        "fee": m.fee,
        "shrink_pct": round(shrink * 100, 1),
        "shrink_transit_pct": round(transit_loss * 100, 1),
        "shrink_storage_pct": round(storage_loss * 100, 1),
        "spoilage_assumptions": {
            "label": "Conservative estimate (requires pilot weight calibration)",
            "transit_hours_est": round(transit_hours, 2),
            "storage_type": ("cold_storage" if (store and store.cold) else "ambient") if hold else "none",
            "ambient_temp_c": 30.0,
        },
        "storage": round(storage, 2),
        "storage_name": store.name if store else None,
        "storage_verification_status": store.verification_status if store else None,
        "storage_simulated": (not store.is_actionable(today, qty)) if store else False,
        "storage_notice": store.availability_notice(today, qty) if store else None,
        "interest": round(interest, 2),
        "net_lo": round(n[0], 2),
        "net_mid": round(n[1], 2),
        "net_hi": round(n[2], 2),
        "breakdown": breakdown,
        "price_provenance": snap,
        "confidence": "not very sure" if thin else conf,
        "thin_data": thin,
    }


def advise(req, phone="", today=None, persist=True, demo=False):
    if demo:
        persist = False
    elif not config.advice_enabled():
        return {"error": "live_disabled"}

    today = today or date.today()
    crop = req["crop"]
    qty = float(req["qty"])
    if qty <= 0:
        return {"error": "invalid_quantity"}
    ready = int(req.get("ready_in_days") or 0)
    urgent_cash = bool(req.get("urgent_cash", False))
    if not spoilage.supported(crop):
        return {"error": "unsupported_crop"}

    refresh_error = None
    if config.LIVE_PRICE_REFRESH:
        try:
            prices.refresh_data_gov(crop)
        except prices.PriceFeedError as error:
            refresh_error = str(error)

    origin = geo.resolve(req["location"])
    if origin is None:
        return {"error": "unknown_location"}

    cands = []
    for m in geo.mandis():
        km = geo.road_km(origin, (m.lat, m.lon))
        if km <= config.MAX_KM:
            s = prices.series(crop, m.name)
            if len(s) >= 1:
                cands.append((km, m, s))
    if not cands:
        return {"error": "no_price_data"}

    cands.sort(key=lambda x: x[0])
    ref_km, ref_m, ref_s = cands[0]
    quote = req.get("trader_quote")
    latest_ref = ref_s[max(ref_s)]
    scale = (quote / latest_ref) if (quote and latest_ref > 0) else (1 - config.LOCAL_TRADER_DISCOUNT)

    lo, mid, hi, conf, thin = fc.forecast(ref_s, max(1, (today - max(ref_s)).days + ready), today)
    local_mid = round(mid * scale, 2)
    local = {
        "kind": "sell_local",
        "mandi": "local trader",
        "hold_days": 0,
        "km": 0,
        "price_lo": round(lo * scale, 2),
        "price_mid": local_mid,
        "price_hi": round(hi * scale, 2),
        "transport": 0,
        "fee": 0,
        "shrink_pct": 0,
        "storage": 0,
        "storage_name": None,
        "storage_simulated": False,
        "storage_notice": None,
        "interest": 0,
        "net_lo": round(lo * scale, 2),
        "net_mid": local_mid,
        "net_hi": round(hi * scale, 2),
        "breakdown": nv.net_breakdown(local_mid, qty=qty),
        "confidence": "not very sure" if thin else conf,
        "thin_data": thin,
        "quote_assumed": not quote,
    }

    hold_choices = (0,) if urgent_cash else config.HOLD_OPTIONS
    per = []
    for km, m, s in cands[:3]:
        opts = [_option("move", m, km, s, today, ready, h, origin, crop, qty) for h in hold_choices]
        per.append(max(opts, key=lambda o: o["net_mid"]))

    best = max(per, key=lambda o: o["net_mid"])
    gain = best["net_mid"] - local["net_mid"]
    base_local = max(local["net_mid"], 1.0)
    go = (gain / base_local >= config.MIN_GAIN_PCT) and (best["net_lo"] >= local["net_lo"])

    if go:
        sure = best["net_lo"] > local["net_hi"] and not best["thin_data"]
        confidence = "fairly sure" if sure else min(best["confidence"], "somewhat sure", key=RANK.get)
        rec = {
            "action": best["kind"],
            "gain_on_lot": round(gain * qty, 2),
            "gain_pct": round(gain / base_local * 100, 1),
            "confidence": confidence,
        }
        shown = best
    else:
        rec = {
            "action": "sell_local",
            "gain_on_lot": 0.0,
            "gain_pct": 0.0,
            "confidence": min(local["confidence"], "somewhat sure", key=RANK.get),
        }
        shown = local

    debt = None
    if req.get("debt"):
        debt = nv.debt_comparison(float(req["debt"]), qty, local, shown)

    honesty = fc.backtest_honesty(ref_s, horizon=max(1, ready + shown["hold_days"]))

    why = [
        f"Prices from {len(cands)} mandi(s) within {int(config.MAX_KM)} km, seasonality-aware range.",
        "All costs deducted: truck share, mandi fee, expected shrinkage, storage, cost of waiting.",
    ]
    if urgent_cash:
        why.append("Immediate cash urgency enabled: holding options excluded to protect farmer liquidity.")
    if honesty["hit_rate_pct"] is not None:
        why.append(
            f"Forecast honesty: {honesty['hit_rate_pct']}% of recent {ref_m.name} prices landed inside our range ({honesty['hits']}/{honesty['tested']} days)."
        )
    if local["quote_assumed"]:
        why.append(
            "No trader quote given: assumed %d%% below the nearest mandi."
            % (config.LOCAL_TRADER_DISCOUNT * 100)
        )
    thin_m = [o["mandi"] for o in per if o["thin_data"]]
    if thin_m:
        why.append("Thin price history, wide range: " + ", ".join(thin_m))

    uncertainties = []
    if shown.get("thin_data"):
        uncertainties.append("Limited historical price observations for this mandi/horizon; wide range applied.")
    if local["quote_assumed"]:
        uncertainties.append("Local trader price was estimated because no actual quote was entered.")
    if shown.get("storage_simulated"):
        uncertainties.append("Storage availability is simulated (directory listing only — not a confirmed booking).")
    snap_fresh = (shown.get("price_provenance") or {}).get("freshness")
    if snap_fresh in ("older", "stale", "unavailable"):
        uncertainties.append(f"Latest mandi price observation is marked '{snap_fresh}', not today's live auction.")

    reasons_wrong = [
        "Sudden arrival surges at the destination mandi can push auction prices below historical percentiles.",
        "Actual transport wait times, road delays, or high ambient heat (>30C) can increase spoilage beyond estimates.",
        "Shared truck pooling depends on reaching minimum vehicle load; solo transport costs more per quintal.",
    ]
    if debt:
        reasons_wrong.append("If your local trader advance is tied to selling to him, moving the lot may require prior settlement.")

    res = {
        "crop": crop,
        "qty": qty,
        "location": req["location"],
        "ready_date": (today + timedelta(days=ready)).isoformat(),
        "urgent_cash": urgent_cash,
        "options": [local] + per,
        "best": shown,
        "recommendation": rec,
        "debt": debt,
        "forecast_honesty": honesty,
        "why": why,
        "uncertainties": uncertainties,
        "reasons_wrong": reasons_wrong,
    }
    res["price_data"] = prices.status(crop)
    if refresh_error:
        res["price_refresh_warning"] = refresh_error

    if persist:
        ranges = {o["mandi"]: [o["price_lo"], o["price_hi"]] for o in res["options"]}
        with db.conn() as c:
            cur = c.execute(
                "INSERT INTO advice(ts,farmer,crop,qty,ready_date,ranges,result) VALUES(?,?,?,?,?,?,?)",
                (_now(), farmer_id(phone), crop, qty, res["ready_date"], json.dumps(ranges), json.dumps(res)),
            )
            res["advice_id"] = cur.lastrowid
    return res


def advise_from_text(text, phone, lang, trader_quote=None, debt=None):
    """Returns (spoken reply, result or None)."""
    p = nlu.parse(text)
    if not (p["crop"] and p["qty"] and p["location"]):
        return i18n.need(lang), None
    res = advise({**p, "trader_quote": trader_quote, "debt": debt}, phone)
    if "error" in res:
        return i18n.nodata(lang), None
    return i18n.render(res, lang), res