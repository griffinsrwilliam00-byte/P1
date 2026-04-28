"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def _bool(val: str) -> bool:
    return val.strip().lower() in ("true", "1", "yes")


@dataclass(frozen=True)
class ScalperConfig:
    profit_target_pct: float = 15.0
    loss_limit_pct: float = 8.0
    max_trades_per_hour: int = 20


@dataclass(frozen=True)
class ArbConfig:
    shares_per_leg: int = 4
    sum_target: float = 0.95
    crash_threshold: float = 0.15
    window_minutes: int = 2


@dataclass(frozen=True)
class MakerConfig:
    spread_pct: float = 2.0
    order_size: int = 100
    refresh_seconds: int = 30


@dataclass(frozen=True)
class Config:
    # Credentials
    polygon_private_key: str = ""
    clob_api_key: str = ""
    clob_api_secret: str = ""
    clob_api_passphrase: str = ""

    # Strategy toggles
    enable_scalper: bool = True
    enable_two_leg_arb: bool = True
    enable_maker: bool = True

    # Risk
    starting_balance: float = 100.0
    max_daily_loss: float = 20.0
    daily_profit_target: float = 50.0
    max_position_usd: float = 5.0

    # Strategy-specific
    scalper: ScalperConfig = field(default_factory=ScalperConfig)
    arb: ArbConfig = field(default_factory=ArbConfig)
    maker: MakerConfig = field(default_factory=MakerConfig)

    # General
    poll_interval: int = 5
    log_level: str = "INFO"
    state_file: str = "state/bot_state.json"

    @classmethod
    def from_env(cls, env_path: str | Path | None = None) -> Config:
        if env_path:
            load_dotenv(env_path)
        else:
            load_dotenv()

        scalper = ScalperConfig(
            profit_target_pct=float(os.getenv("SCALPER_PROFIT_TARGET_PCT", "15")),
            loss_limit_pct=float(os.getenv("SCALPER_LOSS_LIMIT_PCT", "8")),
            max_trades_per_hour=int(os.getenv("SCALPER_MAX_TRADES_PER_HOUR", "20")),
        )
        arb = ArbConfig(
            shares_per_leg=int(os.getenv("ARB_SHARES_PER_LEG", "4")),
            sum_target=float(os.getenv("ARB_SUM_TARGET", "0.95")),
            crash_threshold=float(os.getenv("ARB_CRASH_THRESHOLD", "0.15")),
            window_minutes=int(os.getenv("ARB_WINDOW_MINUTES", "2")),
        )
        maker = MakerConfig(
            spread_pct=float(os.getenv("MAKER_SPREAD_PCT", "2.0")),
            order_size=int(os.getenv("MAKER_ORDER_SIZE", "100")),
            refresh_seconds=int(os.getenv("MAKER_REFRESH_SECONDS", "30")),
        )

        return cls(
            polygon_private_key=os.getenv("POLYGON_PRIVATE_KEY", ""),
            clob_api_key=os.getenv("CLOB_API_KEY", ""),
            clob_api_secret=os.getenv("CLOB_API_SECRET", ""),
            clob_api_passphrase=os.getenv("CLOB_API_PASSPHRASE", ""),
            enable_scalper=_bool(os.getenv("ENABLE_SCALPER", "true")),
            enable_two_leg_arb=_bool(os.getenv("ENABLE_TWO_LEG_ARB", "true")),
            enable_maker=_bool(os.getenv("ENABLE_MAKER", "true")),
            starting_balance=float(os.getenv("STARTING_BALANCE", "100.0")),
            max_daily_loss=float(os.getenv("MAX_DAILY_LOSS", "20.0")),
            daily_profit_target=float(os.getenv("DAILY_PROFIT_TARGET", "50.0")),
            max_position_usd=float(os.getenv("MAX_POSITION_USD", "5.0")),
            scalper=scalper,
            arb=arb,
            maker=maker,
            poll_interval=int(os.getenv("POLL_INTERVAL", "5")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            state_file=os.getenv("STATE_FILE", "state/bot_state.json"),
        )
