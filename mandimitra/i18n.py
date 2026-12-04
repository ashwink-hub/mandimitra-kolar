# Hindi, English, Kannada, and Tamil. Native speakers must review every string before launch.
CROP = {
    "en": {"tomato": "tomato", "onion": "onion", "potato": "potato", "chilli": "chilli"},
    "hi": {"tomato": "टमाटर", "onion": "प्याज़", "potato": "आलू", "chilli": "मिर्च"},
    "kn": {"tomato": "ಟೊಮೇಟೊ", "onion": "ಈರುಳ್ಳಿ", "potato": "ಆಲೂಗಡ್ಡೆ", "chilli": "ಮೆಣಸಿನಕಾಯಿ"},
    "ta": {"tomato": "தக்காளி", "onion": "வெங்காயம்", "potato": "உருளைக்கிழங்கு", "chilli": "மிளகாய்"},
}

CONF = {
    "en": {"fairly sure": "fairly sure", "somewhat sure": "somewhat sure", "not very sure": "not very sure"},
    "hi": {"fairly sure": "काफ़ी भरोसा", "somewhat sure": "कुछ भरोसा", "not very sure": "भरोसा कम"},
    "kn": {"fairly sure": "ಸಾಕಷ್ಟು ಖಚಿತ", "somewhat sure": "ಸ್ವಲ್ಪ ಖಚಿತ", "not very sure": "ಖಚಿತತೆ ಕಡಿಮೆ"},
    "ta": {"fairly sure": "நல்ல நம்பிக்கையுடன்", "somewhat sure": "ஓரளவு நம்பிக்கையுடன்", "not very sure": "நம்பிக்கை குறைவு"},
}

T = {
    "en": {
        "sell_local": "Selling to your usual trader looks fine",
        "move": "Take it to {mandi}, about Rs {gain} more on your lot",
        "hold": "Wait {days} days and sell at {mandi}, about Rs {gain} more on your lot",
        "body": "For {qty} quintals of {crop}: take-home is about Rs {mid} per quintal, between {lo} and {hi}, {conf}. {act}.",
        "book": "Say yes to book a seat on the shared truck. Nothing is booked without your yes.",
        "debt": "After your Rs {debt} dues this leaves about Rs {left}.",
        "need": "Please tell me the crop, how many quintals, in how many days, and your town.",
        "nodata": "I do not have enough prices near you yet. A helper will call you back.",
    },
    "hi": {
        "sell_local": "अपने ट्रेडर को बेचना ठीक लग रहा है",
        "move": "{mandi} ले जाएं, पूरे माल पर लगभग ₹{gain} ज़्यादा मिलेंगे",
        "hold": "{days} दिन रुकें और {mandi} में बेचें, पूरे माल पर लगभग ₹{gain} ज़्यादा",
        "body": "{qty} क्विंटल {crop}: हाथ में लगभग ₹{mid} प्रति क्विंटल, ₹{lo} से ₹{hi} के बीच, {conf}। {act}।",
        "book": "ट्रक में सीट बुक करने के लिए हां कहें। आपकी हां के बिना कुछ बुक नहीं होगा।",
        "debt": "आपके ₹{debt} बकाया के बाद लगभग ₹{left} बचेंगे।",
        "need": "कृपया फसल, कितने क्विंटल, कितने दिन में, और अपना शहर बताएं।",
        "nodata": "आपके पास के भाव अभी काफ़ी नहीं हैं। एक सहायक आपको वापस फ़ोन करेगा।",
    },
    "kn": {
        "sell_local": "ನಿಮ್ಮ ಸಾಮಾನ್ಯ ವ್ಯಾಪಾರಿಗೆ ಮಾರುವುದು ಸರಿಯಾಗಿ ಕಾಣುತ್ತದೆ",
        "move": "{mandi} ಗೆ ಒಯ್ಯಿರಿ, ಇಡೀ ಮಾಲಿಗೆ ಸುಮಾರು ₹{gain} ಹೆಚ್ಚು ಸಿಗುತ್ತದೆ",
        "hold": "{days} ದಿನ ಕಾಯಿರಿ ಮತ್ತು {mandi} ನಲ್ಲಿ ಮಾರಿ, ಇಡೀ ಮಾಲಿಗೆ ಸುಮಾರು ₹{gain} ಹೆಚ್ಚು",
        "body": "{qty} ಕ್ವಿಂಟಾಲ್ {crop}: ಕೈಗೆ ಸಿಗುವ ಬೆಲೆ ಸುಮಾರು ₹{mid} ಪ್ರತಿ ಕ್ವಿಂಟಾಲ್, ₹{lo} ರಿಂದ ₹{hi} ನಡುವೆ, {conf}. {act}.",
        "book": "ಹಂಚಿಕೆ ಟ್ರಕ್‌ನಲ್ಲಿ ಸೀಟ್ ಕಾಯ್ದಿರಿಸಲು ಹೌದು ಎನ್ನಿ. ನಿಮ್ಮ ಹೌದು ಇಲ್ಲದೆ ಏನೂ ಕಾಯ್ದಿರಿಸುವುದಿಲ್ಲ.",
        "debt": "ನಿಮ್ಮ ₹{debt} ಬಾಕಿ ಕಳೆದ ಮೇಲೆ ಸುಮಾರು ₹{left} ಉಳಿಯುತ್ತದೆ.",
        "need": "ದಯವಿಟ್ಟು ಬೆಳೆ, ಎಷ್ಟು ಕ್ವಿಂಟಾಲ್, ಎಷ್ಟು ದಿನದಲ್ಲಿ, ಮತ್ತು ನಿಮ್ಮ ಊರು ಹೇಳಿ.",
        "nodata": "ನಿಮ್ಮ ಹತ್ತಿರದ ಬೆಲೆಗಳು ಇನ್ನೂ ಸಾಕಾಗಿಲ್ಲ. ಒಬ್ಬ ಸಹಾಯಕ ನಿಮಗೆ ಮರಳಿ ಕರೆ ಮಾಡುತ್ತಾರೆ.",
    },
    "ta": {
        "sell_local": "உங்கள் வழக்கமான வியாபாரியிடம் விற்பது சரியாகத் தெரிகிறது",
        "move": "{mandi}க்கு எடுத்துச் செல்லுங்கள்; உங்கள் முழு விளைபொருளுக்கு சுமார் ₹{gain} கூடுதலாகக் கிடைக்கும்",
        "hold": "{days} நாட்கள் காத்திருந்து {mandi}யில் விற்கவும்; உங்கள் முழு விளைபொருளுக்கு சுமார் ₹{gain} கூடுதலாகக் கிடைக்கும்",
        "body": "{qty} கிலோ {crop}: கைக்கு வரும் தொகை கிலோவுக்கு சுமார் ₹{mid}; ₹{lo} முதல் ₹{hi} வரை, {conf}. {act}.",
        "book": "பகிரப்பட்ட லாரியில் இடம் முன்பதிவு செய்ய ஆம் என்று சொல்லுங்கள். உங்கள் ஒப்புதல் இல்லாமல் எதுவும் பதிவு செய்யப்படாது.",
        "debt": "உங்கள் ₹{debt} கடனுக்குப் பிறகு சுமார் ₹{left} மீதம் இருக்கும்.",
        "need": "பயிர், எத்தனை கிலோ (அல்லது பெட்டி), எத்தனை நாளில் தயாராகும், உங்கள் ஊர் ஆகியவற்றைக் கூறுங்கள்.",
        "nodata": "உங்கள் அருகில் போதுமான விலைத் தகவல் இல்லை. ஒரு உதவியாளர் உங்களை மீண்டும் அழைப்பார்.",
    },
}


def _t(lang):
    return T[lang if lang in T else "en"], (lang if lang in T else "en")


def _fmt_kg_price(per_quintal: float) -> str:
    val = round(per_quintal / 100.0, 1)
    return str(int(val)) if val == int(val) else f"{val:.1f}"


def render(res, lang):
    t, lang = _t(lang)
    rec, b = res["recommendation"], res["best"]
    act = t[rec["action"]].format(
        mandi=b["mandi"],
        days=b["hold_days"],
        gain=int(round(rec["gain_on_lot"], -1)),
    )
    crop_label = CROP[lang].get(res["crop"], res["crop"])

    if lang == "ta":
        qty_display = int(round(res["qty"] * 100))
        mid = _fmt_kg_price(b["net_mid"])
        lo = _fmt_kg_price(b["net_lo"])
        hi = _fmt_kg_price(b["net_hi"])
    else:
        qty_display = int(res["qty"])
        mid = int(b["net_mid"])
        lo = int(b["net_lo"])
        hi = int(b["net_hi"])

    msg = t["body"].format(
        qty=qty_display,
        crop=crop_label,
        mid=mid,
        lo=lo,
        hi=hi,
        conf=CONF[lang][rec["confidence"]],
        act=act,
    )
    if res.get("debt"):
        msg += " " + t["debt"].format(debt=int(res["debt"]["owed"]), left=int(res["debt"]["left_mid"]))
    return msg + (" " + t["book"] if rec["action"] != "sell_local" else "")


def need(lang):
    return _t(lang)[0]["need"]


def nodata(lang):
    return _t(lang)[0]["nodata"]


def render_sms(res, lang="en"):
    """Compact 2-line SMS fallback (<160 chars in English) for weak-network phones."""
    rec, b = res["recommendation"], res["best"]
    crop_name = CROP.get(lang, CROP["en"]).get(res["crop"], res["crop"])
    gain = int(round(rec["gain_on_lot"], -1))

    if lang == "ta":
        qty_str = f"{int(round(res['qty'] * 100))}kg"
        mid_str = f"Rs {_fmt_kg_price(b['net_mid'])}/kg"
        rng_str = f"Rs {_fmt_kg_price(b['net_lo'])}-{_fmt_kg_price(b['net_hi'])}/kg"
    else:
        qty_str = f"{int(res['qty'])}q"
        mid_str = f"Rs {int(b['net_mid'])}/q"
        rng_str = f"Rs {int(b['net_lo'])}-{int(b['net_hi'])}/q"

    if rec["action"] == "sell_local":
        line1 = f"MandiMitra: {qty_str} {crop_name} -> Sell local (~{mid_str})."
        line2 = f"Range {rng_str} ({rec['confidence']})."
    elif rec["action"] == "hold":
        line1 = f"MandiMitra: {qty_str} {crop_name} -> Hold {b['hold_days']}d, sell {b['mandi']} (+Rs {gain})."
        line2 = f"Net {rng_str} ({rec['confidence']}). Reply YES to book."
    else:
        line1 = f"MandiMitra: {qty_str} {crop_name} -> Move to {b['mandi']} (+Rs {gain})."
        line2 = f"Net {rng_str} ({rec['confidence']}). Reply YES to book."
    return f"{line1}\n{line2}"