"""Модульні тести для перевірки коректності класу TextAnalyzer."""

import unittest

from after_pep8 import TextAnalyzer, TextMetrics


class TestTextAnalyzer(unittest.TestCase):
    """Перевірка основних сценаріїв аналізу тексту."""

    def setUp(self) -> None:
        self.analyzer = TextAnalyzer()

    def test_analyze_with_stop_words(self) -> None:
        sample = "Python це мова програмування. Python зручний для аналізу коду."
        result = self.analyzer.analyze(sample, stop_words=["для"])
        self.assertEqual(
            result,
            TextMetrics(word_count=7, unique_word_count=6, estimated_read_minutes=1),
        )

    def test_analyze_empty_input(self) -> None:
        self.assertEqual(self.analyzer.analyze(""), TextMetrics(0, 0, 0))
        self.assertEqual(self.analyzer.analyze(None), TextMetrics(0, 0, 0))


if __name__ == "__main__":
    unittest.main()
