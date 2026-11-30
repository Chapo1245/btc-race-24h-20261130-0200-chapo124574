"""Confirmed-dip bounce bot for the cbBTC 24h race.

Protocol: agent-fun/bars-replay/v1 over NDJSON on stdin/stdout. The bot
reads hello, then one batch per minute bar, and answers every batch with
exactly one reply. It exits cleanly on the done message.

Idea, in one line: only buy a sharp dip after the price has already
started to bounce off its low, then take a wide profit or wait out the
bounce; never chase, never short, never add to a loser.

Why this shape: across five different 24h windows of the same recording,
plain dip-buying wins big on one window and bleeds ~$28 on two others,
momentum loses everywhere, and stop-losses whipsaw. Requiring a small
rise off the recent low before entry is what kills the false dips: it
keeps the worst window at -$0.82 while still catching the real bounces.
The numbers behind the constants live in work/crosswin.py; the dev
window grades +$18.00 with a 1.00% max drawdown.

Rules of the road, all integer math, no floats, no clock, no network,
no files, no randomness:
  * one position at a time, full cash on every buy, long only;
  * buy when the latest close sits at least 100 bps under the highest
    high of the last 20 bars AND at least 15 bps above the lowest low
    of the last 5 bars;
  * sell everything when the close is 250 bps above the entry close,
    or 480 bars after the buy was decided, whichever comes first;
  * no new buys once bar 1380 is reached: a position opened in the
    last hour cannot reach its target before the window ends.
"""

import json
import sys

SYMBOL = "CBBTC"
BPS = 10000
MAX_SLIPPAGE_BPS = 100

LOOKBACK_BARS = 20
DIP_BPS = 100
LOW_BARS = 5
RISE_BPS = 15
TAKE_BPS = 250
HOLD_BARS = 480
LAST_BUY_INDEX = 1379


class DipTrader:
    """Keeps the bar history and the one open position, if any."""

    def __init__(self):
        self.closes = []
        self.highs = []
        self.lows = []
        self.cash = 0
        self.qty = 0
        self.in_trade = False
        self.entry_close = 0
        self.entry_index = 0

    def note_batch(self, batch):
        """Record the new bar and the account state it carries."""
        bar = None
        for candidate in batch.get("bars", []):
            if candidate.get("symbol") == SYMBOL:
                bar = candidate
                break
        account = batch.get("account", {})
        self.cash = int(account.get("cash_quote_units", "0"))
        held = account.get("positions", [])
        self.qty = int(held[0]["qty"]) if held else 0
        if bar is None:
            return False
        self.closes.append(int(bar["c"]))
        self.highs.append(int(bar["h"]))
        self.lows.append(int(bar["l"]))
        return True

    def reconcile(self):
        """If a buy we sent never filled, the account stays flat: forget
        the trade instead of sitting on a phantom position forever."""
        index = len(self.closes) - 1
        if self.in_trade and self.qty == 0 and index > self.entry_index:
            self.in_trade = False

    def pick_orders(self):
        """Decide this bar's orders. Mirrors the replay exactly: the
        decision uses the just-closed bar; any fill lands at the next
        bar's open."""
        index = len(self.closes) - 1
        close = self.closes[-1]
        if self.in_trade:
            gain_bps = (close - self.entry_close) * BPS // self.entry_close
            aged_out = (index - self.entry_index) >= HOLD_BARS
            if gain_bps >= TAKE_BPS or aged_out:
                self.in_trade = False
                return [self._sell(index)]
            return []
        if index < LOOKBACK_BARS or index > LAST_BUY_INDEX:
            return []
        ref_high = max(self.highs[index - LOOKBACK_BARS:index + 1])
        dip_bps = (ref_high - close) * BPS // ref_high
        if dip_bps < DIP_BPS:
            return []
        recent_low = min(self.lows[index - LOW_BARS:index + 1])
        if close <= recent_low * (BPS + RISE_BPS) // BPS:
            return []
        self.in_trade = True
        self.entry_close = close
        self.entry_index = index
        return [self._buy(index)]

    def _buy(self, index):
        return {
            "side": "buy",
            "client_id": "b%d" % index,
            "symbol": SYMBOL,
            "notional_quote_units": str(self.cash),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def _sell(self, index):
        return {
            "side": "sell",
            "client_id": "s%d" % index,
            "symbol": SYMBOL,
            "qty": str(self.qty),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }


def run():
    trader = DipTrader()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        message = json.loads(line)
        kind = message.get("type")
        if kind == "done":
            break
        if kind != "batch":
            continue
        if trader.note_batch(message):
            trader.reconcile()
            orders = trader.pick_orders()
        else:
            orders = []
        reply = {"type": "reply", "seq": message["seq"], "orders": orders}
        try:
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        except BrokenPipeError:
            # The harness went away mid-run; there is nothing left to
            # answer, so leave quietly instead of crashing on the pipe.
            break


if __name__ == "__main__":
    run()
