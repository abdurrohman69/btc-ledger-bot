# Tidekeeper — BTC Ledger trend bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/abdurrohman69/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/abdurrohman69/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A paper-trading bot for the make.fun competition
**"BTC Ledger: Trade 3 Assets, Keep the Most BTC"** (`btc-ledger/v1`).
It starts with 1.0 BTC, trades ETH, SOL and RAY quoted in BTC on 15-minute
candles, and is scored on final BTC × (1 − worst drawdown).

## Strategy (one paragraph)

Ride multi-hour alt/BTC trends and nothing else. For each asset the bot
tracks a fast EMA (8 steps) and a slow EMA (32 steps) plus the 12-step and
48-step returns; it buys 30% of total holdings only when the fast EMA is
above the slow one *and* the 12-step return is at least +1.2% with a
non-negative 48-step return — a move big enough to beat the 0.3% fee per
side with room to spare. It exits on a 5% trailing stop under the best
close since entry, on a trend break (fast EMA back below slow EMA with a
negative 12-step return), or on a 2% portfolio drawdown brake. It keeps an
exact integer ledger of its BTC balance and positions (mirroring the replay
engine), so it never issues a buy its balance cannot cover, never re-sells
a filled position, and never trades in the first 48 steps (warm-up) or the
last 18 steps of the window. See [STRATEGY.md](STRATEGY.md) for the full
description.

## Run

```sh
python3 main.py < candles.ndjson > decisions.ndjson
```

One JSON candle per stdin line, exactly one JSON decision per line on
stdout (`{"action":"hold"}` or `{"action":"buy","pct":N}` /
`{"action":"sell","pct":N}`, N = 20..100). Python 3 stdlib only, no
network, no randomness: the same candles always give the same answers.

## Local backtest (dev window, kit dataset)

Simulated with a local re-implementation of the house engine (exact
integer math, 0.3% fee, fill at next open):

| window | final BTC | score (BTC) | worst drawdown | filled trades |
|---|---|---|---|---|
| full dev (288 steps) | 1.0668 | 1.0478 | 1.78% | 7 |
| first half (144 steps, flat market) | 0.9976 | 0.9901 | 0.75% | 3 |
| second half (144 steps, uptrend) | 1.0689 | 1.0498 | 1.78% | 3 |

\* half-window runs start from a fresh 1 BTC; the first half was flat
(ETH +0.06%, SOL −0.88%, RAY +0.39% vs BTC), so the bot mostly sat in BTC
and lost ~1% to fees on a few false starts; the second half rode the
+8–9% uptrend.

## License

MIT — see [LICENSE](LICENSE).
