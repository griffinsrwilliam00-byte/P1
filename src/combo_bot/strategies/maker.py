"""Strategy 3: Two-sided maker bot — posts limit orders on both sides of BTC markets.

Maker orders have zero fees on Polymarket and may earn rebates.  The bot
maintains resting orders on both the YES and NO books, refreshing them
periodically to track the mid-market price.
"""

from __future__ import annotations

import time

from combo_bot.strategies.base import Strategy

BUY = "BUY"
SELL = "SELL"


class MakerBot(Strategy):
    name = "maker"

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        super().__init__(*args, **kwargs)
        self._active_orders: dict[str, list[str]] = {}
        self._last_refresh: float = 0.0

    # ------------------------------------------------------------------
    # Core tick
    # ------------------------------------------------------------------

    async def tick(self) -> None:
        now = time.time()
        if now - self._last_refresh < self.config.maker.refresh_seconds:
            return

        markets = self._get_active_markets()
        for market in markets:
            yes_token = market.get("yes_token")
            no_token = market.get("no_token")
            if not yes_token or not no_token:
                continue

            self._cancel_stale_orders(yes_token)
            self._cancel_stale_orders(no_token)

            book = self.client.get_order_book_with_retry(yes_token)
            if not book or not book.bids or not book.asks:
                continue

            best_bid = float(book.bids[0].price)
            best_ask = float(book.asks[0].price)
            mid = (best_bid + best_ask) / 2

            spread_frac = self.config.maker.spread_pct / 100
            buy_price = round(mid * (1 - spread_frac), 4)
            sell_price = round(mid * (1 + spread_frac), 4)
            size = self.config.maker.order_size

            cost = buy_price * size
            if not self.risk.can_trade(cost):
                continue

            buy_resp = self.client.place_limit_order(yes_token, buy_price, size, BUY)
            sell_resp = self.client.place_limit_order(no_token, sell_price, size, SELL)

            self._track_order(yes_token, buy_resp.get("orderID", ""))
            self._track_order(no_token, sell_resp.get("orderID", ""))

        self._last_refresh = now
        self._persist()

    # ------------------------------------------------------------------
    # Order management
    # ------------------------------------------------------------------

    def _cancel_stale_orders(self, token_id: str) -> None:
        order_ids = self._active_orders.pop(token_id, [])
        for oid in order_ids:
            if oid:
                try:
                    self.client.cancel_order(oid)
                except Exception:
                    self.logger.debug("Cancel failed for %s", oid)

    def _track_order(self, token_id: str, order_id: str) -> None:
        if order_id:
            self._active_orders.setdefault(token_id, []).append(order_id)

    # ------------------------------------------------------------------
    # Market discovery
    # ------------------------------------------------------------------

    def _get_active_markets(self) -> list[dict]:
        try:
            resp = self.client.get_markets()
            markets = resp.get("data", resp) if isinstance(resp, dict) else resp
            if not isinstance(markets, list):
                return []
            results: list[dict] = []
            for m in markets:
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
            return results[:5]
        except Exception:
            self.logger.exception("Market fetch failed")
            return []

    # ------------------------------------------------------------------
    # State persistence
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        self.state.put("maker_orders", self._active_orders)
        self.state.save()
