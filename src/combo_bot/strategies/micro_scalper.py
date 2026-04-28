"""Strategy 1: Micro-scalper for high-frequency small trades on 5-min BTC markets.

Targets liquid short-duration markets.  Places small buy orders when the price
is below a threshold, then sets a take-profit sell at +N%.  Designed for
accounts with limited capital ($7–$100 range).
"""

from __future__ import annotations

import time
from collections import defaultdict

from combo_bot.strategies.base import Strategy

BUY = "BUY"
SELL = "SELL"


class MicroScalper(Strategy):
    name = "scalper"

    def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        super().__init__(*args, **kwargs)
        self._trades_this_hour: int = 0
        self._hour_start: float = time.time()
        self._open_positions: dict[str, dict] = defaultdict(dict)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _reset_hourly_counter(self) -> None:
        now = time.time()
        if now - self._hour_start >= 3600:
            self.logger.info("Hourly reset — trades last hour: %d", self._trades_this_hour)
            self._trades_this_hour = 0
            self._hour_start = now

    def _can_trade(self) -> bool:
        self._reset_hourly_counter()
        if self._trades_this_hour >= self.config.scalper.max_trades_per_hour:
            return False
        return True

    # ------------------------------------------------------------------
    # Core tick
    # ------------------------------------------------------------------

    async def tick(self) -> None:
        if not self._can_trade():
            return

        markets = self._get_btc_5min_markets()
        for market in markets:
            token_id = market.get("token_id", "")
            if not token_id:
                continue

            book = self.client.get_order_book_with_retry(token_id)
            if not book or not book.asks:
                continue

            best_ask = float(book.asks[0].price)

            if best_ask >= 0.50:
                continue

            cost = best_ask * self._share_size(best_ask)
            if not self.risk.can_trade(cost):
                continue

            size = self._share_size(best_ask)
            resp = self.client.place_fok_order(token_id, best_ask, size, BUY)
            if not resp.get("orderID"):
                continue

            self._trades_this_hour += 1

            take_profit = round(best_ask * (1 + self.config.scalper.profit_target_pct / 100), 4)
            self.client.place_limit_order(token_id, take_profit, size, SELL)

            self._open_positions[token_id] = {
                "entry": best_ask,
                "size": size,
                "take_profit": take_profit,
                "stop_loss": round(best_ask * (1 - self.config.scalper.loss_limit_pct / 100), 4),
            }
            self._persist()

    # ------------------------------------------------------------------
    # Position sizing
    # ------------------------------------------------------------------

    def _share_size(self, price: float) -> float:
        max_shares = self.config.max_position_usd / price if price > 0 else 0
        return min(max_shares, 5.0)

    # ------------------------------------------------------------------
    # Market discovery
    # ------------------------------------------------------------------

    def _get_btc_5min_markets(self) -> list[dict]:
        try:
            resp = self.client.get_markets()
            markets = resp.get("data", resp) if isinstance(resp, dict) else resp
            if not isinstance(markets, list):
                return []
            return [
                {"token_id": tok.get("token_id", ""), "question": m.get("question", "")}
                for m in markets
                if "btc" in m.get("question", "").lower() and "5" in m.get("question", "")
                for tok in m.get("tokens", [])
            ]
        except Exception:
            self.logger.exception("Market fetch failed")
            return []

    # ------------------------------------------------------------------
    # State persistence
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        self.state.put("scalper_positions", dict(self._open_positions))
        self.state.put("scalper_trades_hour", self._trades_this_hour)
        self.state.save()
