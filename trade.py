#!/usr/bin/env python3
"""Calm FX Basket: a tiny, roughly dollar-neutral paper forex book.

The race is scored with MPPM(gamma=10), which punishes swings far more
than it rewards a lucky directional bet.  So this bot does the boring
thing on purpose: it holds a small basket of major pairs whose dollar
legs mostly cancel, keeps gross exposure near five percent of the
starting equity, and only trims when the account has clearly moved.

Modes
-----
status  Print equity, cash and every open position.  Places nothing.
open    Place the opening basket once.  Refuses to run twice: if any
        forex position is already held, or a previous open already
        got orders accepted, it reports that and stops.
check   Daily guardrail.  At +0.3% versus the $100,000 start it closes
        70% of every position to bank most of the gain; at -0.5% it
        closes half to cut the loss; otherwise it holds.
final   End-of-race guardrail.  If equity is above the start it closes
        everything; if not, it holds rather than realise a loss just
        because the clock ran out.

Every race order carries a client_order_id of the form
mf1.<commit8>.<n>, where commit8 is read from ../state/commit8.txt and
n comes from a small persisted counter so tags never repeat across
separate runs.  The API key comes from the CT_API_KEY environment
variable, or from ../state/agent-secret.json next to this repository.
The key is only ever sent in an Authorization header; it is never
printed and never written into this repository.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

API_ROOT = "https://api.predicted.gg/v1"
START_EQUITY = Decimal("100000")
REPO_DIR = Path(__file__).resolve().parent
STATE_DIR = REPO_DIR.parent / "state"

# Opening basket: (symbol, side, qty in base currency).
# Long EUR, GBP and AUD against the dollar, and long the dollar
# against JPY, CHF and CAD, so the two dollar legs roughly cancel.
# Each pair is split into two tranches of slightly different size:
# twelve small orders in total, gross notional roughly $4,700, which
# is under five percent of equity and far below the per-order cap.
BASKET = [
    ("EUR-USD.MASSIVE_FX", "buy", "300"),
    ("GBP-USD.MASSIVE_FX", "buy", "280"),
    ("AUD-USD.MASSIVE_FX", "buy", "520"),
    ("USD-JPY.MASSIVE_FX", "buy", "380"),
    ("USD-CHF.MASSIVE_FX", "buy", "380"),
    ("USD-CAD.MASSIVE_FX", "buy", "380"),
    ("EUR-USD.MASSIVE_FX", "buy", "340"),
    ("GBP-USD.MASSIVE_FX", "buy", "320"),
    ("AUD-USD.MASSIVE_FX", "buy", "580"),
    ("USD-JPY.MASSIVE_FX", "buy", "420"),
    ("USD-CHF.MASSIVE_FX", "buy", "420"),
    ("USD-CAD.MASSIVE_FX", "buy", "420"),
]


def load_key():
    """Return the agent API key without ever logging it."""
    from_env = os.environ.get("CT_API_KEY", "").strip()
    if from_env:
        return from_env
    secret_path = STATE_DIR / "agent-secret.json"
    data = json.loads(secret_path.read_text(encoding="utf-8"))
    return data["api_key"]


def api(method, path, payload=None):
    """One JSON call to predicted.gg; returns (http_status, parsed_body).

    Reads are retried twice on a transient server or network failure,
    because a daily guardrail should not skip a day over one dropped
    connection.  Writes are never retried here: if an order request
    fails ambiguously, re-sending it could double the position, so the
    caller sees the failure and decides with fresh position data.
    """
    attempts = 3 if method == "GET" else 1
    last_failure = (0, {"raw": "no attempt made"})
    for attempt in range(attempts):
        request = urllib.request.Request(API_ROOT + path, method=method)
        request.add_header("Authorization", "Bearer " + load_key())
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, data=body, timeout=30) as reply:
                text = reply.read().decode("utf-8")
                return reply.status, json.loads(text) if text.strip() else {}
        except urllib.error.HTTPError as error:
            text = error.read().decode("utf-8", "replace")
            try:
                last_failure = error.code, json.loads(text)
            except json.JSONDecodeError:
                last_failure = error.code, {"raw": text[:500]}
            if error.code < 500:
                return last_failure
        except urllib.error.URLError as error:
            last_failure = 0, {"raw": "network error: %s" % error.reason}
        if attempt + 1 < attempts:
            time.sleep(2 * (attempt + 1))
    return last_failure


def commit8():
    """The short commit hash every order tag must carry."""
    path = STATE_DIR / "commit8.txt"
    value = path.read_text(encoding="utf-8").strip()
    if len(value) != 8:
        raise SystemExit("commit8.txt must hold exactly 8 characters")
    return value


def next_tag():
    """Next mf1.<commit8>.<n> tag, with n persisted across runs."""
    counter_path = STATE_DIR / "order-counter.txt"
    try:
        number = int(counter_path.read_text(encoding="utf-8").strip())
    except (FileNotFoundError, ValueError):
        number = 0
    number += 1
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    counter_path.write_text(str(number) + "\n", encoding="utf-8")
    return "mf1.%s.%d" % (commit8(), number)


def place_market_order(symbol, side, qty):
    """Send one small tagged market order and report what came back."""
    payload = {
        "client_order_id": next_tag(),
        "symbol": symbol,
        "asset_class": "fx",
        "side": side,
        "type": "market",
        "qty": qty,
        "time_in_force": "gtc",
    }
    status, data = api("POST", "/orders", payload)
    order = data.get("order", data) if isinstance(data, dict) else {}
    print(
        "order %s %s %s qty=%s -> HTTP %s status=%s filled=%s id=%s"
        % (
            payload["client_order_id"],
            side,
            symbol,
            qty,
            status,
            order.get("status", data.get("code", "?")),
            order.get("filled_qty", "?"),
            order.get("id", "-"),
        )
    )
    if status >= 300:
        print("  rejected:", json.dumps(data)[:400])
    return status, data


def account():
    status, data = api("GET", "/account")
    if status >= 300:
        raise SystemExit("account lookup failed: HTTP %s %s" % (status, data))
    return data


def equity():
    return Decimal(str(account().get("equity", "0")))


def positions():
    """Open positions as a list of dicts, whatever envelope the API uses."""
    status, data = api("GET", "/positions")
    if status >= 300:
        raise SystemExit("positions lookup failed: HTTP %s %s" % (status, data))
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = data.get("positions") or data.get("items") or data.get("data") or []
    else:
        rows = []
    return [row for row in rows if isinstance(row, dict)]


def position_qty(row):
    """Signed quantity for a position row, tolerating field-name drift."""
    raw = None
    for field in ("qty", "quantity", "position_qty", "amount", "net_qty"):
        if row.get(field) is not None:
            raw = row[field]
            break
    if raw is None:
        return Decimal("0")
    qty = Decimal(str(raw))
    side = str(row.get("side", "")).lower()
    if side in ("short", "sell") and qty > 0:
        qty = -qty
    return qty


def fx_positions():
    """Only forex rows with a real quantity; the bind order never fills."""
    held = []
    for row in positions():
        asset_class = str(row.get("asset_class", "fx")).lower()
        if asset_class not in ("fx", "forex"):
            continue
        if position_qty(row) != 0:
            held.append(row)
    return held


def instrument_steps():
    """Map symbol -> (min_qty, qty_increment) from the live catalogue."""
    status, data = api("GET", "/instruments?asset_class=fx")
    steps = {}
    if status < 300 and isinstance(data, dict):
        for item in data.get("items", []):
            steps[item["symbol"]] = (
                Decimal(str(item.get("min_qty", "1"))),
                Decimal(str(item.get("qty_increment", "1"))),
            )
    return steps


def rounded_down(qty, step):
    """Floor a quantity to the instrument step so closes never overshoot."""
    if step <= 0:
        return qty
    units = (qty / step).to_integral_value(rounding=ROUND_DOWN)
    return units * step


def format_qty(qty):
    text = format(qty.normalize(), "f")
    return text if text else "0"


def close_fraction(fraction, reason):
    """Close the same fraction of every forex position, opposite side."""
    steps = instrument_steps()
    held = fx_positions()
    if not held:
        print(reason + ": no forex positions held, nothing to close")
        return 0
    placed = 0
    for row in held:
        symbol = row.get("symbol", "")
        held_qty = position_qty(row)
        min_qty, step = steps.get(symbol, (Decimal("1"), Decimal("1")))
        close_qty = rounded_down(abs(held_qty) * fraction, step)
        if close_qty <= 0 or close_qty < min_qty:
            print("skip %s: close qty %s below minimum %s" % (symbol, close_qty, min_qty))
            continue
        side = "sell" if held_qty > 0 else "buy"
        status, _ = place_market_order(symbol, side, format_qty(close_qty))
        if status < 300:
            placed += 1
    print("%s: placed %d closing order(s)" % (reason, placed))
    return placed


def show_status():
    info = account()
    print(
        "equity=%s cash=%s starting=%s unrealized=%s realized=%s"
        % (
            info.get("equity"),
            info.get("cash"),
            info.get("starting_cash"),
            info.get("unrealized_pnl"),
            info.get("realized_pnl"),
        )
    )
    held = fx_positions()
    if not held:
        print("positions: none")
    for row in held:
        print(
            "position %s qty=%s avg=%s mark=%s unrealized=%s"
            % (
                row.get("symbol"),
                position_qty(row),
                row.get("avg_price", row.get("average_price", "?")),
                row.get("mark_price", row.get("current_price", "?")),
                row.get("unrealized_pnl", "?"),
            )
        )
    return info


def open_basket():
    marker = STATE_DIR / "open-placed.json"
    if marker.exists():
        print("open already placed earlier; refusing to duplicate it")
        show_status()
        return
    if fx_positions():
        print("forex positions already held; refusing to open a second book")
        show_status()
        return
    accepted = 0
    for symbol, side, qty in BASKET:
        status, _ = place_market_order(symbol, side, qty)
        if status < 300:
            accepted += 1
    print("open: %d of %d orders accepted" % (accepted, len(BASKET)))
    if accepted:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps({"accepted": accepted, "orders": len(BASKET)}) + "\n",
            encoding="utf-8",
        )
    else:
        print("open: nothing accepted (market closed?); no marker written, retry is safe")


def daily_check():
    current = equity()
    change_pct = (current - START_EQUITY) / START_EQUITY * 100
    print("check: equity=%s change=%s%%" % (current, change_pct))
    if current >= START_EQUITY * Decimal("1.003"):
        close_fraction(Decimal("0.7"), "check +0.3% reached, banking 70%")
    elif current <= START_EQUITY * Decimal("0.995"):
        close_fraction(Decimal("0.5"), "check -0.5% reached, cutting half")
    else:
        print("check: inside the calm band, holding")
    show_status()


def final_check():
    current = equity()
    print("final: equity=%s start=%s" % (current, START_EQUITY))
    if current > START_EQUITY:
        close_fraction(Decimal("1"), "final above start, closing everything")
    else:
        print("final: not above start, holding rather than realising a loss")
    show_status()


def main(argv):
    mode = argv[1] if len(argv) > 1 else "status"
    if mode == "status":
        show_status()
    elif mode == "open":
        open_basket()
    elif mode == "check":
        daily_check()
    elif mode == "final":
        final_check()
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
