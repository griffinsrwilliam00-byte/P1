"""Abstract base class for all trading strategies."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod

from combo_bot.client import PolymarketClient
from combo_bot.config import Config
from combo_bot.risk import RiskManager
from combo_bot.state import StateStore


class Strategy(ABC):
    """Base class every strategy must implement."""

    name: str = "base"

    def __init__(
        self,
        client: PolymarketClient,
        config: Config,
        risk: RiskManager,
        state: StateStore,
    ) -> None:
        self.client = client
        self.config = config
        self.risk = risk
        self.state = state
        self.logger = logging.getLogger(f"combo_bot.{self.name}")
        self._running = False

    @abstractmethod
    async def tick(self) -> None:
        """Execute one cycle of the strategy."""

    async def run(self) -> None:
        self._running = True
        self.logger.info("Strategy started")
        while self._running:
            if self.risk.is_halted:
                self.logger.info("Risk halt active (%s) — sleeping", self.risk.halt_reason)
                await asyncio.sleep(60)
                continue
            try:
                await self.tick()
            except Exception:
                self.logger.exception("Tick error")
            await asyncio.sleep(self.config.poll_interval)

    def stop(self) -> None:
        self._running = False
        self.logger.info("Strategy stopped")
