import os
import sys
from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.bot.client import run_bot  # noqa: E402

if __name__ == "__main__":
    run_bot()
