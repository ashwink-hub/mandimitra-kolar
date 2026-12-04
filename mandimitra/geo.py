import csv, math, functools
from dataclasses import dataclass
from datetime import date
from . import config

VALID_VERIFICATION_STATUSES = (
    "directory_listed",
    "contacted",
    "details_verified",
    "operationally_onboarded",
    "availability_confirmed",
)


@dataclass(frozen=True)
class Mandi:
    name: str
    lat: float
    lon: float
    fee: float


@dataclass(frozen=True)
class Store:
    name: str
    lat: float
    lon: float
    cold: bool
    cost: float
    cap: float
    partner_id: str = ""
    address: str = ""
    contact_person: str = ""
    contact_info: str = ""
    facility_type: str = "cold_storage"
    supported_crops: tuple = ()
    available_cap: float = 0.0
    verification_status: str = "directory_listed"
    verification_date: str = ""
    last_availability_check: str = ""
    notes: str = ""

    def supports_crop(self, crop: str) -> bool:
        return (not self.supported_crops) or (crop.lower() in self.supported_crops)

    def availability_expired(self, today=None) -> bool:
        if not self.last_availability_check:
            return True
        try:
            checked = date.fromisoformat(self.last_availability_check)
        except ValueError:
            return True
        ref = today or date.today()
        return (ref - checked).days > config.STORAGE_AVAILABILITY_TTL_DAYS

    def is_actionable(self, today=None, required_q: float = 0.0) -> bool:
        return (
            self.verification_status == "availability_confirmed"
            and not self.availability_expired(today)
            and self.available_cap >= max(required_q, 0.01)
        )

    def availability_notice(self, today=None, required_q: float = 0.0) -> str:
        if self.is_actionable(today, required_q):
            return f"Availability confirmed ({self.available_cap:.0f}q free as of {self.last_availability_check})"
        if self.verification_status == "availability_confirmed" and self.availability_expired(today):
            return "Availability confirmation expired — re-verify before booking"
        return "Simulated availability — not a confirmed booking"


def haversine(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def road_km(a, b):
    return haversine(a, b) * config.ROAD_FACTOR


@functools.lru_cache(None)
def mandis():
    with open(config.DATA_DIR / "mandis.csv", encoding="utf-8") as f:
        return tuple(
            Mandi(r["name"], float(r["lat"]), float(r["lon"]), float(r["fee_per_q"]))
            for r in csv.DictReader(f)
        )


@functools.lru_cache(None)
def stores(only_actionable=False, today=None):
    out = []
    with open(config.DATA_DIR / "storage.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            status = (r.get("verification_status") or "directory_listed").strip()
            if status not in VALID_VERIFICATION_STATUSES:
                status = "directory_listed"
            crops = tuple(c.strip().lower() for c in (r.get("supported_crops") or "").split("|") if c.strip())
            st = Store(
                name=r["name"],
                lat=float(r["lat"]),
                lon=float(r["lon"]),
                cold=r["cold"] == "1",
                cost=float(r["cost_per_q_day"]),
                cap=float(r["capacity_q"]),
                partner_id=r.get("partner_id", ""),
                address=r.get("address", ""),
                contact_person=r.get("contact_person", ""),
                contact_info=r.get("contact_phone", ""),
                facility_type=r.get("facility_type", "cold_storage" if r["cold"] == "1" else "dry_warehouse"),
                supported_crops=crops,
                available_cap=float(r.get("available_q") or 0.0),
                verification_status=status,
                verification_date=r.get("verification_date", ""),
                last_availability_check=r.get("last_availability_check", ""),
                notes=r.get("notes", ""),
            )
            if only_actionable and not st.is_actionable(today):
                continue
            out.append(st)
    return tuple(out)


def resolve(location):
    """Known mandi town, or 'lat,lon' sent from a Kisan Mitra's device."""
    loc = (location or "").strip().lower()
    for m in mandis():
        if m.name.lower() == loc:
            return (m.lat, m.lon)
    try:
        a, b = loc.split(",")
        return (float(a), float(b))
    except ValueError:
        return None