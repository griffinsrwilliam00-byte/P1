"""Polymarket CLOB client wrapper with retry logic and helpers."""

from __future__ import annotations

import logging
import time
from typing import Any

from py_clob_client.client import ClobClient
from py_clob_client.clob_types import OrderArgs, OrderType
from py_clob_client.constants import POLYGON

from combo_bot.config import Config

logger = logging.getLogger("combo_bot.client")

CLOB_HOST = "https://clob.polymarket.com"
CHAIN_ID = POLYGON


class PolymarketClient:
    """Thin wrapper around ClobClient with convenience methods."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._fee_cache: dict[str, float] = {}

        creds = None
        if config.clob_api_key:
            creds = {
                "apiKey": config.clob_api_key,
                "secret": config.clob_api_secret,
                "passphrase": config.clob_api_passphrase,
            }

        self._client = ClobClient(
            host=CLOB_HOST,
            chain_id=CHAIN_ID,
            key=config.polygon_private_key or None,
            creds=creds,  # type: ignore[arg-type]
        )

    @property
    def raw(self) -> ClobClient:
        return self._client

    # ------------------------------------------------------------------
    # Markets
    # ------------------------------------------------------------------

    def get_markets(self, *, next_cursor: str = "") -> dict[str, Any]:
        return self._client.get_markets(next_cursor=next_cursor)

    def get_market(self, condition_id: str) -> dict[str, Any]:
        return self._client.get_market(condition_id=condition_id)

    # ------------------------------------------------------------------
    # Order book
    # ------------------------------------------------------------------

    def get_order_book(self, token_id: str) -> Any:
        return self._client.get_order_book(token_id)

    def get_order_book_with_retry(self, token_id: str, retries: int = 3) -> Any:
        for attempt in range(retries):
            try:
                return self._client.get_order_book(token_id)
            except Exception:
                if attempt == retries - 1:
                    raise
                time.sleep(1)
        return None

    # ------------------------------------------------------------------
    # Fee rate
    # ------------------------------------------------------------------

    def get_fee_rate_bps(self, token_id: str) -> float:
        if token_id not in self._fee_cache:
            resp = self._client.get_tick_size(token_id)
            self._fee_cache[token_id] = float(resp) if resp else 0.0
        return self._fee_cache[token_id]

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def place_limit_order(
        self,
        token_id: str,
        price: float,
        size: float,
        side: str,
        order_type: OrderType = OrderType.GTC,
    ) -> dict[str, Any]:
        order = OrderArgs(
            token_id=token_id,
            price=price,
            size=size,
            side=side,
            order_type=order_type,
        )
        resp: dict[str, Any] = self._client.create_and_post_order(order)
        oid = resp.get("orderID", "?")
        logger.info("Order placed: %s %s @ %.4f x %.2f → %s", side, token_id[:12], price, size, oid)
        return resp

    def place_fok_order(
        self,
        token_id: str,
        price: float,
        size: float,
        side: str,
    ) -> dict[str, Any]:
        return self.place_limit_order(token_id, price, size, side, OrderType.FOK)

    def cancel_order(self, order_id: str) -> Any:
        return self._client.cancel(order_id)

    def cancel_all(self) -> Any:
        return self._client.cancel_all()

    def get_open_orders(self) -> list[dict[str, Any]]:
        return self._client.get_orders()
