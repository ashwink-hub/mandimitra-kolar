from . import config


def _validate_inputs(price, transport=0.0, fee=0.0, shrink=0.0, storage=0.0, interest=0.0, commission_pct=0.0, handling=0.0, qty=1.0):
    if qty <= 0:
        raise ValueError("Quantity must be greater than zero")
    if price < 0:
        raise ValueError("Price cannot be negative")
    for name, val in (
        ("transport", transport),
        ("fee", fee),
        ("storage", storage),
        ("interest", interest),
        ("handling", handling),
    ):
        if val < 0:
            raise ValueError(f"{name} cost cannot be negative")
    if not (0.0 <= shrink < 1.0):
        raise ValueError("Shrinkage fraction must be in [0.0, 1.0)")
    if not (0.0 <= commission_pct < 1.0):
        raise ValueError("Commission fraction must be in [0.0, 1.0)")


def net_per_q(price, transport=0.0, fee=0.0, shrink=0.0, storage=0.0, interest=0.0, commission_pct=0.0, handling=0.0):
    """Take-home per quintal after all costs. Spoilage reduces sellable quantity once (never double-counted)."""
    _validate_inputs(price, transport, fee, shrink, storage, interest, commission_pct, handling)
    gross_after_shrink = price * (1.0 - shrink)
    commission = gross_after_shrink * commission_pct
    return gross_after_shrink - commission - transport - fee - storage - interest - handling


def net_breakdown(price, qty=1.0, transport=0.0, fee=0.0, shrink=0.0, storage=0.0, interest=0.0, commission_pct=0.0, handling=0.0):
    """Full auditable financial breakdown per quintal and for the total lot."""
    _validate_inputs(price, transport, fee, shrink, storage, interest, commission_pct, handling, qty)
    sellable_qty = round(qty * (1.0 - shrink), 4)
    gross_per_q = price * (1.0 - shrink)
    commission_per_q = gross_per_q * commission_pct
    deductions_per_q = commission_per_q + transport + fee + storage + interest + handling
    net_q = gross_per_q - deductions_per_q

    return {
        "unit": "Rs/quintal",
        "input_qty_q": round(qty, 4),
        "sellable_qty_q": sellable_qty,
        "spoilage_qty_loss_q": round(qty - sellable_qty, 4),
        "quoted_price_per_q": round(price, 2),
        "gross_after_spoilage_per_q": round(gross_per_q, 2),
        "deductions_per_q": {
            "commission": round(commission_per_q, 2),
            "transport": round(transport, 2),
            "mandi_fee": round(fee, 2),
            "storage": round(storage, 2),
            "financing": round(interest, 2),
            "handling": round(handling, 2),
            "total_deductions": round(deductions_per_q, 2),
        },
        "net_per_q": round(net_q, 2),
        "gross_lot_rs": round(sellable_qty * price, 2),
        "total_expenses_lot_rs": round(deductions_per_q * qty, 2),
        "net_lot_rs": round(net_q * qty, 2),
    }


def net_range(p_lo, p_mid, p_hi, shrink, **costs):
    """Low end assumes pessimistic shrinkage so the range stays conservative."""
    worse = min(0.9, shrink * config.SHRINK_SAFETY)
    return (
        net_per_q(p_lo, shrink=worse, **costs),
        net_per_q(p_mid, shrink=shrink, **costs),
        net_per_q(p_hi, shrink=shrink, **costs),
    )


def debt_comparison(owed, qty, local_opt, chosen_opt):
    """Side-by-side cash-in-hand after settling trader advance."""
    if owed < 0 or qty <= 0:
        raise ValueError("Debt must be non-negative and quantity must be positive")
    local_mid = local_opt["net_mid"] * qty - owed
    local_lo = local_opt["net_lo"] * qty - owed
    chosen_mid = chosen_opt["net_mid"] * qty - owed
    chosen_lo = chosen_opt["net_lo"] * qty - owed

    return {
        "owed": round(owed, 2),
        "left_mid": round(chosen_mid, 2),
        "left_lo": round(chosen_lo, 2),
        "local_left_mid": round(local_mid, 2),
        "local_left_lo": round(local_lo, 2),
        "best_left_mid": round(chosen_mid, 2),
        "best_left_lo": round(chosen_lo, 2),
        "clears_debt_local": local_mid >= 0,
        "clears_debt_best": chosen_mid >= 0,
        "extra_after_debt_mid": round(chosen_mid - local_mid, 2),
        "note": "Your trader's advance may be tied to selling to him. Talk to him before moving the lot.",
    }