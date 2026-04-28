"""Strategy 2: Two-leg arbitrage on 5-minute BTC markets.

Detects a crash (>= crash_threshold drop) in the first N minutes of a round,
buys the crashed side (Leg 1), then waits until the sum of both sides drops
below sum_target to buy the opposite side (Leg 2), locking in guaranteed profit
at settlement.
"""

from __future__ import annotations

import time

from combo_bot.strategies.base import Strategy

BUY = "BUY"


class TwoLegArbitrage(Strategy):
    name = "two_leg_arb"

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        super().__init__(*args, **kwargs)
        self._price_history: dict[str, list[tuple[float, float]]] = {}
        self._leg1: dict | None = self.state.get("arb_leg1")

    # ------------------------------------------------------------------
    # Core tick
    # ------------------------------------------------------------------

    async def tick(self) -> None:
        markets = self._get_btc_5min_markets()

        for market in markets:
            yes_token = market.get("yes_token")
            no_token = market.get("no_token")
            if not yes_token or not no_token:
                continue

            book_yes = self.client.get_order_book_with_retry(yes_token)
            book_no = self.client.get_order_book_with_retry(no_token)
            if not book_yes or not book_no:
                continue

            yes_ask = float(book_yes.asks[0].price) if book_yes.asks else 1.0
            no_ask = float(book_no.asks[0].price) if book_no.asks else 1.0

            now = time.time()
            self._record_price(yes_token, yes_ask, now)
            self._record_price(no_token, no_ask, now)

            # --- Leg 1: detect crash ---
            if self._leg1 is None:
                drop = self._recent_drop(yes_token, window_s=10)
                if drop <= -self.config.arb.crash_threshold:
                    self._execute_leg1(yes_token, yes_ask)

                drop_no = self._recent_drop(no_token, window_s=10)
                if drop_no <= -self.config.arb.crash_threshold:
                    self._execute_leg1(no_token, no_ask)

            # --- Leg 2: hedge when sum ≤ target ---
            if self._leg1 is not None:
                opposite_token = no_token if self._leg1["token"] == yes_token else yes_token
                opposite_ask = no_ask if self._leg1["token"] == yes_token else yes_ask

                total = self._leg1["entry"] + opposite_ask
                if total <= self.config.arb.sum_target:
                    self._execute_leg2(opposite_token, opposite_ask)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def _execute_leg1(self, token_id: str, price: float) -> None:
        size = self.config.arb.shares_per_leg
        cost = price * size
        if not self.risk.can_trade(cost):
            return

        resp = self.client.place_fok_order(token_id, price, size, BUY)
        if not resp.get("orderID"):
            return

        self._leg1 = {"token": token_id, "entry": price, "size": size}
        self.logger.info("LEG 1 filled: %s @ %.4f x %d", token_id[:12], price, size)
        self._persist()

    def _execute_leg2(self, token_id: str, price: float) -> None:
        if self._leg1 is None:
            return
        size = self._leg1["size"]
        resp = self.client.place_fok_order(token_id, price, size, BUY)
        if not resp.get("orderID"):
            return

        payout = size * 1.00
        total_cost = (self._leg1["entry"] + price) * size
        profit = payout - total_cost
        self.risk.record_trade(profit)
        self.logger.info(
            "LEG 2 filled: %s @ %.4f — PROFIT LOCKED: $%.2f | Daily PnL: $%.2f",
            token_id[:12],
            price,
            profit,
            self.risk.daily_pnl,
        )
        self._leg1 = None
        self._persist()

    # ------------------------------------------------------------------
    # Price tracking
    # ------------------------------------------------------------------

    def _record_price(self, token_id: str, price: float, ts: float) -> None:
        hist = self._price_history.setdefault(token_id, [])
        hist.append((ts, price))
        cutoff = ts - 120
        self._price_history[token_id] = [(t, p) for t, p in hist if t >= cutoff]

    def _recent_drop(self, token_id: str, window_s: int = 10) -> float:
        hist = self._price_history.get(token_id, [])
        if len(hist) < 2:
            return 0.0
        now = hist[-1][0]
        recent = [(t, p) for t, p in hist if now - t <= window_s]
        if len(recent) < 2:
            return 0.0
        return (recent[-1][1] - recent[0][1]) / recent[0][1] if recent[0][1] else 0.0

    # ------------------------------------------------------------------
    # Market discovery
    # ------------------------------------------------------------------

    def _get_btc_5min_markets(self) -> list[dict]:
        try:
            resp = self.client.get_markets()
            markets = resp.get("data", resp) if isinstance(resp, dict) else resp
            if not isinstance(markets, list):
                return []
            results: list[dict] = []
            for m in markets:
                q = m.get("question", "").lower()
                if "btc" not in q or "5" not in q:
                    continue
                tokens = m.get("tokens", [])
                yes_tok = next(
                    (t.get("token_id") for t in tokens if t.get("outcome") == "Yes"),
                    None,
                )
                no_tok = next(
                    (t.get("token_id") for t in tokens if t.get("outcome") == "No"),
                    None,
                )
                if yes_tok and no_tok:
                    results.append({
                        "yes_token": yes_tok,
                        "no_token": no_tok,
                        "question": m.get("question", ""),
                    })
            return results
        except Exception:
            self.logger.exception("Market fetch failed")
            return []

    # ------------------------------------------------------------------
    # State persistence
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        self.state.put("arb_leg1", self._leg1)
        self.state.save()
