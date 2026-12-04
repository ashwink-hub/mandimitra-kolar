import re
from . import geo

U = {
    w: i
    for i, w in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    )
}
# Common spoken Hindi / Kannada / Tamil numbers for farmers
U.update({
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5, "das": 10, "bees": 20, "tees": 30, "chalis": 40, "pachas": 50,
    "ondu": 1, "eradu": 2, "mooru": 3, "nalku": 4, "aidu": 5, "hattu": 10, "ippattu": 20, "muvattu": 30, "nalavattu": 40, "aivattu": 50,
    "onnu": 1, "rendu": 2, "moonu": 3, "naalu": 4, "anju": 5, "pathu": 10, "irupathu": 20, "muppathu": 30, "naapathu": 40, "aimpathu": 50,
})
T = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}

CROPS = {
    "tomato": "tomato", "tomatoes": "tomato", "tamatar": "tomato", "टमाटर": "tomato", "ಟೊಮೇಟೊ": "tomato", "தக்காளி": "tomato",
    "onion": "onion", "onions": "onion", "pyaz": "onion", "प्याज": "onion", "प्याज़": "onion", "ಈರುಳ್ಳಿ": "onion", "வெங்காயம்": "onion",
    "potato": "potato", "potatoes": "potato", "aloo": "potato", "आलू": "potato", "ಆಲೂಗಡ್ಡೆ": "potato", "உருளைக்கிழங்கு": "potato",
    "chilli": "chilli", "chillies": "chilli", "mirchi": "chilli", "मिर्च": "chilli", "ಮೆಣಸಿನಕಾಯಿ": "chilli", "மிளகாய்": "chilli",
}

# Unit -> multiplier to convert into quintals (1 quintal = 100 kg)
UNIT_TO_QUINTAL = {
    "quintal": 1.0, "quintals": 1.0, "kwintal": 1.0, "q": 1.0, "qtl": 1.0,
    "क्विंटल": 1.0, "ಕ್ವಿಂಟಾಲ್": 1.0, "ಕ್ವಿಂಟಲ್": 1.0, "குவிண்டால்": 1.0,
    "ton": 10.0, "tons": 10.0, "tonne": 10.0, "tonnes": 10.0, "टन": 10.0, "ಟನ್": 10.0, "டன்": 10.0,
    "kg": 0.01, "kgs": 0.01, "kilo": 0.01, "kilos": 0.01, "किलो": 0.01, "ಕೆಜಿ": 0.01, "கிலோ": 0.01,
    "crate": 0.25, "crates": 0.25, "box": 0.25, "boxes": 0.25, "ಕ್ರೇಟ್": 0.25, "क्रेट": 0.25,
    "bag": 0.5, "bags": 0.5, "bori": 0.5, "बोरी": 0.5, "ಚೀಲ": 0.5, "மூட்டை": 0.5,
    "கேஜி": 0.01, "பெட்டி": 0.25, "petti": 0.25, "கிரேட்": 0.25, "மூட்டை": 0.5, "mootai": 0.5,
}

DW = {"day", "days", "d", "din", "दिन", "ದಿನ", "ದಿನದಲ್ಲಿ", "நாள்", "நாட்கள்", "நாளில்"}

LOCATIONS = {
    "कोलार": "Kolar", "ಕೋಲಾರ": "Kolar", "ಕೋಲಾರದಲ್ಲಿ": "Kolar", "கோலார்": "Kolar", "கோலாரில்": "Kolar",
    "ಚಿಂತಾಮಣಿ": "Chintamani", "चिंतामणि": "Chintamani", "சிந்தாமணி": "Chintamani",
    "ಶ್ರೀನಿವಾಸಪುರ": "Srinivaspur", "श्रीनिवासपुर": "Srinivaspur",
    "ಮಾಲೂರು": "Malur", "मालूर": "Malur", "மாலூர்": "Malur",
    "ಯಶವಂತಪುರ": "Yeshwanthpur", "यशवंतपुर": "Yeshwanthpur", "बेंगलुरु": "Yeshwanthpur", "ಬೆಂಗಳೂರು": "Yeshwanthpur",
    "bangalore": "Yeshwanthpur", "bengaluru": "Yeshwanthpur",
}


def _numbers(tok):
    out, i = [], 0
    while i < len(tok):
        t, v = tok[i], None
        if t.isdigit():
            v = int(t)
        elif t in T:
            v = T[t]
            if i + 1 < len(tok) and tok[i + 1] in U and 0 < U[tok[i + 1]] < 10:
                v += U[tok[i + 1]]
                i += 1
        elif t in U:
            v = U[t]
        if v is not None:
            out.append((i, v))
        i += 1
    return out


def parse(text):
    text = text.translate(
        str.maketrans("०१२३४५६७८९೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯", "012345678901234567890123456789")
    ).lower()
    # Split attached shorthand like "30q", "500kg", "3d" into "30 q", "500 kg", "3 d"
    text = re.sub(r"(\d+)([a-zA-Z]+)", r"\1 \2", text)
    tok = re.findall(r"[\w\u0900-\u097f\u0b80-\u0bff\u0c80-\u0cff]+", text)
    nums = _numbers(tok)

    # Quantity with automatic unit conversion to quintals
    qty = None
    for i, v in nums:
        if i + 1 < len(tok) and tok[i + 1] in UNIT_TO_QUINTAL:
            qty = round(v * UNIT_TO_QUINTAL[tok[i + 1]], 2)
            break

    # Ready-in-days
    d = next((v for i, v in nums if i + 1 < len(tok) and tok[i + 1] in DW), None)
    if d is None:
        if any(w in tok for w in ("tomorrow", "tmrw", "kal", "कल", "ನಾಳೆ", "நாளை")):
            d = 1
        else:
            d = 0

    loc = next((LOCATIONS[t] for t in tok if t in LOCATIONS), None)
    if not loc:
        loc = next(
            (m.name for m in geo.mandis() if re.search(rf"(?<!\w){re.escape(m.name.lower())}(?!\w)", text)),
            None,
        )

    return {
        "crop": next((CROPS[t] for t in tok if t in CROPS), None),
        "qty": qty,
        "ready_in_days": d,
        "location": loc,
    }


def detect_lang(text):
    if re.search(r"[\u0b80-\u0bff]", text):
        return "ta"
    if re.search(r"[\u0c80-\u0cff]", text):
        return "kn"
    if re.search(r"[\u0900-\u097f]", text):
        return "hi"
    return "en"