# Polymarket Combo Bot

Combined trading bot for [Polymarket](https://polymarket.com) that runs three strategies concurrently with shared risk management and state persistence.

## Strategies

### 1. Micro-Scalper
High-frequency small trades on 5-minute BTC prediction markets. Buys when price is below 50¢, places a take-profit sell at +N% (default 15%). Designed for small accounts ($7–$100).

### 2. Two-Leg Arbitrage
Detects a crash (≥15% drop) on one side of a binary market within the first 2 minutes, buys the crashed side (Leg 1), then waits for the sum of both sides to drop below 0.95 to buy the opposite side (Leg 2). Since one side always settles to $1.00, this locks in guaranteed profit.

### 3. Maker Bot
Posts two-sided resting limit orders around the mid-market price. Maker orders on Polymarket have **zero fees** and may earn rebates. The bot refreshes quotes every 30 seconds to track price movement.

## Architecture

```
combo_bot/
├── main.py              # Async orchestrator — runs all strategies via asyncio
├── config.py            # Loads .env → typed Config dataclass
├── client.py            # Polymarket CLOB client wrapper (retry, fee cache)
├── risk.py              # Daily PnL limits, position sizing, kill switch
├── state.py             # JSON-backed state for crash recovery
└── strategies/
    ├── base.py           # Abstract Strategy base class
    ├── micro_scalper.py  # Strategy 1
    ├── two_leg_arb.py    # Strategy 2
    └── maker.py          # Strategy 3
```

## Quick Start

### 1. Install

```bash
pip install -e .
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your credentials and parameters
```

Required credentials:
- `POLYGON_PRIVATE_KEY` — your Polygon wallet private key
- `CLOB_API_KEY`, `CLOB_API_SECRET`, `CLOB_API_PASSPHRASE` — Polymarket API credentials

### 3. Run

```bash
# Using the installed entry point
combo-bot

# Or directly
python -m combo_bot.main

# With a custom env file
combo-bot /path/to/.env.local
```

### 4. Stop

Press `Ctrl+C` — the bot saves state and shuts down gracefully.

## Configuration

All settings are controlled via environment variables (see `.env.example` for the full list):

| Variable | Default | Description |
|---|---|---|
| `ENABLE_SCALPER` | `true` | Enable micro-scalper strategy |
| `ENABLE_TWO_LEG_ARB` | `true` | Enable two-leg arbitrage |
| `ENABLE_MAKER` | `true` | Enable maker bot |
| `STARTING_BALANCE` | `100.0` | Starting USDC balance |
| `MAX_DAILY_LOSS` | `20.0` | Stop trading after this daily loss |
| `DAILY_PROFIT_TARGET` | `50.0` | Take profits after this daily gain |
| `MAX_POSITION_USD` | `5.0` | Max position size per trade |
| `POLL_INTERVAL` | `5` | Seconds between strategy ticks |

## Risk Management

- **Daily loss limit** — bot halts all trading after cumulative daily loss exceeds threshold
- **Daily profit target** — bot halts after hitting profit target (re-enables next day)
- **Per-trade position cap** — no single trade exceeds `MAX_POSITION_USD`
- **Hourly trade limit** (scalper) — prevents runaway trading
- **State persistence** — bot state saved to JSON after every trade for crash recovery

## State Recovery

If the bot crashes, it resumes from `state/bot_state.json` on restart. This includes:
- Open scalper positions
- Active Leg 1 positions (two-leg arb)
- Active maker orders

## Disclaimer

This software is provided for educational purposes. Trading on prediction markets carries significant risk. Use at your own risk and never trade with money you cannot afford to lose.
