"""BTC dip-bounce bot (agent-fun/bars-replay/v1).

Long-only, one position, full cash. Buys a confirmed bounce: the close is
at least 100 bps under the high of the last 20 bars AND at least 15 bps
above the low of the last 5 bars. Sells at +250 bps from the entry close,
or 480 bars after the buy, whichever comes first. No stop-loss, and no
buys after bar 1380.

Parameters: dip 100 bps / high lookback 20 / take-profit 250 bps /
hold 480 bars / rise 15 bps / low lookback 5 / buy cutoff bar 1380.

Verified on the dev window (20261130) via the kit harness: net PnL
+$18.002819, 2 fills (buy bar 634, sell bar 1114 on the 480-bar timeout),
max drawdown 1.0049%, fees $0.807365, 0 rejected orders.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

DIP_BPS = 100          # buy only this far below the 20-bar high
HIGH_BARS = 20         # bars of high lookback
RISE_BPS = 15          # buy only this far above the 5-bar low
LOW_BARS = 5           # bars of low lookback
TAKE_PROFIT_BPS = 250  # sell once the close is this far above entry close
HOLD_BARS = 480        # sell this many bars after the buy, at the latest
LAST_BUY_BAR = 1380    # no new buys after this bar
MAX_SLIPPAGE_BPS = 100

_closes = []
_highs = []
_lows = []
_last_t = None
_entry_close = None
_entry_bar = -1


def _dip_ok(close, high):
    """True when close is at least DIP_BPS below high (exact integer bps)."""
    return (high - close) * 10000 >= high * DIP_BPS


def _rise_ok(close, low):
    """True when close is at least RISE_BPS above low (exact integer bps)."""
    return (close - low) * 10000 >= low * RISE_BPS


def _take_profit_hit(close):
    """True when close is at least TAKE_PROFIT_BPS above the entry close."""
    return close * 10000 >= _entry_close * (10000 + TAKE_PROFIT_BPS)


def on_batch(state, batch):
    global _last_t, _entry_close, _entry_bar
    if state.warming_up:
        return []
    bar = state.latest.get(SYMBOL)
    if bar is None:
        return []
    # A minute with no bar for CBBTC repeats the previous close; never
    # record the same bar twice.
    if bar["t"] == _last_t:
        return []
    _last_t = bar["t"]
    close = int(bar["c"])
    _closes.append(close)
    _highs.append(int(bar["h"]))
    _lows.append(int(bar["l"]))
    k = state.seq

    holding = state.positions.get(SYMBOL)
    if holding is not None and holding.qty > 0:
        if _entry_close is not None and (_take_profit_hit(close)
                                         or k - _entry_bar >= HOLD_BARS):
            _entry_close = None
            _entry_bar = -1
            return [{"side": "sell", "symbol": SYMBOL, "qty": holding.qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []

    if k > LAST_BUY_BAR or len(_closes) < HIGH_BARS:
        return []
    high20 = max(_highs[-HIGH_BARS:])
    low5 = min(_lows[-LOW_BARS:])
    if not (_dip_ok(close, high20) and _rise_ok(close, low5)):
        return []
    if state.cash <= 0:
        return []
    _entry_close = close
    _entry_bar = k
    return [{"side": "buy", "symbol": SYMBOL,
             "notional_quote_units": state.cash,
             "max_slippage_bps": MAX_SLIPPAGE_BPS}]


makefun_bars.run(on_batch)
