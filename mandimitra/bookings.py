import json
from datetime import date, timedelta, datetime, timezone
from . import config, db, partners


class Refused(Exception):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def latest_advice_id(farmer, max_age_hours=24):
    cut = (datetime.now(timezone.utc) - timedelta(hours=max_age_hours)).isoformat()
    with db.conn() as c:
        r = c.execute(
            "SELECT id FROM advice WHERE farmer=? AND ts>=? ORDER BY id DESC LIMIT 1",
            (farmer, cut),
        ).fetchone()
    return r["id"] if r else None


def book(kind, advice_id, farmer, confirmed, data_consent=False, simulated=False):
    """Nothing is booked without the farmer's explicit yes. Enforces truck capacity and partner verification."""
    if not config.advice_enabled():
        raise Refused("Service is not enabled yet")
    if not confirmed:
        raise Refused("Farmer has not said yes")
    sim_flag = 1 if simulated else 0

    with db.conn() as c:
        a = c.execute("SELECT * FROM advice WHERE id=?", (advice_id,)).fetchone()
        if not a:
            raise Refused("Unknown advice")
        if farmer and a["farmer"] and a["farmer"] != farmer:
            raise Refused("Advice belongs to another farmer")
        if c.execute("SELECT 1 FROM bookings WHERE advice_id=? AND kind=?", (advice_id, kind)).fetchone():
            raise Refused("Already booked")

        res = json.loads(a["result"])
        best = res["best"]
        target = (date.fromisoformat(a["ready_date"]) + timedelta(days=best["hold_days"])).isoformat()

        if kind in ("truck", "storage") and res["recommendation"]["action"] == "sell_local":
            raise Refused("No move was recommended for this lot")
        if kind == "storage":
            if not best.get("storage_name"):
                raise Refused("No verified storage option")
            if best.get("storage_simulated") and config.LIVE_FARMER_MODE and not simulated:
                raise Refused("Storage availability is unverified; cannot place live booking")
        if kind == "loan_lead":
            if not data_consent:
                raise Refused("Consent to share data with a lender is required")
            c.execute("INSERT INTO consents(ts,farmer,purpose) VALUES(?,?,?)", (_now(), a["farmer"], "loan_lead"))

        if kind == "truck":
            cur_load = c.execute(
                "SELECT COALESCE(SUM(qty), 0) AS q FROM bookings "
                "WHERE kind='truck' AND mandi=? AND target_date=? "
                "AND status IN ('pooling','confirmed') AND COALESCE(simulated, 0)=?",
                (best["mandi"], target, sim_flag),
            ).fetchone()["q"]
            if cur_load + a["qty"] > config.MAX_TRUCK_LOAD_Q:
                rem = max(0.0, round(config.MAX_TRUCK_LOAD_Q - cur_load, 1))
                raise Refused(
                    f"Vehicle capacity exceeded ({cur_load:.1f}q already booked of {config.MAX_TRUCK_LOAD_Q:.0f}q max; {rem}q remaining)"
                )

        status = "pooling" if kind == "truck" else "requested"
        cur = c.execute(
            "INSERT INTO bookings(ts,advice_id,farmer,kind,mandi,target_date,qty,status,simulated) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (_now(), advice_id, a["farmer"], kind, best["mandi"], target, a["qty"], status, sim_flag),
        )
        out = {
            "booking_id": cur.lastrowid,
            "status": status,
            "mandi": best["mandi"],
            "target_date": target,
            "simulated": bool(sim_flag),
        }
        ids = [] if (kind == "truck" or simulated) else [cur.lastrowid]

        if kind == "truck":
            tot = c.execute(
                "SELECT COALESCE(SUM(qty), 0) AS q FROM bookings "
                "WHERE kind='truck' AND mandi=? AND target_date=? "
                "AND status IN ('pooling','confirmed') AND COALESCE(simulated, 0)=?",
                (best["mandi"], target, sim_flag),
            ).fetchone()["q"]
            if tot >= config.MIN_TRUCK_LOAD_Q:
                if not simulated:
                    ids = [
                        r["id"]
                        for r in c.execute(
                            "SELECT id FROM bookings WHERE kind='truck' AND mandi=? AND target_date=? "
                            "AND status='pooling' AND COALESCE(simulated, 0)=0",
                            (best["mandi"], target),
                        )
                    ]
                c.execute(
                    "UPDATE bookings SET status='confirmed' WHERE kind='truck' AND mandi=? AND target_date=? "
                    "AND status='pooling' AND COALESCE(simulated, 0)=?",
                    (best["mandi"], target, sim_flag),
                )
                out["status"] = "confirmed"
            out["pooled_quintals"] = round(tot, 2)
            out["min_load_quintals"] = config.MIN_TRUCK_LOAD_Q
            out["max_capacity_quintals"] = config.MAX_TRUCK_LOAD_Q
            out["remaining_capacity_quintals"] = max(0.0, round(config.MAX_TRUCK_LOAD_Q - tot, 2))
            out["farmer_cost_share_pct"] = round((a["qty"] / max(tot, 1e-6)) * 100.0, 1)

    if ids:
        _dispatch(ids)  # network calls happen outside the DB transaction
    return out


def _dispatch(ids):
    for i in ids:
        with db.conn() as c:
            r = c.execute(
                "SELECT b.*, a.crop FROM bookings b JOIN advice a ON a.id=b.advice_id WHERE b.id=?",
                (i,),
            ).fetchone()
        if not r:
            continue
        ps = partners.notify(
            r["kind"],
            {
                "booking_id": r["id"],
                "kind": r["kind"],
                "crop": r["crop"],
                "quintals": r["qty"],
                "mandi": r["mandi"],
                "target_date": r["target_date"],
                "farmer_ref": r["farmer"],
            },
        )
        with db.conn() as c:
            c.execute("UPDATE bookings SET partner_status=? WHERE id=?", (ps, i))


def retry_failed():
    with db.conn() as c:
        ids = [
            r["id"]
            for r in c.execute(
                "SELECT id FROM bookings WHERE partner_status='failed' AND COALESCE(simulated, 0)=0 "
                "AND (kind!='truck' OR status='confirmed')"
            )
        ]
    _dispatch(ids)
    return len(ids)


def record_outcome(
    advice_id,
    mandi,
    price,
    trader_quote=None,
    actual_transport=0.0,
    actual_commission=0.0,
    actual_handling=0.0,
    actual_spoilage=0.0,
    other_expenses=0.0,
    followed_rec=True,
    feedback="",
    simulated=False,
):
    """Records an actual completed sale for Farmer Benefit Tracking (never mixes simulated with real)."""
    if price < 0:
        raise Refused("Selling price cannot be negative")
    for val in (actual_transport, actual_commission, actual_handling, actual_spoilage, other_expenses):
        if val < 0:
            raise Refused("Expense values cannot be negative")
    with db.conn() as c:
        a = c.execute("SELECT qty, result FROM advice WHERE id=?", (advice_id,)).fetchone()
        if not a:
            raise Refused("Unknown advice")
        c.execute(
            "INSERT INTO outcomes(ts,advice_id,mandi,price,trader_quote,actual_transport,"
            "actual_commission,actual_handling,actual_spoilage,other_expenses,followed_rec,feedback,simulated) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                _now(),
                advice_id,
                mandi,
                price,
                trader_quote,
                actual_transport,
                actual_commission,
                actual_handling,
                actual_spoilage,
                other_expenses,
                1 if followed_rec else 0,
                feedback or "",
                1 if simulated else 0,
            ),
        )
        qty = float(a["qty"])
        gross_lot = price * qty
        expenses_lot = actual_transport + actual_commission + actual_handling + actual_spoilage + other_expenses
        net_lot = gross_lot - expenses_lot
        addl = round(net_lot - (trader_quote * qty), 2) if trader_quote else None
        return {
            "advice_id": advice_id,
            "actual_gross_lot_rs": round(gross_lot, 2),
            "actual_expenses_lot_rs": round(expenses_lot, 2),
            "actual_net_realization_rs": round(net_lot, 2),
            "additional_net_vs_trader_rs": addl,
            "simulated": bool(simulated),
        }


def metrics():
    """Backwards-compatible outcome accuracy & gain summary (excludes simulated records)."""
    with db.conn() as c:
        rows = c.execute(
            "SELECT o.mandi, o.price, o.trader_quote, a.ranges "
            "FROM outcomes o JOIN advice a ON a.id=o.advice_id "
            "WHERE COALESCE(o.simulated, 0)=0"
        ).fetchall()
    inside = n = 0
    gains = []
    for r in rows:
        rng = json.loads(r["ranges"]).get(r["mandi"])
        if rng:
            n += 1
            inside += rng[0] <= r["price"] <= rng[1]
        if r["trader_quote"]:
            gains.append(r["price"] / r["trader_quote"] - 1)
    gains.sort()
    return {
        "outcomes": len(rows),
        "forecast_honesty": round(inside / n, 3) if n else None,
        "median_gain_vs_trader_quote": round(gains[len(gains) // 2], 3) if gains else None,
    }


def benefit_summary(include_simulated=False):
    """FPO Farmer Benefit Tracker summary strictly separating real vs. simulated outcomes."""
    sim_filter = "" if include_simulated else "WHERE COALESCE(o.simulated, 0)=0"
    with db.conn() as c:
        adv_stats = c.execute(
            "SELECT COUNT(*) AS recs, COUNT(DISTINCT farmer) AS farmers FROM advice"
        ).fetchone()
        repeat_cnt = c.execute(
            "SELECT COUNT(*) AS cnt FROM (SELECT farmer FROM advice WHERE farmer != '' GROUP BY farmer HAVING COUNT(*) >= 2) sub"
        ).fetchone()["cnt"]
        sim_cnt = c.execute("SELECT COUNT(*) AS cnt FROM outcomes WHERE COALESCE(simulated, 0)=1").fetchone()["cnt"]
        rows = c.execute(
            f"SELECT o.*, a.qty, a.crop, a.result FROM outcomes o JOIN advice a ON a.id=o.advice_id {sim_filter}"
        ).fetchall()

    followed = 0
    addl_gains = []
    complete = 0
    est_vs_act = []

    for r in rows:
        qty = float(r["qty"])
        if r["followed_rec"]:
            followed += 1
        gross = r["price"] * qty
        expenses = (
            (r["actual_transport"] or 0.0)
            + (r["actual_commission"] or 0.0)
            + (r["actual_handling"] or 0.0)
            + (r["actual_spoilage"] or 0.0)
            + (r["other_expenses"] or 0.0)
        )
        actual_net = gross - expenses
        if r["trader_quote"]:
            complete += 1
            addl_gains.append(actual_net - (r["trader_quote"] * qty))
        try:
            res_obj = json.loads(r["result"])
            est_net = float(res_obj["best"]["net_mid"]) * qty
        except Exception:
            est_net = None
        est_vs_act.append(
            {
                "advice_id": r["advice_id"],
                "crop": r["crop"],
                "mandi": r["mandi"],
                "estimated_net_rs": round(est_net, 2) if est_net is not None else None,
                "actual_net_rs": round(actual_net, 2),
                "simulated": bool(r["simulated"]),
            }
        )

    addl_gains.sort()
    n_out = len(rows)
    return {
        "data_scope": "includes_simulated" if include_simulated else "actual_farmers_only",
        "simulated_outcomes_excluded": 0 if include_simulated else sim_cnt,
        "farmers_assisted": adv_stats["farmers"],
        "recommendations_generated": adv_stats["recs"],
        "repeat_farmers": repeat_cnt,
        "completed_sales": n_out,
        "recommendations_followed": followed,
        "median_additional_net_rs": round(addl_gains[len(addl_gains) // 2], 2) if addl_gains else None,
        "total_additional_net_rs": round(sum(addl_gains), 2) if addl_gains else 0.0,
        "data_completeness_pct": round((complete / n_out) * 100.0, 1) if n_out else 0.0,
        "estimated_vs_actual": est_vs_act[:20],
    }


def _erase(c, where, args):
    ids = [r["id"] for r in c.execute(f"SELECT id FROM advice WHERE {where}", args)]
    for i in ids:
        for t in ("outcomes", "bookings"):
            c.execute(f"DELETE FROM {t} WHERE advice_id=?", (i,))
        c.execute("DELETE FROM advice WHERE id=?", (i,))
    return len(ids)


def delete_farmer(farmer):
    """Right to erasure: removes all advice, bookings, outcomes and consents for one farmer."""
    if not farmer:
        return 0
    with db.conn() as c:
        n = _erase(c, "farmer=?", (farmer,))
        c.execute("DELETE FROM consents WHERE farmer=?", (farmer,))
        c.execute("DELETE FROM bookings WHERE farmer=?", (farmer,))
    return n


def purge_older_than(days):
    cut = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db.conn() as c:
        n = _erase(c, "ts<?", (cut,))
        c.execute("DELETE FROM consents WHERE ts<?", (cut,))
    return n


def active_pools(include_simulated=False):
    """Returns active shared-truck pools grouped by mandi, target date, and simulation flag."""
    sim_clause = "" if include_simulated else "AND COALESCE(simulated, 0)=0"
    with db.conn() as c:
        rows = c.execute(
            f"SELECT mandi, target_date, COALESCE(simulated, 0) AS sim, "
            f"SUM(qty) AS pooled_q, COUNT(*) AS farmers, "
            f"MAX(CASE WHEN status='confirmed' THEN 1 ELSE 0 END) AS is_confirmed "
            f"FROM bookings WHERE kind='truck' AND status IN ('pooling','confirmed') {sim_clause} "
            f"GROUP BY mandi, target_date, COALESCE(simulated, 0) "
            f"ORDER BY target_date ASC LIMIT 20"
        ).fetchall()
    target = max(1.0, config.MIN_TRUCK_LOAD_Q)
    max_cap = max(target, config.MAX_TRUCK_LOAD_Q)
    return [
        {
            "mandi": r["mandi"],
            "target_date": r["target_date"],
            "pooled_quintals": round(r["pooled_q"], 1),
            "target_quintals": target,
            "max_capacity_quintals": max_cap,
            "remaining_capacity_quintals": max(0.0, round(max_cap - r["pooled_q"], 1)),
            "fill_pct": min(100, int(round(r["pooled_q"] / target * 100))),
            "farmers": r["farmers"],
            "status": "confirmed" if r["is_confirmed"] else "pooling",
            "simulated": bool(r["sim"]),
            "label": "SIMULATED DEMONSTRATION" if r["sim"] else "Confirmed farmer pool",
        }
        for r in rows
    ]