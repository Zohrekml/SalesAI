import importlib.util
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.bot import client  # noqa: E402
from app.config import settings  # noqa: E402


class BuildApplicationTest(unittest.TestCase):
    def _fake_builder(self):
        calls: list = []

        class FakeBuilder:
            def token(self, value):
                calls.append(("token", value))
                return self

            def post_init(self, callback):
                calls.append(("post_init", callback))
                return self

            def proxy(self, value):
                calls.append(("proxy", value))
                return self

            def build(self):
                return MagicMock()

        return FakeBuilder(), calls

    def test_proxy_is_passed_when_configured(self) -> None:
        builder, calls = self._fake_builder()
        with (
            patch.object(client.Application, "builder", return_value=builder),
            patch.object(settings, "telegram_proxy", "http://127.0.0.1:7890"),
        ):
            client.build_application()

        self.assertIn(("proxy", "http://127.0.0.1:7890"), calls)

    def test_no_proxy_call_when_unset(self) -> None:
        builder, calls = self._fake_builder()
        with (
            patch.object(client.Application, "builder", return_value=builder),
            patch.object(settings, "telegram_proxy", ""),
        ):
            client.build_application()

        self.assertNotIn("proxy", [name for name, _value in calls])


class RunBotTest(unittest.TestCase):
    def test_run_bot_builds_the_application_and_starts_polling(self) -> None:
        fake_app = MagicMock()
        with patch.object(client, "build_application", return_value=fake_app):
            client.run_bot()

        fake_app.run_polling.assert_called_once_with()

    def test_scripts_run_bot_entrypoint_imports_run_bot(self) -> None:
        script = Path(__file__).resolve().parents[1] / "scripts" / "run_bot.py"
        spec = importlib.util.spec_from_file_location("run_bot_entrypoint_test", script)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        # Module name is not "__main__", so importing it must not start polling; it only has
        # to expose the run_bot function it imports from app.bot.client.
        spec.loader.exec_module(module)
        self.assertTrue(callable(getattr(module, "run_bot", None)))


if __name__ == "__main__":
    unittest.main()
