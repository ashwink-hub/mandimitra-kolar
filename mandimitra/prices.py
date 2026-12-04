import csv, json, os, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from . import config, db


class PriceFeedError(Exception):
    pass


SOURCE_CATEGORY = {
    "data_gov_api": "Official observed data",
    "operator_csv": "Official historical CSV (operator imported)",
    "partner_reported": "Partner-reported data",
    "farmer_reported": "Farmer-reported data",
    "synthetic_demo": "Synthetic demonstration data",
}


def _use_pg() -> bool:
    return db.is_postgres()


def _normalize_mandi(name: str) -> str:
    clean = str(name or "").replace(" APMC", "").replace(" apmc", "").strip().title()
    return "Srinivaspur" if clean.lower() == "srinivasapur" else clean


def freshness_label(obs_date: date | None, today: date | None = None) -> str:
    if obs_date is None:
        return "unavailable"
    ref = today or date.today()
    age = (ref - obs_date).days
    if age <= 2:
        return "fresh"
    if age <= 7:
        return "older"
    return "stale"


def series(crop, mandi, days=400, official_only=False):
    if _use_pg():
        where_src = "AND source != 'synthetic_demo'" if official_only else ""
        with db.conn() as c:
            rows = c.execute(
                f"""
                SELECT price_date, modal_price
                FROM mandi_prices
                WHERE LOWER(crop) = LOWER(?) AND LOWER(mandi) = LOWER(?) {where_src}
                ORDER BY price_date DESC
                LIMIT ?
                """,
                (crop, _normalize_mandi(mandi), days),
            ).fetchall()
        return {r["price_date"]: float(r["modal_price"]) for r in rows}

    if official_only:
        meta = status(crop)
        if meta.get("source") == "synthetic_demo":
            return {}
    with db.conn() as c:
        rows = c.execute(
            "SELECT date, modal FROM prices WHERE crop=? AND mandi=? ORDER BY date DESC LIMIT ?",
            (crop, mandi, days),
        ).fetchall()
    return {date.fromisoformat(r["date"]): r["modal"] for r in rows}


def market_snapshot(crop, mandi, today=None, official_only=False):
    """Returns latest quote with full provenance, min/max/modal prices, and freshness."""
    norm_mandi = _normalize_mandi(mandi)
    if _use_pg():
        where_src = "AND source != 'synthetic_demo'" if official_only else ""
        with db.conn() as c:
            r = c.execute(
                f"""
                SELECT price_date, min_price, max_price, modal_price, source, updated_at
                FROM mandi_prices
                WHERE LOWER(crop) = LOWER(?) AND LOWER(mandi) = LOWER(?) {where_src}
                ORDER BY price_date DESC
                LIMIT 1
                """,
                (crop, norm_mandi),
            ).fetchone()
        if not r:
            return {"crop": crop, "mandi": norm_mandi, "freshness": "unavailable", "source": "none"}
        obs = r["price_date"]
        src = r["source"]
        return {
            "crop": crop,
            "mandi": norm_mandi,
            "min_price": float(r["min_price"]),
            "max_price": float(r["max_price"]),
            "modal_price": float(r["modal_price"]),
            "unit": "Rs/quintal",
            "observation_date": obs.isoformat(),
            "source": src,
            "source_category": SOURCE_CATEGORY.get(src, "Unknown source"),
            "retrieved_at": r["updated_at"].isoformat() if r["updated_at"] else None,
            "freshness": freshness_label(obs, today),
        }

    meta = status(crop)
    src = meta.get("source", "unknown")
    if official_only and src == "synthetic_demo":
        return {"crop": crop, "mandi": norm_mandi, "freshness": "unavailable", "source": "none"}
    with db.conn() as c:
        r = c.execute(
            "SELECT date, modal FROM prices WHERE crop=? AND mandi=? ORDER BY date DESC LIMIT 1",
            (crop, mandi),
        ).fetchone()
    if not r:
        return {"crop": crop, "mandi": norm_mandi, "freshness": "unavailable", "source": "none"}
    obs = date.fromisoformat(r["date"])
    return {
        "crop": crop,
        "mandi": norm_mandi,
        "min_price": float(r["modal"]),
        "max_price": float(r["modal"]),
        "modal_price": float(r["modal"]),
        "unit": "Rs/quintal",
        "observation_date": obs.isoformat(),
        "source": src,
        "source_category": SOURCE_CATEGORY.get(src, "Unknown source"),
        "retrieved_at": meta.get("refreshed_at"),
        "freshness": freshness_label(obs, today),
    }


def upsert(rows, source="data_gov_api"):
    if _use_pg():
        with db.conn() as c:
            for arrival, mandi, crop, modal in rows:
                c.execute(
                    """
                    INSERT INTO mandi_prices (mandi, crop, price_date, min_price, max_price, modal_price, source)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (mandi, crop, price_date) DO UPDATE SET
                        modal_price = EXCLUDED.modal_price,
                        source = EXCLUDED.source,
                        updated_at = NOW()
                    """,
                    (_normalize_mandi(mandi), crop.lower(), arrival, modal, modal, modal, source),
                )
        return

    with db.conn() as c:
        # Prevent source contamination in SQLite when upgrading from synthetic_demo to official data
        if source != "synthetic_demo":
            for crop_name in {r[2] for r in rows}:
                meta = c.execute("SELECT source FROM price_meta WHERE crop=?", (crop_name,)).fetchone()
                if meta and meta["source"] == "synthetic_demo":
                    c.execute("DELETE FROM prices WHERE crop=?", (crop_name,))
        c.executemany("INSERT OR REPLACE INTO prices VALUES(?,?,?,?)", rows)


def _mark(crop, source, detail=""):
    if _use_pg():
        return
    with db.conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO price_meta(crop,source,refreshed_at,detail) VALUES(?,?,?,?)",
            (crop, source, datetime.now(timezone.utc).isoformat(), detail),
        )


def status(crop=None):
    if _use_pg():
        with db.conn() as c:
            if crop:
                row = c.execute(
                    """
                    SELECT source, MAX(updated_at) AS refreshed_at, MAX(price_date) AS latest_date, COUNT(*) AS cnt
                    FROM mandi_prices
                    WHERE LOWER(crop) = LOWER(?)
                    GROUP BY source
                    ORDER BY MAX(price_date) DESC
                    LIMIT 1
                    """,
                    (crop,),
                ).fetchone()
                if not row:
                    return {"source": "unknown", "refreshed_at": None, "latest_date": None, "freshness": "unavailable", "detail": "No imported prices in Postgres"}
                return {
                    "source": row["source"],
                    "source_category": SOURCE_CATEGORY.get(row["source"], "Unknown"),
                    "refreshed_at": row["refreshed_at"].isoformat() if row["refreshed_at"] else None,
                    "latest_date": row["latest_date"].isoformat() if row["latest_date"] else None,
                    "freshness": freshness_label(row["latest_date"]),
                    "detail": f"Neon PostgreSQL ({row['cnt']} records, latest {row['latest_date']})",
                }
            rows = c.execute(
                """
                SELECT crop, source, MAX(updated_at) AS refreshed_at, MAX(price_date) AS latest_date, COUNT(*) AS cnt
                FROM mandi_prices
                GROUP BY crop, source
                ORDER BY crop
                """
            ).fetchall()
            return [
                {
                    "crop": r["crop"],
                    "source": r["source"],
                    "source_category": SOURCE_CATEGORY.get(r["source"], "Unknown"),
                    "refreshed_at": r["refreshed_at"].isoformat() if r["refreshed_at"] else None,
                    "latest_date": r["latest_date"].isoformat() if r["latest_date"] else None,
                    "freshness": freshness_label(r["latest_date"]),
                    "detail": f"Neon PostgreSQL ({r['cnt']} records, latest {r['latest_date']})",
                }
                for r in rows
            ]

    with db.conn() as c:
        if crop:
            row = c.execute("SELECT source,refreshed_at,detail FROM price_meta WHERE crop=?", (crop,)).fetchone()
            if not row:
                return {"source": "unknown", "refreshed_at": None, "detail": "No imported prices"}
            d = dict(row)
            d["source_category"] = SOURCE_CATEGORY.get(d["source"], "Unknown")
            return d
        return [
            dict(r) | {"crop": r["crop"], "source_category": SOURCE_CATEGORY.get(r["source"], "Unknown")}
            for r in c.execute("SELECT crop,source,refreshed_at,detail FROM price_meta")
        ]


def _parse_date(s):
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(s)


def ingest_agmarknet_csv(path):
    """data.gov.in export columns: Arrival_Date, Market, Commodity, Modal_Price (Rs/quintal)."""
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            try:
                crop = r["Commodity"].strip().lower()
                if crop not in ("tomato", "onion", "potato", "chilli"):
                    continue
                price = float(r["Modal_Price"])
                if price <= 0:
                    continue
                out.append((_parse_date(r["Arrival_Date"]).isoformat(), _normalize_mandi(r["Market"]), crop, price))
            except (KeyError, ValueError):
                continue
    upsert(out, source="operator_csv")
    for crop in {r[2] for r in out}:
        _mark(crop, "operator_csv", "Imported from a CSV supplied by the operator")
    return len(out)


def has_prices():
    if _use_pg():
        with db.conn() as c:
            return c.execute("SELECT 1 FROM mandi_prices LIMIT 1").fetchone() is not None
    with db.conn() as c:
        return c.execute("SELECT 1 FROM prices LIMIT 1").fetchone() is not None


def seed_demo(today=None):
    """SYNTHETIC prices for demos and tests only. Never use in production."""
    if _use_pg():
        return
    if config.LIVE_FARMER_MODE or (config.ENV == "prod" and not config.DEMO_MODE):
        raise RuntimeError("Synthetic demo prices cannot be loaded in production or live mode")
    import random, math

    rnd = random.Random(7)
    today = today or date.today()
    rows = []
    base = {"tomato": 1200, "onion": 1800}
    off = {"Kolar": 0, "Chintamani": 40, "Srinivaspur": 20, "Malur": 60, "Yeshwanthpur": 350}
    for crop, b in base.items():
        for m, o in off.items():
            p = float(b + o)
            for i in range(400, -1, -1):
                p = max(300.0, p * math.exp(rnd.gauss(0, 0.03)) + (b + o - p) * 0.05)
                rows.append(((today - timedelta(days=i)).isoformat(), m, crop, round(p)))
    upsert(rows, source="synthetic_demo")
    for crop in base:
        _mark(crop, "synthetic_demo", "Synthetic demonstration prices; never use for farmer decisions")


def _field(record, name):
    wanted = name.lower().replace("_", "")
    for key, value in record.items():
        if key.lower().replace("_", "") == wanted:
            return value
    return None


def _is_fresh(crop, ttl_minutes=60):
    meta = status(crop)
    ts = meta.get("refreshed_at")
    if not ts or meta.get("source") != "data_gov_api":
        return False
    if meta.get("freshness") in ("stale", "unavailable"):
        return False
    try:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(ts)
        return age < timedelta(minutes=ttl_minutes)
    except ValueError:
        return False


def refresh_data_gov(crop, force=False, ttl_minutes=60):
    """Fetch Kolar's latest official rows with a TTL cache so live calls don't block every farmer query."""
    if crop not in ("tomato", "onion", "potato", "chilli"):
        raise PriceFeedError("Unsupported crop")
    if not force and _is_fresh(crop, ttl_minutes=ttl_minutes):
        return 0
    if not config.DATA_GOV_API_KEY:
        raise PriceFeedError("MM_DATA_GOV_API_KEY is not configured")
    parsed = urllib.parse.urlparse(config.DATA_GOV_PRICE_URL)
    if parsed.scheme != "https" or parsed.hostname != "api.data.gov.in":
        raise PriceFeedError("MM_DATA_GOV_PRICE_URL must use https://api.data.gov.in")

    params = {
        "api-key": config.DATA_GOV_API_KEY,
        "format": "json",
        "limit": "1000",
        "filters[state]": "Karnataka",
        "filters[district]": config.PILOT_DISTRICT,
        "filters[commodity]": crop.title(),
    }
    url = config.DATA_GOV_PRICE_URL + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=12) as response:
            payload = json.loads(response.read())
    except Exception as error:
        raise PriceFeedError("Official price service could not be reached") from error

    records = payload.get("records")
    if not isinstance(records, list):
        raise PriceFeedError("Official price service returned no records")

    rows = []
    for record in records:
        try:
            commodity = str(_field(record, "Commodity") or "").strip().lower()
            if crop not in commodity:
                continue
            market = _normalize_mandi(_field(record, "Market"))
            modal = float(_field(record, "Modal_Price"))
            arrival = _parse_date(str(_field(record, "Arrival_Date"))).isoformat()
            if market and modal > 0:
                rows.append((arrival, market, crop, modal))
        except (TypeError, ValueError):
            continue

    if not rows:
        raise PriceFeedError("Official service returned no usable Kolar price rows")
    upsert(rows, source="data_gov_api")
    _mark(crop, "data_gov_api", "Latest Kolar rows retrieved from the configured data.gov.in API")
    return len(rows)