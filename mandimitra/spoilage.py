# Conservative curves (base transit %, % per transit hr, % per day ambient, % per day cold).
# Calibrate with weighed checks in the pilot.
CURVES = {
    "tomato": (3.0, 0.75, 3.0, 0.70),
    "onion": (1.0, 0.20, 0.5, 0.15),
    "potato": (0.8, 0.15, 0.4, 0.10),
    "chilli": (2.0, 0.50, 2.2, 0.50),
}


def supported(crop):
    return crop in CURVES


def loss_breakdown(crop, transit_hours, hold_days=0, cold=False, moving=True, ambient_temp_c=30.0):
    """Returns (transit_frac, storage_frac, total_frac) with heat-stress multiplier above 30C."""
    base, per_h, amb, cld = CURVES[crop]
    # Heat stress accelerates ambient/transit spoilage above 30C (common in Kolar summers)
    heat_mult = 1.0 + max(0.0, (ambient_temp_c - 30.0) * 0.04)

    transit_pct = (base + per_h * transit_hours) * heat_mult if moving else 0.0
    storage_rate = cld if cold else (amb * heat_mult)
    storage_pct = hold_days * storage_rate

    total_pct = min(transit_pct + storage_pct, 60.0)
    return (
        round(transit_pct / 100.0, 4),
        round(storage_pct / 100.0, 4),
        round(total_pct / 100.0, 4),
    )


def loss_fraction(crop, transit_hours, hold_days=0, cold=False, moving=True, ambient_temp_c=30.0):
    _, _, total = loss_breakdown(crop, transit_hours, hold_days, cold, moving, ambient_temp_c)
    return total