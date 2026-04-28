"""Risk manager — enforces daily PnL limits and position constraints."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

logger = logging.getLogger("combo_bot.risk")


@dataclass
class RiskManager:
    max_daily_loss: float
    daily_profit_target: float
    max_position_usd: float
    starting_balance: float

    # Internal tracking
    _daily_pnl: float = 0.0
    _trade_count: int = 0
    _current_date: date = field(default_factory=date.today)
    _halted: bool = False
    _halt_reason: str = ""

    # ------------------------------------------------------------------
    # Daily reset
    # ------------------------------------------------------------------

    def _maybe_reset_day(self) -> None:
        today = date.today()
        if today != self._current_date:
            logger.info(
                "New trading day. Previous PnL: $%.2f across %d trades",
                self._daily_pnl,
                self._trade_count,
            )
            self._daily_pnl = 0.0
            self._trade_count = 0
            self._current_date = today
            self._halted = False
            self._halt_reason = ""

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def is_halted(self) -> bool:
        self._maybe_reset_day()
        return self._halted

    @property
    def halt_reason(self) -> str:
        return self._halt_reason

    @property
    def daily_pnl(self) -> float:
        return self._daily_pnl

    @property
    def trade_count(self) -> int:
        return self._trade_count

    def can_trade(self, cost_usd: float) -> bool:
        self._maybe_reset_day()
        if self._halted:
            return False
        if cost_usd > self.max_position_usd:
            logger.warning("Position $%.2f exceeds max $%.2f", cost_usd, self.max_position_usd)
            return False
        return True

    def record_trade(self, pnl: float) -> None:
        self._maybe_reset_day()
        self._daily_pnl += pnl
        self._trade_count += 1

        if self._daily_pnl <= -self.max_daily_loss:
            self._halted = True
            self._halt_reason = f"Daily loss limit hit: ${self._daily_pnl:.2f}"
            logger.warning("HALT: %s", self._halt_reason)
        elif self._daily_pnl >= self.daily_profit_target:
            self._halted = True
            self._halt_reason = f"Daily profit target reached: ${self._daily_pnl:.2f}"
            logger.info("HALT: %s", self._halt_reason)

    def summary(self) -> dict[str, float | int | bool]:
        return {
            "daily_pnl": self._daily_pnl,
            "trade_count": self._trade_count,
            "halted": self._halted,
            "halt_reason": self._halt_reason,
        }
