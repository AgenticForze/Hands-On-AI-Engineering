from .base import BrokerClient
from .paper import PaperBroker

__all__ = ["BrokerClient", "PaperBroker"]


def get_broker(name: str, config) -> BrokerClient:
    """Factory: instantiate the configured broker adapter by name."""
    if name == "paper":
        from storage import Storage

        return PaperBroker(Storage(config.database_path))
    if name == "robinhood":
        from .robinhood import RobinhoodBroker

        return RobinhoodBroker(
            username=config.robinhood_username,
            password=config.robinhood_password,
            mfa_secret=config.robinhood_mfa_secret,
        )
    if name == "schwab":
        from .schwab import SchwabBroker

        return SchwabBroker(
            app_key=config.schwab_app_key,
            app_secret=config.schwab_app_secret,
            callback_url=config.schwab_callback_url,
            token_path=config.schwab_token_path,
        )
    raise ValueError(f"Unknown broker: {name}")
