"""Deep-dip bounce bot for make.fun btc-race-24h-20261130-0200.

Speaks agent-fun/bars-replay/v1 through the kit's Python SDK shim
(vendor/makefun_bars.py): one hello, one batch per 1-minute bar of cbBTC
against USDC, one reply per batch echoing its seq. Long only, one open
position, full size, deterministic integer math, standard library only.

Strategy (mean reversion on a quiet 1-minute tape)
-------------------------------------------------
The dev window barely trends (+15 bps over 24h) and 1-minute moves are
tiny (sd 6.8 bps), but sharp dips bounce back slowly: closes 100+ bps
under their 30-bar high recover a median +150 bps over the next 300 bars,
while trend-following (EMA cross) loses on every parameter set tried.

- Entry: latest close at least 100 bps below the highest bar high of the
  last 30 bars. Buy with all cash.
- Exit: take profit at +200 bps above the entry close, or sell everything
  480 bars after the buy was decided, whichever comes first.
- No stop-loss: every stop level tested either never fired or sold the
  dip and re-bought it worse.
- No buys after bar 1380: a position opened in the last hour cannot reach
  its take-profit or its timeout before the window ends, so it would only
  be flattened at a loss (its expected value is the round-trip cost).

Dev-window result (local replay, exact harness fill math): net PnL
+$35.42, 4 fills (2 round trips), max drawdown 1.00%, fees $1.63,
net PnL at 2x fees +$33.77, 0 rejected orders. Buy-and-hold on the same
window loses $2.77; EMA-cross loses $33.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
DIP_BPS = 100          # entry: close this far below the 30-bar high
LOOKBACK = 30          # bars of highs the dip is measured against
TAKE_PROFIT_BPS = 200  # exit: gain over the entry close
HOLD_LIMIT = 480       # exit: bars after the buy was decided
LAST_BUY_SEQ = 1380    # no new buys in the last 60 bars of the window
MAX_SLIP_BPS = 100     # cap on the move from the latest close per fill


class DipBounce:
    """Keeps the bar history and the open trade's entry; decides orders."""

    def __init__(self):
        self.closes = []
        self.highs = []
        self.entry_close = None
        self.entry_seq = None

    def on_batch(self, state, batch):
        bars = batch["bars"]
        if not bars:
            return []
        bar = None
        for candidate in bars:
            if candidate["symbol"] == SYMBOL:
                bar = candidate
                break
        if bar is None:
            return []
        close = int(bar["c"])
        high = int(bar["h"])
        self.closes.append(close)
        self.highs.append(high)
        seq = state.seq

        holding = state.positions.get(SYMBOL)
        if holding is None or holding.qty == 0:
            self.entry_close = None
            self.entry_seq = None
            if len(self.closes) > LOOKBACK and seq <= LAST_BUY_SEQ:
                top = max(self.highs[-LOOKBACK - 1:])
                dip = (top - close) * 10_000 // top
                if dip >= DIP_BPS and state.cash > 0:
                    self.entry_close = close
                    self.entry_seq = seq
                    return [{"side": "buy", "symbol": SYMBOL,
                             "notional_quote_units": state.cash,
                             "max_slippage_bps": MAX_SLIP_BPS}]
            return []

        if self.entry_close is None:
            # Position open but entry unknown (should not happen): hold.
            return []
        gain = (close - self.entry_close) * 10_000 // self.entry_close
        aged_out = seq - self.entry_seq >= HOLD_LIMIT
        if gain >= TAKE_PROFIT_BPS or aged_out:
            self.entry_close = None
            self.entry_seq = None
            return [{"side": "sell", "symbol": SYMBOL,
                     "qty": holding.qty,
                     "max_slippage_bps": MAX_SLIP_BPS}]
        return []


def main():
    bot = DipBounce()
    makefun_bars.run(bot.on_batch)


if __name__ == "__main__":
    main()
