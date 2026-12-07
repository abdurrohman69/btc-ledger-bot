#!/usr/bin/env python3
"""Tidekeeper: a drawdown-first trend bot for BTC Ledger (btc-ledger/v1).

Idea: alt/BTC ratios drift in multi-hour trends, while 15-minute noise is
about 0.3-0.5% and a round trip costs 0.6% in fees. So this bot only trades
a trend that has already proved itself over several candles, sizes each
position at a fixed slice of total holdings, and cuts it on a trailing stop
or a trend break instead of trying to catch every wiggle.

Signals (per asset, from its own BTC-quoted closes only):
  * fast EMA (span 8 steps = 2h) above slow EMA (span 32 steps = 8h);
  * 12-step return (>= +1.2%) and 48-step return (>= 0) confirm the move;
  * a trailing stop 5% below the best close since entry, a trend-break exit
    (fast EMA back below slow EMA with a negative 12-step return), and a
    2% portfolio drawdown brake that liquidates and resets its peak.

Ledger: the bot mirrors the replay engine in integers (pBTC / 1e-12 units),
so it knows its BTC balance, pending fills and total holdings exactly and
never issues a buy its balance cannot cover. Fills land at the next
candle's open, exactly as the engine does them; a fill that never arrives
(a missing next candle) is dropped as rejected.

Protocol: one JSON candle per stdin line, exactly one JSON decision per
line on stdout, flushed at once. stdlib only, no network, no randomness,
no state between runs: the same candles always give the same answers.
"""

import json
import sys

STEP_MS = 15 * 60_000
ASSETS = ("ETH", "SOL", "RAY")
START_PBTC = 10 ** 12

# --- tuned constants (chosen on the dev window, checked on split halves) ---
FAST_SPAN = 8
SLOW_SPAN = 32
RET12_MIN = 0.012      # 12-step (3h) return needed to enter
RET48_MIN = 0.0        # 48-step (12h) return must not be negative
BUY_PCT = 30           # % of total holdings per new position
TRAIL_PCT = 0.05       # sell when close falls 5% under the post-entry peak
DD_BRAKE = 0.02        # sell everything when equity is 2% under its peak
COOLDOWN_STEPS = 4     # steps to wait before re-entering an asset just sold
NO_BUY_STEP = 270      # no new entries in the last 18 steps of a 288 window
HISTORY = 64           # closes kept per asset (covers the 48-step lookback)

HOLD = {"action": "hold"}


class Asset:
    __slots__ = ("closes", "ema_fast", "ema_slow", "qty", "pending",
                 "peak", "cool_until")

    def __init__(self):
        self.closes = []        # recent closes, floats (pBTC per unit)
        self.ema_fast = None
        self.ema_slow = None
        self.qty = 0            # units held, in 1e-12 units
        self.pending = None     # (side, amount, t) waiting to fill
        self.peak = 0.0         # best close since the current entry
        self.cool_until = -1    # step index before which re-entry is barred


def _ema(prev, price, span):
    alpha = 2.0 / (span + 1.0)
    return price if prev is None else prev + alpha * (price - prev)


class Bot:
    def __init__(self):
        self.btc = START_PBTC
        self.latest = {}        # asset -> latest close (int pBTC)
        self.assets = {a: Asset() for a in ASSETS}
        self.step = -1          # index of the current 15-minute step
        self.last_t = None
        self.peak_equity = START_PBTC

    # -- exact-integer ledger (mirrors the replay engine) -------------------
    def _fill(self, asset, st, open_px, t):
        """Settle `asset`'s pending order at this candle's open, if it is the
        very next step after the decision; otherwise it was rejected."""
        pend = st.pending
        if pend is None:
            return
        st.pending = None
        if t != pend[2] + STEP_MS:
            return  # no candle at the next step: rejected, nothing changed
        side, amount = pend[0], pend[1]
        if side == "buy":
            qty = ((amount * 9970 // 10000) * 10 ** 12) // open_px
            if qty == 0:
                return
            self.btc -= amount
            st.qty += qty
            st.peak = self.latest.get(asset, open_px) / 1.0
        else:
            gross = (amount * open_px) // 10 ** 12
            self.btc += gross * 9970 // 10000
            st.qty -= amount

    def equity(self):
        e = self.btc
        for a, st in self.assets.items():
            if st.qty > 0 and a in self.latest:
                e += (st.qty * self.latest[a]) // 10 ** 12
        return e

    def pending_buy_spend(self):
        return sum(st.pending[1] for st in self.assets.values()
                   if st.pending is not None and st.pending[0] == "buy")

    # -- one line -------------------------------------------------------------
    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset = c.get("asset")
        t = c.get("t")
        open_s, close_s = c.get("open"), c.get("close")
        if asset not in self.assets or type(t) is not int:
            return HOLD
        if not (isinstance(open_s, str) and open_s.isascii() and open_s.isdigit()
                and isinstance(close_s, str) and close_s.isascii()
                and close_s.isdigit()):
            return HOLD
        if len(open_s) > 20 or len(close_s) > 20:
            return HOLD
        if self.last_t != t:
            self.last_t = t
            self.step += 1
        st = self.assets[asset]
        open_px, close_px = int(open_s), int(close_s)
        if open_px <= 0 or close_px <= 0:
            return HOLD

        # Settle any pending order for this asset at this candle's open.
        self._fill(asset, st, open_px, t)
        self.latest[asset] = close_px

        # Update trend state on the close.
        close_f = float(close_px)
        st.closes.append(close_f)
        if len(st.closes) > HISTORY:
            del st.closes[0]
        st.ema_fast = _ema(st.ema_fast, close_f, FAST_SPAN)
        st.ema_slow = _ema(st.ema_slow, close_f, SLOW_SPAN)
        if st.qty > 0 and close_f > st.peak:
            st.peak = close_f

        # Drawdown brake: liquidate this asset and reset the peak baseline.
        equity = self.equity()
        if equity > self.peak_equity:
            self.peak_equity = equity
        brake = equity < self.peak_equity * (1.0 - DD_BRAKE)
        if brake:
            self.peak_equity = equity
        if st.pending is not None:
            return HOLD  # an order is already in flight for this asset

        if st.qty > 0:
            ret12 = self._ret(st, 12)
            trail_hit = st.peak > 0.0 and close_f < st.peak * (1.0 - TRAIL_PCT)
            trend_broken = (st.ema_fast < st.ema_slow and ret12 is not None
                            and ret12 < 0.0)
            if brake or trail_hit or trend_broken:
                st.cool_until = self.step + COOLDOWN_STEPS
                # Sell the whole position: the engine sells min(want worth
                # at the latest close, position), with pct 100 that is the
                # whole position; record it as pending so the fill below is
                # tracked and no second sell is issued before it lands.
                want = equity  # pct 100 of total holdings
                qty = (want * 10 ** 12) // close_px
                st.pending = ("sell", qty if qty < st.qty else st.qty, t)
                return {"action": "sell", "pct": 100}
            return HOLD

        # Flat: only buy a confirmed trend, early enough to matter.
        if brake or self.step < 48 or self.step >= NO_BUY_STEP:
            return HOLD
        if self.step < st.cool_until:
            return HOLD
        ret12 = self._ret(st, 12)
        ret48 = self._ret(st, 48)
        if ret12 is None or ret48 is None:
            return HOLD
        if not (st.ema_fast > st.ema_slow and ret12 >= RET12_MIN
                and ret48 >= RET48_MIN):
            return HOLD
        spend = equity * BUY_PCT // 100
        if spend <= 0 or spend > self.btc - self.pending_buy_spend():
            return HOLD
        st.pending = ("buy", spend, t)
        return {"action": "buy", "pct": BUY_PCT}

    @staticmethod
    def _ret(st, n):
        if len(st.closes) <= n:
            return None
        old = st.closes[-1 - n]
        return st.closes[-1] / old - 1.0 if old > 0 else None


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
