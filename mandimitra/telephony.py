import base64, json, re, urllib.parse, urllib.request
from xml.sax.saxutils import escape
from . import config
VOICE = {"hi": "hi-IN", "en": "en-IN", "kn": "kn-IN", "ta": "ta-IN"}
OK = {"en": ("Booked. A helper will confirm the truck.", "Nothing was booked. You can call again anytime."),
      "hi": ("बुक हो गया। एक सहायक ट्रक की पुष्टि करेगा।", "कुछ बुक नहीं हुआ। आप कभी भी दोबारा फ़ोन कर सकते हैं।"),
      "kn": ("ಕಾಯ್ದಿರಿಸಲಾಗಿದೆ. ಒಬ್ಬ ಸಹಾಯಕ ಟ್ರಕ್ ಖಚಿತಪಡಿಸುತ್ತಾರೆ.", "ಏನೂ ಕಾಯ್ದಿರಿಸಿಲ್ಲ. ನೀವು ಯಾವಾಗ ಬೇಕಾದರೂ ಮತ್ತೆ ಕರೆ ಮಾಡಬಹುದು."),
      "ta": ("பதிவு கோரிக்கை எடுக்கப்பட்டது. ஒரு உதவியாளர் லாரியை உறுதிப்படுத்துவார்.", "எதுவும் பதிவு செய்யப்படவில்லை. நீங்கள் எப்போது வேண்டுமானாலும் மீண்டும் அழைக்கலாம்.")}
def say(text, lang): return f'<Say language="{VOICE.get(lang, "en-IN")}">{escape(text)}</Say>'
def twiml(*parts): return '<?xml version="1.0" encoding="UTF-8"?><Response>' + "".join(parts) + "</Response>"
def gather_speech(prompt, lang, action):
    return (f'<Gather input="speech dtmf" language="{VOICE.get(lang, "en-IN")}" speechTimeout="auto" '
            f'timeout="6" action="{escape(action)}" method="POST">{say(prompt, lang)}</Gather>')
YES_WORDS = {"yes", "y", "haan", "han", "हाँ", "हां", "ಹೌದು", "ஆம்", "ஆமாம்"}
NO_WORDS = {"no", "not", "nahi", "nahin", "dont", "cancel", "stop", "नहीं", "नही", "ಇಲ್ಲ", "ಬೇಡ", "இல்லை", "வேண்டாம்"}
def is_yes(speech, digits):
    """Whole-word match, so 'no thanks' never counts as yes. Any 'no' word cancels."""
    if digits == "1": return True
    toks = set(re.findall(r"[\w\u0900-\u097f\u0b80-\u0bff\u0c80-\u0cff]+", (speech or "").lower()))
    return bool(toks & YES_WORDS) and not (toks & NO_WORDS)
def request_callback(phone):
    """Missed call -> Twilio rings the farmer back and opens /ivr/incoming."""
    url = f"https://api.twilio.com/2010-04-01/Accounts/{config.TWILIO_SID}/Calls.json"
    data = urllib.parse.urlencode({"To": phone, "From": config.TWILIO_FROM,
                                   "Url": config.PUBLIC_URL.rstrip("/") + "/ivr/incoming"}).encode()
    req = urllib.request.Request(url, data=data)
    tok = base64.b64encode(f"{config.TWILIO_SID}:{config.TWILIO_TOKEN}".encode()).decode()
    req.add_header("Authorization", "Basic " + tok)
    with urllib.request.urlopen(req, timeout=10) as r: return json.loads(r.read())
class NotConfigured(Exception): pass
def transcribe(media_url, lang):
    """Generic adapter: downloads the voice note, POSTs the audio to MM_STT_URL (Bearer MM_STT_KEY,
    ?lang=hi-IN) and expects JSON {"text": ...}. Adjust to your vendor's request format and test it."""
    if not config.STT_URL: raise NotConfigured("No speech-to-text provider configured")
    if not media_url.startswith("https://"): raise ValueError("bad media url")
    m = urllib.request.Request(media_url)
    m.add_header("Authorization", "Basic " + base64.b64encode(f"{config.TWILIO_SID}:{config.TWILIO_TOKEN}".encode()).decode())
    with urllib.request.urlopen(m, timeout=15) as r:
        audio, ctype = r.read(5_000_001), r.headers.get("Content-Type", "audio/ogg")
    if len(audio) > 5_000_000: raise ValueError("voice note too large")
    q = urllib.request.Request(f"{config.STT_URL}?lang={VOICE.get(lang, 'en-IN')}", data=audio,
                               headers={"Content-Type": ctype, "Authorization": "Bearer " + config.STT_KEY})
    with urllib.request.urlopen(q, timeout=30) as r: return json.loads(r.read())["text"]
