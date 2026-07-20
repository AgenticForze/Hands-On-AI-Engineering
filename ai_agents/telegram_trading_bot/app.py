"""Entry point: wires config, storage, broker, and the Telegram listener together."""

from __future__ import annotations

import logging

from telethon import TelegramClient

from approval_manager import ApprovalManager
from brokers import get_broker
from config import load_config
from risk_manager import RiskLimits, RiskManager
from signal_parser import SignalParser
from storage import Storage
from telegram_listener import TradingBotListener

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("telegram_trading_bot")


def main() -> None:
    config = load_config()
    config.validate()

    logger.info("Starting telegram_trading_bot | mode=%s broker=%s", config.trading_mode, config.broker)

    storage = Storage(config.database_path)
    broker = get_broker(config.broker, config)
    signal_parser = SignalParser(api_key=config.anthropic_api_key)
    risk_manager = RiskManager(
        limits=RiskLimits(
            max_position_size_usd=config.max_position_size_usd,
            max_daily_trades=config.max_daily_trades,
            daily_loss_limit_usd=config.daily_loss_limit_usd,
            symbol_allowlist=config.symbol_allowlist,
        ),
        storage=storage,
    )
    approval_manager = ApprovalManager(storage, timeout_seconds=config.approval_timeout_seconds)

    client = TelegramClient(
        config.telegram_session_name, config.telegram_api_id, config.telegram_api_hash
    )

    listener = TradingBotListener(
        client=client,
        source_channel=config.telegram_source_channel,
        control_chat=config.telegram_control_chat,
        signal_parser=signal_parser,
        risk_manager=risk_manager,
        approval_manager=approval_manager,
        broker=broker,
        storage=storage,
    )
    listener.register_handlers()

    client.start(phone=config.telegram_phone_number)
    logger.info("Listening on channel: %s", config.telegram_source_channel)
    client.run_until_disconnected()


if __name__ == "__main__":
    main()
