"""Strategy templates turned into option legs [(contract, signed_qty), ...]."""

TEMPLATES = {
    "call": "Call",
    "put": "Put",
    "straddle": "Straddle (call + put at the money)",
    "strangle": "Strangle (out-of-the-money call + put)",
    "call_spread": "Call spread (vertical)",
    "put_spread": "Put spread (vertical)",
}
SIDES = ("long", "short")


def _nearest(strikes, target):
    return min(strikes, key=lambda k: (abs(k - target), k))


def _contract(rows, kind, strike):
    hit = rows[(rows["kind"] == kind) & (rows["strike"] == strike)]
    if len(hit) == 0:
        raise ValueError(f"No {kind} quoted at strike {strike:g} for this expiry.")
    return hit.iloc[0]["contract"]


def _far_strike(strikes, atm, target, up):
    far = _nearest(strikes, target)
    if far == atm:  # step to the neighbouring strike further out
        beyond = [k for k in strikes if (k > atm if up else k < atm)]
        if not beyond:
            raise ValueError("A spread needs two different strikes; only one is available.")
        far = min(beyond) if up else max(beyond)
    return far


def build_legs(template, quotes, spot, expiry, side="long", qty=1, width=0.05, strike=None):
    if template not in TEMPLATES:
        raise ValueError(f"Unknown strategy template: {template!r}")
    if side not in SIDES:
        raise ValueError(f"Side must be 'long' or 'short', got {side!r}")
    if int(qty) != qty or qty < 1:
        raise ValueError("Quantity must be a whole number of at least 1.")
    qty = int(qty)
    rows = quotes[quotes["expiry"] == expiry]
    if len(rows) == 0:
        raise ValueError(f"No quotes for expiry {expiry}.")
    strikes = sorted(float(k) for k in rows["strike"].unique())
    atm = float(strike) if strike is not None else _nearest(strikes, spot)
    sign = 1 if side == "long" else -1

    if template in ("call", "put"):
        legs = [(template, atm, 1)]
    elif template == "straddle":
        legs = [("call", atm, 1), ("put", atm, 1)]
    elif template == "strangle":
        legs = [("call", _nearest(strikes, spot * (1 + width)), 1),
                ("put", _nearest(strikes, spot * (1 - width)), 1)]
    elif template == "call_spread":
        legs = [("call", atm, 1), ("call", _far_strike(strikes, atm, spot * (1 + width), True), -1)]
    else:
        legs = [("put", atm, 1), ("put", _far_strike(strikes, atm, spot * (1 - width), False), -1)]
    return [(_contract(rows, kind, k), sign * qty * q) for kind, k, q in legs]


def describe(template, side):
    if template not in TEMPLATES:
        raise ValueError(f"Unknown strategy template: {template!r}")
    if side not in SIDES:
        raise ValueError(f"Side must be 'long' or 'short', got {side!r}")
    return f"{side.capitalize()} {template.replace('_', ' ')}"
