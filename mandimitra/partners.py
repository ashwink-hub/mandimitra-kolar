"""Signed webhooks to FPOs, transporters, warehouses and lenders. Receivers verify X-MM-Signature
(hex HMAC-SHA256 of the raw body with MM_PARTNER_SECRET). Payloads carry no phone number."""
import hashlib, hmac, json, logging, urllib.request
from . import config
log = logging.getLogger("mandimitra.partners")
def notify(kind, payload):
    """Returns 'sent', 'failed' or 'not_configured'."""
    url = config.PARTNER_URLS.get(kind)
    if not url: return "not_configured"
    body = json.dumps(payload, sort_keys=True).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
        "X-MM-Signature": hmac.new(config.PARTNER_SECRET.encode(), body, hashlib.sha256).hexdigest()})
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return "sent" if 200 <= r.status < 300 else "failed"
    except Exception as e:
        log.warning("partner %s failed: %s", kind, type(e).__name__); return "failed"
