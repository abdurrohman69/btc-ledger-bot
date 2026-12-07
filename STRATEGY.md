# STRATEGY.md — Tidekeeper

## Goal

Maximise `final BTC × (1 − worst drawdown)` on 288 fifteen-minute steps of
ETH, SOL and RAY quoted in BTC, starting from 1.0 BTC, with a 0.3% fee per
trade and fills at the next candle's open. A bot that never trades scores
exactly 1.0 and takes no prize, so the bot must trade — but every trade
risks both fees and drawdown, and the drawdown multiplies the final BTC.
The strategy is therefore: trade rarely, only into a proved trend, in
fixed slices, and cut losers fast.

## Signals (per asset, from its own BTC-quoted closes only)

- **Trend filter:** fast EMA over 8 steps (2h) above slow EMA over 32
  steps (8h). Computed on closes as floats; prices themselves are parsed
  as exact integers and only converted for the signal math.
- **Momentum confirmation:** 12-step (3h) return ≥ +1.2% and 48-step
  (12h) return ≥ 0. A 15-minute move is ~0.3–0.5% noise and a round trip
  costs 0.6% in fees, so a 1.2% three-hour move is the smallest entry
  signal that can plausibly pay.
- **No volume signal:** volume is always `"0"` in this feed, so it is
  ignored.

## Entries

- One position per asset at most, 30% of total holdings each (so at most
  90% invested, and each buy is checked against the bot's own tracked BTC
  balance minus pending buys — a buy that could not fill is never sent).
- No entries before step 48 (the 48-step lookback needs warming up), no
  re-entry for 4 steps after an asset is sold, and no new entries from
  step 270 on (too little time left for a move to beat the fees).
- No pyramiding: a second buy into an asset already held is never sent.

## Exits (per position)

- **Trailing stop:** sell 100% when the close falls 5% below the best
  close since entry.
- **Trend break:** sell 100% when the fast EMA crosses back below the
  slow EMA while the 12-step return is negative.
- **Drawdown brake (portfolio):** when total equity falls 2% below its
  running peak, sell every held position and reset the peak baseline to
  current equity, so the brake measures fresh drawdown from there.

## Ledger

The bot mirrors the replay engine in exact integers (pBTC and 1e-12
units): every pending order is settled at the next candle's open with the
engine's fee formula, and an order whose asset has no candle at the next
step is dropped as rejected. That keeps the bot's view of its BTC balance,
positions and total holdings exact, so sizing and affordability decisions
use true numbers, not estimates.

## What it does not do

- No randomness (deterministic: identical candles give identical
  decisions, as the two-run check requires), no network, no files, no
  clock, no exchange data — paper trading on the harness feed only.
- No shorting, no leverage, no cross-asset hedging: every position is a
  long alt/BTC position funded from the BTC balance.
- No fitted per-asset parameters: the same thresholds apply to ETH, SOL
  and RAY. Parameters were chosen on the dev window and checked on split
  halves (flat first half vs trending second half) for robustness rather
  than for the best full-window number; the trailing-stop level sits on a
  plateau (4–7% give the same dev result).

## Local backtest (dev window, house engine re-implemented locally)

- Full 288 steps: final 1.0668 BTC, score 1.0478 BTC, worst drawdown
  1.78%, 7 filled trades, 0 rejected orders.
- First half (flat market): final 0.9976 BTC, score 0.9901 — the bot
  mostly holds BTC.
- Second half (uptrend): final 1.0689 BTC, score 1.0498.
