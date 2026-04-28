"""Main orchestrator — runs enabled strategies concurrently."""

from __future__ import annotations

import asyncio
import signal
import sys
from pathlib import Path

from combo_bot.client import PolymarketClient
from combo_bot.config import Config
from combo_bot.risk import RiskManager
from combo_bot.state import StateStore
from combo_bot.strategies.base import Strategy
from combo_bot.strategies.maker import MakerBot
from combo_bot.strategies.micro_scalper import MicroScalper
from combo_bot.strategies.two_leg_arb import TwoLegArbitrage
from combo_bot.utils.logging import setup_logging


def _build_strategies(
    client: PolymarketClient,
    config: Config,
    risk: RiskManager,
    state: StateStore,
) -> list[Strategy]:
    strategies: list[Strategy] = []
    if config.enable_scalper:
        strategies.append(MicroScalper(client, config, risk, state))
    if config.enable_two_leg_arb:
        strategies.append(TwoLegArbitrage(client, config, risk, state))
    if config.enable_maker:
        strategies.append(MakerBot(client, config, risk, state))
    return strategies


async def _run(config: Config) -> None:
    logger = setup_logging(config.log_level)
    logger.info("Polymarket Combo Bot starting")
    logger.info(
        "Strategies enabled — scalper: %s | arb: %s | maker: %s",
        config.enable_scalper,
        config.enable_two_leg_arb,
        config.enable_maker,
    )
    logger.info(
        "Risk limits — max position: $%.2f | max daily loss: $%.2f | profit target: $%.2f",
        config.max_position_usd,
        config.max_daily_loss,
        config.daily_profit_target,
    )

    client = PolymarketClient(config)
    risk = RiskManager(
        max_daily_loss=config.max_daily_loss,
        daily_profit_target=config.daily_profit_target,
        max_position_usd=config.max_position_usd,
        starting_balance=config.starting_balance,
    )
    state = StateStore(config.state_file)

    strategies = _build_strategies(client, config, risk, state)
    if not strategies:
        logger.error("No strategies enabled — exiting")
        return

    # Graceful shutdown
    loop = asyncio.get_running_loop()
    shutdown_event = asyncio.Event()

    def _handle_signal() -> None:
        logger.info("Shutdown signal received")
        for s in strategies:
            s.stop()
        shutdown_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _handle_signal)

    tasks = [asyncio.create_task(s.run()) for s in strategies]
    logger.info("All strategies running — press Ctrl+C to stop")

    # Wait until shutdown or all tasks complete
    done, pending = await asyncio.wait(
        [*tasks, asyncio.create_task(shutdown_event.wait())],
        return_when=asyncio.FIRST_COMPLETED,
    )

    # Cancel remaining tasks
    for t in pending:
        t.cancel()

    state.save()
    logger.info("Final state saved. Risk summary: %s", risk.summary())
    logger.info("Bot stopped")


def main() -> None:
    env_path: Path | None = None
    if len(sys.argv) > 1:
        env_path = Path(sys.argv[1])
    config = Config.from_env(env_path)

    if not config.polygon_private_key:
        print("ERROR: POLYGON_PRIVATE_KEY is required. Copy .env.example → .env and fill it in.")
        sys.exit(1)

    asyncio.run(_run(config))


if __name__ == "__main__":
    main()
