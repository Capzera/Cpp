"""Bounded local diagnostics containing only filtered game state and events."""
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from collections import deque

LOG_DIR = Path(r"D:\CapJongData\logs")


def configure():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("capjong")
    if not logger.handlers:
        handler = RotatingFileHandler(LOG_DIR / "assistant.log", maxBytes=2_000_000,
                                      backupCount=4, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


class Diagnostics:
    def __init__(self):
        self.logger = configure()
        self.events = deque(maxlen=80)
        self.last_error = ""

    def observe(self, pipe):
        msg = pipe.last_message
        if msg and msg.action_name:
            self.events.append({"name": msg.action_name, "data": msg.action_payload})
        error = pipe.last_error or pipe.builder.last_error
        if error and error != self.last_error:
            self.logger.error("pipeline %s", json.dumps({"error": error,
                "status": pipe.status(), "recent_visible_actions": list(self.events)},
                ensure_ascii=False, default=str))
        self.last_error = error

    def reset(self, reason):
        self.logger.info("session reset: %s", reason)
        self.events.clear()
        self.last_error = ""
