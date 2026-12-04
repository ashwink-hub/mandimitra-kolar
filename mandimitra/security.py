import base64, hashlib, hmac
from . import config
def farmer_id(phone):
    """Phone numbers are never stored in clear text."""
    return hashlib.sha256((config.SALT + (phone or "")).encode()).hexdigest()[:24] if phone else ""
def twilio_signature_ok(url, params, signature):
    if not config.TWILIO_TOKEN: return config.ENV != "prod"
    s = url + "".join(k + v for k, v in sorted(params.items()))
    mac = base64.b64encode(hmac.new(config.TWILIO_TOKEN.encode(), s.encode(), hashlib.sha1).digest()).decode()
    return hmac.compare_digest(mac, signature or "")
