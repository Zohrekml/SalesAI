import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import setup_test_env  # noqa: E402

setup_test_env()

from app.orchestrator.intents import extract_category_filter, extract_price_filter  # noqa: E402


class ExtractPriceFilterTest(unittest.TestCase):
    def assert_price(self, text: str, expected: int | None) -> None:
        self.assertEqual(extract_price_filter(text), expected, text)

    def test_persian_digits_with_magnitude(self) -> None:
        self.assert_price("زیر ۲ میلیون", 2_000_000)

    def test_thousands_with_currency_word(self) -> None:
        self.assert_price("حداکثر ۵۰۰ هزار تومان", 500_000)

    def test_model_number_is_ignored(self) -> None:
        self.assert_price("مدل ۵ زیر ۲ میلیون", 2_000_000)

    def test_size_is_not_a_price(self) -> None:
        self.assert_price("سایز ۴۲", None)

    def test_decimal_with_persian_separator(self) -> None:
        self.assert_price("بودجه ۱٫۵ میلیون", 1_500_000)

    def test_word_number(self) -> None:
        self.assert_price("دو میلیون", 2_000_000)

    def test_bare_number_with_currency_word(self) -> None:
        self.assert_price("قیمتش ۲۵۰۰۰۰۰ تومنه", 2_500_000)

    def test_small_bare_number_treated_as_thousands(self) -> None:
        self.assert_price("زیر ۵۰۰", 500_000)

    def test_range_keeps_upper_bound(self) -> None:
        self.assert_price("بین ۱ تا ۳ میلیون", 3_000_000)

    def test_no_number(self) -> None:
        self.assert_price("سلام، چه خبر؟", None)

    def test_thousands_separator(self) -> None:
        self.assert_price("قیمت ۲,۵۰۰,۰۰۰ تومان", 2_500_000)

    def test_per_meter_price_is_kept(self) -> None:
        self.assert_price("قیمت هر متر ۵۰۰ هزار", 500_000)
        self.assert_price("هر متر ۵۰۰ هزار تومان", 500_000)

    def test_currency_word_glued_to_digits(self) -> None:
        self.assert_price("۳۰۰تومان", 300_000)
        self.assert_price("۱۵۰۰تومان", 1500)

    def test_size_range_is_not_a_price(self) -> None:
        self.assert_price("سایز ۴۲ تا ۴۴", None)
        self.assert_price("سایز ۴۲ تا ۴۴ قیمت ۵۰۰ هزار", 500_000)

    def test_category_matches_despite_zwnj_or_spacing(self) -> None:
        self.assertEqual(
            extract_category_filter("یه لپ تاپ سبک می‌خوام", ["لپ‌تاپ", "موبایل"]), "لپ‌تاپ"
        )
        self.assertEqual(
            extract_category_filter("لپ‌تاپ گیمینگ", ["لپ تاپ", "موبایل"]), "لپ تاپ"
        )
        self.assertIsNone(extract_category_filter("چی دارید؟", ["لپ‌تاپ", "موبایل"]))


if __name__ == "__main__":
    unittest.main()
