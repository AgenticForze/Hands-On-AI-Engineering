"""Loads and validates environment configuration for the trading bot."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


def _bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _csv(value: str) -> list[str]:
    return [item.strip().upper() for item in value.split(",") if item.strip()]


@dataclass
class Config:
    # Telegram
    telegram_api_id: int
    telegram_api_hash: str
    telegram_phone_number: str
    telegram_session_name: str
    telegram_source_channel: str
    telegram_control_chat: str

    # LLM
    anthropic_api_key: str

    # Trading mode
    trading_mode: str  # "paper" | "live"
    broker: str  # "paper" | "robinhood" | "schwab"

    # Robinhood
    robinhood_username: Optional[str]
    robinhood_password: Optional[str]
    robinhood_mfa_secret: Optional[str]

    # Schwab
    schwab_app_key: Optional[str]
    schwab_app_secret: Optional[str]
    schwab_callback_url: Optional[str]
    schwab_token_path: str

    # Risk limits
    max_position_size_usd: float
    max_daily_trades: int
    daily_loss_limit_usd: float
    symbol_allowlist: list[str] = field(default_factory=list)
    approval_timeout_seconds: int = 300

    database_path: str = "data/trading_bot.db"

    def validate(self) -> None:
        if self.broker not in {"paper", "robinhood", "schwab"}:
            raise ValueError(f"Unsupported BROKER: {self.broker}")
        if self.trading_mode not in {"paper", "live"}:
            raise ValueError(f"Unsupported TRADING_MODE: {self.trading_mode}")
        if self.trading_mode == "live" and self.broker == "paper":
            raise ValueError("TRADING_MODE=live cannot be combined with BROKER=paper")
        if self.broker == "robinhood" and not (self.robinhood_username and self.robinhood_password):
            raise ValueError("ROBINHOOD_USERNAME/ROBINHOOD_PASSWORD required for BROKER=robinhood")
        if self.broker == "schwab" and not (self.schwab_app_key and self.schwab_app_secret):
            raise ValueError("SCHWAB_APP_KEY/SCHWAB_APP_SECRET required for BROKER=schwab")


def load_config(env_file: Optional[str] = None) -> Config:
    load_dotenv(env_file or BASE_DIR / ".env")

    cfg = Config(
        telegram_api_id=int(os.environ.get("TELEGRAM_API_ID", "0") or 0),
        telegram_api_hash=os.environ.get("TELEGRAM_API_HASH", ""),
        telegram_phone_number=os.environ.get("TELEGRAM_PHONE_NUMBER", ""),
        telegram_session_name=os.environ.get("TELEGRAM_SESSION_NAME", "trading_bot_session"),
        telegram_source_channel=os.environ.get("TELEGRAM_SOURCE_CHANNEL", ""),
        telegram_control_chat=os.environ.get("TELEGRAM_CONTROL_CHAT", "me"),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        trading_mode=os.environ.get("TRADING_MODE", "paper"),
        broker=os.environ.get("BROKER", "paper"),
        robinhood_username=os.environ.get("ROBINHOOD_USERNAME") or None,
        robinhood_password=os.environ.get("ROBINHOOD_PASSWORD") or None,
        robinhood_mfa_secret=os.environ.get("ROBINHOOD_MFA_SECRET") or None,
        schwab_app_key=os.environ.get("SCHWAB_APP_KEY") or None,
        schwab_app_secret=os.environ.get("SCHWAB_APP_SECRET") or None,
        schwab_callback_url=os.environ.get("SCHWAB_CALLBACK_URL") or None,
        schwab_token_path=os.environ.get("SCHWAB_TOKEN_PATH", "data/schwab_token.json"),
        max_position_size_usd=float(os.environ.get("MAX_POSITION_SIZE_USD", "1000")),
        max_daily_trades=int(os.environ.get("MAX_DAILY_TRADES", "10")),
        daily_loss_limit_usd=float(os.environ.get("DAILY_LOSS_LIMIT_USD", "500")),
        symbol_allowlist=_csv(os.environ.get("SYMBOL_ALLOWLIST", "")),
        approval_timeout_seconds=int(os.environ.get("APPROVAL_TIMEOUT_SECONDS", "300")),
        database_path=os.environ.get("DATABASE_PATH", "data/trading_bot.db"),
    )
    return cfg
