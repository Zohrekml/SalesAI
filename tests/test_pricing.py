import sys
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.ai.pricing import model_price_usd_per_mtok, toman_cost  # noqa: E402
from app.ai.usage import estimate_embedding_tokens, meter, record_embedding  # noqa: E402
from app.config import settings  # noqa: E402


class PricingTest(unittest.TestCase):
    def test_primary_model_token_cost(self) -> None:
        with (
            patch.object(settings, "chat_model", "gpt-4o-mini"),
            patch.object(settings, "llm_fallback_model", ""),
            patch.object(settings, "llm_input_price_usd_per_mtok", 0.15),
            patch.object(settings, "llm_output_price_usd_per_mtok", 0.60),
            patch.object(settings, "usd_toman_rate", 300_000.0),
        ):
            self.assertEqual(model_price_usd_per_mtok("gpt-4o-mini"), (0.15, 0.60))
            self.assertEqual(toman_cost("gpt-4o-mini", 1_000_000, 1_000_000), Decimal("225000.00"))
            self.assertEqual(toman_cost("gpt-4o-mini", 1_000, 100), Decimal("63.00"))
            self.assertEqual(toman_cost("gpt-4o-mini", 0, 0), Decimal("0.00"))

    def test_fallback_model_uses_its_own_prices(self) -> None:
        with (
            patch.object(settings, "chat_model", "gpt-4o-mini"),
            patch.object(settings, "llm_fallback_model", "deepseek-v4-flash"),
            patch.object(settings, "llm_fallback_input_price_usd_per_mtok", 0.14),
            patch.object(settings, "llm_fallback_output_price_usd_per_mtok", 0.28),
            patch.object(settings, "usd_toman_rate", 300_000.0),
        ):
            self.assertEqual(
                model_price_usd_per_mtok("deepseek-v4-flash"), (0.14, 0.28)
            )
            # (1M * 0.14 + 1M * 0.28) / 1M * 300,000 = 126,000
            self.assertEqual(
                toman_cost("deepseek-v4-flash", 1_000_000, 1_000_000), Decimal("126000.00")
            )

    def test_embedding_tokens_are_priced(self) -> None:
        with (
            patch.object(settings, "llm_fallback_model", ""),
            patch.object(settings, "embedding_price_usd_per_mtok", 0.02),
            patch.object(settings, "usd_toman_rate", 300_000.0),
        ):
            # 1M embedding tokens at $0.02/M * 300,000 = 6,000 toman.
            self.assertEqual(toman_cost("gpt-4o-mini", 0, 0, 1_000_000), Decimal("6000.00"))


class EmbeddingMeterTest(unittest.TestCase):
    def test_record_embedding_accumulates_inside_meter_only(self) -> None:
        record_embedding("outside a meter")  # must not raise

        with meter() as usage:
            record_embedding("سلام")
            record_embedding("")
        self.assertEqual(usage.embedding_tokens, estimate_embedding_tokens("سلام"))
        self.assertGreaterEqual(usage.embedding_tokens, 1)

    def test_estimate_scales_with_text_length(self) -> None:
        self.assertEqual(estimate_embedding_tokens(""), 0)
        self.assertGreater(
            estimate_embedding_tokens("x" * 300), estimate_embedding_tokens("x" * 30)
        )


class EmbeddingDimensionsTest(unittest.TestCase):
    def _run(self, configured_dimensions: int) -> dict:
        from app.ai import embeddings as embeddings_module

        calls: dict = {}

        class FakeEmbeddings:
            def create(self, **kwargs):
                calls.update(kwargs)
                return SimpleNamespace(data=[SimpleNamespace(embedding=[0.1, 0.2])])

        fake_client = SimpleNamespace(embeddings=FakeEmbeddings())
        with (
            patch.object(embeddings_module, "client", fake_client),
            patch.object(settings, "embedding_dimensions", configured_dimensions),
        ):
            vector = embeddings_module.embed_text("سلام")
        self.assertEqual(vector, [0.1, 0.2])
        return calls

    def test_embed_text_requests_the_configured_vector_width(self) -> None:
        calls = self._run(1536)
        self.assertEqual(calls["dimensions"], 1536)
        self.assertEqual(calls["input"], "سلام")
        self.assertEqual(calls["model"], settings.embedding_model)

    def test_zero_dimensions_omits_the_parameter(self) -> None:
        calls = self._run(0)
        self.assertNotIn("dimensions", calls)


if __name__ == "__main__":
    unittest.main()
