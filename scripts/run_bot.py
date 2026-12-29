import logging
import os
import sys
from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# httpx logs every request URL at INFO, including the Telegram bot token embedded in
# https://api.telegram.org/bot<TOKEN>/... — keep those loggers quiet so the token never
# ends up in logs.
for _noisy in ("httpx", "httpcore"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.bot.client import run_bot  # noqa: E402

if __name__ == "__main__":
    run_bot()
