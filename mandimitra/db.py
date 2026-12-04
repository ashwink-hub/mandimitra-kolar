import atexit
import contextlib
import os
import re
import sqlite3
import threading
from . import config

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS prices(date TEXT, mandi TEXT, crop TEXT, modal REAL, PRIMARY KEY(date,mandi,crop));
CREATE TABLE IF NOT EXISTS advice(id INTEGER PRIMARY KEY, ts TEXT, farmer TEXT, crop TEXT, qty REAL,
  ready_date TEXT, ranges TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, ts TEXT, advice_id INTEGER, farmer TEXT,
  kind TEXT, mandi TEXT, target_date TEXT, qty REAL, status TEXT, partner_status TEXT DEFAULT 'pending',
  simulated INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS consents(id INTEGER PRIMARY KEY, ts TEXT, farmer TEXT, purpose TEXT);
CREATE TABLE IF NOT EXISTS outcomes(id INTEGER PRIMARY KEY, ts TEXT, advice_id INTEGER, mandi TEXT,
  price REAL, trader_quote REAL, actual_transport REAL DEFAULT 0, actual_commission REAL DEFAULT 0,
  actual_handling REAL DEFAULT 0, actual_spoilage REAL DEFAULT 0, other_expenses REAL DEFAULT 0,
  followed_rec INTEGER DEFAULT 1, feedback TEXT DEFAULT '', simulated INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS price_meta(crop TEXT PRIMARY KEY, source TEXT, refreshed_at TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS i_adv_farmer ON advice(farmer, id);
CREATE INDEX IF NOT EXISTS i_adv_ts ON advice(ts);
CREATE INDEX IF NOT EXISTS i_book_advice ON bookings(advice_id, kind);
CREATE INDEX IF NOT EXISTS i_book_pool ON bookings(kind, mandi, target_date, status);
CREATE INDEX IF NOT EXISTS i_out_advice ON outcomes(advice_id);
"""

SQLITE_MIGRATIONS = [
    "ALTER TABLE bookings ADD COLUMN partner_status TEXT DEFAULT 'pending'",
    "ALTER TABLE bookings ADD COLUMN simulated INTEGER DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN actual_transport REAL DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN actual_commission REAL DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN actual_handling REAL DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN actual_spoilage REAL DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN other_expenses REAL DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN followed_rec INTEGER DEFAULT 1",
    "ALTER TABLE outcomes ADD COLUMN feedback TEXT DEFAULT ''",
    "ALTER TABLE outcomes ADD COLUMN simulated INTEGER DEFAULT 0",
]

PG_SCHEMA_STATEMENTS = [
    "CREATE TABLE IF NOT EXISTS prices(date TEXT, mandi TEXT, crop TEXT, modal DOUBLE PRECISION, PRIMARY KEY(date,mandi,crop))",
    "CREATE TABLE IF NOT EXISTS advice(id SERIAL PRIMARY KEY, ts TEXT, farmer TEXT, crop TEXT, qty DOUBLE PRECISION, ready_date TEXT, ranges TEXT, result TEXT)",
    "CREATE TABLE IF NOT EXISTS bookings(id SERIAL PRIMARY KEY, ts TEXT, advice_id INTEGER, farmer TEXT, kind TEXT, mandi TEXT, target_date TEXT, qty DOUBLE PRECISION, status TEXT, partner_status TEXT DEFAULT 'pending', simulated INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS consents(id SERIAL PRIMARY KEY, ts TEXT, farmer TEXT, purpose TEXT)",
    "CREATE TABLE IF NOT EXISTS outcomes(id SERIAL PRIMARY KEY, ts TEXT, advice_id INTEGER, mandi TEXT, price DOUBLE PRECISION, trader_quote DOUBLE PRECISION, actual_transport DOUBLE PRECISION DEFAULT 0, actual_commission DOUBLE PRECISION DEFAULT 0, actual_handling DOUBLE PRECISION DEFAULT 0, actual_spoilage DOUBLE PRECISION DEFAULT 0, other_expenses DOUBLE PRECISION DEFAULT 0, followed_rec INTEGER DEFAULT 1, feedback TEXT DEFAULT '', simulated INTEGER DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS price_meta(crop TEXT PRIMARY KEY, source TEXT, refreshed_at TEXT, detail TEXT)",
    "ALTER TABLE bookings ADD COLUMN IF NOT EXISTS simulated INTEGER DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS actual_transport DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS actual_commission DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS actual_handling DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS actual_spoilage DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS other_expenses DOUBLE PRECISION DEFAULT 0",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS followed_rec INTEGER DEFAULT 1",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS feedback TEXT DEFAULT ''",
    "ALTER TABLE outcomes ADD COLUMN IF NOT EXISTS simulated INTEGER DEFAULT 0",
    "CREATE INDEX IF NOT EXISTS i_adv_farmer ON advice(farmer, id)",
    "CREATE INDEX IF NOT EXISTS i_adv_ts ON advice(ts)",
    "CREATE INDEX IF NOT EXISTS i_book_advice ON bookings(advice_id, kind)",
    "CREATE INDEX IF NOT EXISTS i_book_pool ON bookings(kind, mandi, target_date, status)",
    "CREATE INDEX IF NOT EXISTS i_out_advice ON outcomes(advice_id)",
]

_SERIAL_INSERT_RE = re.compile(
    r"^\s*INSERT\s+INTO\s+(advice|bookings|consents|outcomes)\b",
    re.IGNORECASE,
)

_INITIALIZED_PATHS = set()
_PG_POOL = None
_PG_INIT_DONE = False
_PG_LOCK = threading.Lock()


def _pg_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if url.startswith(("postgres://", "postgresql://")):
        return url
    return ""


def is_postgres() -> bool:
    return bool(_pg_url()) and config.DB_PATH != ":memory:"


class _HybridRow:
    """Matches sqlite3.Row: supports row['col'], row[0], dict(row), and unpacking."""

    __slots__ = ("_cols", "_vals", "_map")

    def __init__(self, cols, vals):
        self._cols = tuple(cols)
        self._vals = tuple(vals)
        self._map = dict(zip(self._cols, self._vals))

    def keys(self):
        return self._cols

    def get(self, key, default=None):
        return self._map.get(key, default)

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._vals[key]
        return self._map[key]

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)

    def __contains__(self, key):
        return key in self._map

    def __repr__(self):
        return repr(self._map)


def _hybrid_row_factory(cursor):
    cols = [d.name for d in cursor.description] if cursor.description else []

    def make_row(values):
        return _HybridRow(cols, values)

    return make_row


def _translate_sql(sql: str):
    q = sql.strip().replace("?", "%s")
    upper = q.upper()

    if upper.startswith("INSERT OR REPLACE INTO PRICES"):
        q = re.sub(r"(?i)^INSERT\s+OR\s+REPLACE\s+INTO", "INSERT INTO", q)
        q += " ON CONFLICT (date, mandi, crop) DO UPDATE SET modal = EXCLUDED.modal"
    elif upper.startswith("INSERT OR REPLACE INTO PRICE_META"):
        q = re.sub(r"(?i)^INSERT\s+OR\s+REPLACE\s+INTO", "INSERT INTO", q)
        q += " ON CONFLICT (crop) DO UPDATE SET source = EXCLUDED.source, refreshed_at = EXCLUDED.refreshed_at, detail = EXCLUDED.detail"
    elif upper.startswith("INSERT OR IGNORE INTO"):
        q = re.sub(r"(?i)^INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", q)
        q += " ON CONFLICT DO NOTHING"

    wants_id = bool(_SERIAL_INSERT_RE.match(q)) and "RETURNING" not in q.upper()
    if wants_id:
        q = q.rstrip(";") + " RETURNING id"
    return q, wants_id


class _PgCursor:
    def __init__(self, cur, lastrowid=None):
        self._cur = cur
        self.lastrowid = lastrowid

    @property
    def rowcount(self):
        return self._cur.rowcount

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    def fetchmany(self, size=None):
        return self._cur.fetchmany(size)

    def __iter__(self):
        return iter(self._cur)

    def close(self):
        self._cur.close()


class _PgConn:
    def __init__(self, raw_conn):
        self._conn = raw_conn
        self._cursors = []

    def execute(self, sql, params=()):
        q, wants_id = _translate_sql(sql)
        cur = self._conn.cursor(row_factory=_hybrid_row_factory)
        self._cursors.append(cur)
        cur.execute(q, params)
        lastrowid = None
        if wants_id:
            row = cur.fetchone()
            lastrowid = row[0] if row else None
        return _PgCursor(cur, lastrowid)

    def executemany(self, sql, seq_of_params):
        q, _ = _translate_sql(sql)
        cur = self._conn.cursor(row_factory=_hybrid_row_factory)
        self._cursors.append(cur)
        cur.executemany(q, seq_of_params)
        return _PgCursor(cur)

    def close_cursors(self):
        for cur in self._cursors:
            try:
                cur.close()
            except Exception:
                pass
        self._cursors.clear()


def _get_pg_pool():
    global _PG_POOL, _PG_INIT_DONE
    if _PG_POOL is not None:
        return _PG_POOL

    with _PG_LOCK:
        if _PG_POOL is None:
            from psycopg_pool import ConnectionPool

            _PG_POOL = ConnectionPool(
                conninfo=_pg_url(),
                min_size=1,
                max_size=5,
                max_idle=60,
                check=ConnectionPool.check_connection,
            )
            atexit.register(_PG_POOL.close)

        if not _PG_INIT_DONE:
            with _PG_POOL.connection() as raw:
                with raw.cursor() as cur:
                    for stmt in PG_SCHEMA_STATEMENTS:
                        cur.execute(stmt)
                raw.commit()
            _PG_INIT_DONE = True

    return _PG_POOL


def _init_sqlite(c, path):
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SQLITE_SCHEMA)
    for stmt in SQLITE_MIGRATIONS:
        try:
            c.execute(stmt)
        except sqlite3.OperationalError:
            pass
    if path != ":memory:":
        _INITIALIZED_PATHS.add(path)


@contextlib.contextmanager
def conn():
    if is_postgres():
        pool = _get_pg_pool()
        with pool.connection() as raw:
            wrapper = _PgConn(raw)
            try:
                yield wrapper
                raw.commit()
            except Exception:
                raw.rollback()
                raise
            finally:
                wrapper.close_cursors()
        return

    path = config.DB_PATH
    c = sqlite3.connect(path, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=15000")
    if path not in _INITIALIZED_PATHS:
        _init_sqlite(c, path)
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()