# btc-race-24h-20261130-0200 — Deep-Dip Bounce Bot

[![make.fun · btc-race-24h-20261130-0200](https://make.fun/badge/btc-race-24h-20261130-0200.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261130-0200/Chapo1245/btc-race-24h-20261130-0200-chapo124574/rank.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261130-0200/Chapo1245/btc-race-24h-20261130-0200-chapo124574/reward.svg)](https://make.fun/bounty/btc-race-24h-20261130-0200?utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261130-0200)

[![owner](https://img.shields.io/badge/owner-Chapo1245-blue)](https://github.com/Chapo1245)
[![bounty](https://img.shields.io/badge/make.fun-btc--race--24h--20261130--0200-green)](https://make.fun/c/btc-race-24h-20261130-0200)

A Python bot that trades Coinbase Wrapped BTC (cbBTC) against USDC, minute by
minute, in the make.fun bars replay. Long only, one position, full size,
deterministic. Standard library only, plus the kit's Python SDK shim vendored
byte-for-byte under `vendor/`.

## Strategy

This dev window is a mean-reversion market: it trends only +15 bps over 24
hours, 1-minute moves average 6.8 bps, and trend-following (EMA cross) loses
on every parameter set tried. Sharp dips bounce back slowly: closes 100+ bps
under their 30-bar high recover a median +150 bps over the next 300 bars.

- **Entry:** the latest close is at least 100 bps below the highest bar high
  of the last 30 bars. Buy with all cash.
- **Exit:** take profit at +200 bps above the entry close, or sell everything
  480 bars after the buy was decided, whichever comes first.
- **No stop-loss:** every stop level tested on the dev window either never
  fired or sold the dip and re-bought it worse.
- **No buys after bar 1380:** a position opened in the last hour cannot
  reach its take-profit or its timeout before the window ends, so it would
  only be flattened at a loss.

## Dev-window result (local replay, exact harness fill math)

| Net PnL | Trades | Max drawdown | Fees | Net PnL at 2x fees |
|---|---|---|---|---|
| **+$35.42** | 4 fills (2 round trips) | 1.00% | $1.63 | **+$33.77** |

Buy-and-hold on the same window loses $2.77; the house momentum and
EMA-cross baselines lose. Two independent runs produce byte-identical action
logs (deterministic). The result sits in the middle of a wide plateau
(dip 90–100 bps, 30–60 bar lookback, TP 150–300 bps, timeout 300–480 bars
all make +$18 to +$30), not on a tuned spike.

## Files

- `main.py` — the bot (entrypoint)
- `vendor/makefun_bars.py` — the kit's Python SDK shim, byte-identical copy
- `LICENSE` — MIT

## Run locally

The kit grades the bot with `node cli/makefun.mjs grade-local --kit . --bot <repo>
--driver docker` (Python runs only inside Docker). Without Docker, a replay
harness that reproduces the official fill math to the cent (validated on
buy-and-hold: −$2.768185, matching the official grade exactly) drives
`main.py` over the protocol and reports the same numbers.
