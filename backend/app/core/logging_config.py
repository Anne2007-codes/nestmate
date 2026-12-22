import logging
import logging.config

from app.core.config import settings


def setup_logging() -> None:
    logging.config.dictConfig({
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"std": {"format": "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"}},
        "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "std"}},
        "root": {"level": settings.LOG_LEVEL.upper(), "handlers": ["console"]},
        "loggers": {"sqlalchemy.engine": {"level": "INFO" if settings.DEBUG else "WARNING"}},
    })
