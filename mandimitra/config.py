import os
from pathlib import Path
ENV = os.getenv("MM_ENV", "dev")
DB_PATH = os.getenv("MM_DB", "mandimitra.db")
DATA_DIR = Path(os.getenv("MM_DATA", Path(__file__).parent / "data"))
API_KEY = os.getenv("MM_API_KEY", "")
SALT = os.getenv("MM_SALT", "dev-salt")
PUBLIC_URL = os.getenv("MM_PUBLIC_URL", "")
TWILIO_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM = os.getenv("TWILIO_FROM_NUMBER", "")
# Cost model: placeholders to calibrate in the field study (proposal section 9).
TRUCK_BASE = 30.0        # Rs per quintal, pooled truck, fixed part
TRUCK_PER_KM = 1.5       # Rs per quintal per road km
ROAD_FACTOR = 1.3
SPEED_KMPH = 30.0
MAX_KM = 80.0
LOCAL_TRADER_DISCOUNT = 0.05   # assumed when no trader quote is given
LOAN_RATE = 0.18               # yearly; cost of waiting
MIN_GAIN_PCT = 0.03
SHRINK_SAFETY = 1.5
MIN_TRUCK_LOAD_Q = 40.0
MAX_TRUCK_LOAD_Q = 100.0
STORAGE_AVAILABILITY_TTL_DAYS = 7
HOLD_OPTIONS = (0, 3, 5)
if ENV == "prod" and (not API_KEY or SALT == "dev-salt"):
    raise RuntimeError("Set MM_API_KEY and MM_SALT in production")
RATE_PER_MIN = int(os.getenv("MM_RATE_PER_MIN", "120"))      # per client IP
PARTNER_SECRET = os.getenv("MM_PARTNER_SECRET", "")
PARTNER_URLS = {k: os.getenv(f"MM_PARTNER_URL_{k.upper()}", "") for k in ("truck", "storage", "buyer_callback", "loan_lead")}
STT_URL = os.getenv("MM_STT_URL", "")
STT_KEY = os.getenv("MM_STT_KEY", "")
RETENTION_DAYS = int(os.getenv("MM_RETENTION_DAYS", "180"))
DATA_GOV_API_KEY = os.getenv("MM_DATA_GOV_API_KEY", "")
DATA_GOV_PRICE_URL = os.getenv("MM_DATA_GOV_PRICE_URL", "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070")
LIVE_PRICE_REFRESH = os.getenv("MM_LIVE_PRICE_REFRESH", "false").lower() == "true"
PILOT_DISTRICT = os.getenv("MM_PILOT_DISTRICT", "Kolar")
FORWARDED_ALLOW_IPS = os.getenv("MM_FORWARDED_ALLOW_IPS", "127.0.0.1")
# These flags are deliberately operator-set attestations, not claims made by the code.
# Live farmer advice remains disabled until the deployment owner has completed the
# verification work described in docs/READINESS.md.
DATA_STATUS = os.getenv("MM_DATA_STATUS", "unverified")
MODEL_CALIBRATED = os.getenv("MM_MODEL_CALIBRATED", "false").lower() == "true"
TRANSLATIONS_REVIEWED = os.getenv("MM_TRANSLATIONS_REVIEWED", "false").lower() == "true"
LIVE_FARMER_MODE = os.getenv("MM_LIVE_FARMER_MODE", "false").lower() == "true"
if DATA_STATUS not in {"unverified", "verified"}:
    raise RuntimeError("MM_DATA_STATUS must be 'unverified' or 'verified'")
if LIVE_FARMER_MODE and not (DATA_STATUS == "verified" and MODEL_CALIBRATED and TRANSLATIONS_REVIEWED):
    raise RuntimeError("Live farmer mode requires verified data, calibrated models, and reviewed translations")

# Public hackathon demo: serves /demo and /demo/api/* with synthetic or imported prices. It NEVER enables live
# farmer advice, never stores anything, never contacts partners. Off by default in prod; on in dev.
DEMO_MODE = os.getenv("MM_DEMO_MODE", "false").lower() == "true"
DEMO_RATE_PER_MIN = int(os.getenv("MM_DEMO_RATE_PER_MIN", "30"))
def demo_enabled():
    return DEMO_MODE or ENV != "prod"
def advice_enabled():
    """False in production until all readiness attestations are set. Enforced for every channel."""
    return ENV != "prod" or LIVE_FARMER_MODE
