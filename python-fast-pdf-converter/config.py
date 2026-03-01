import logging 
import sys
from logging.config import dictConfig

def setup_logging():
    dictConfig(
        {
            "version":1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "format": "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
                },
                "detailed":{
                    "format": "%(asctime)s | %(levelname)s | %(name)s | %(filename)s:%(lineno)d | %(message)s",
                },
            },
            "handlers":{
                "console": {
                    "class": "logging.StreamHandler",
                    "stream": sys.stdout,
                    "formatter": "default",
                },
            },
            "root":{
                "level":"INFO",
                "handlers": ["console"],
            },
        }
    )