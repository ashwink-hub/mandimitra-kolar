import json
from . import config
def local_contacts():
    """Public Kolar directory entries for a demo; they are deliberately not booking partners."""
    with open(config.DATA_DIR / "kolar_contacts.json", encoding="utf-8") as source:
        return json.load(source)
