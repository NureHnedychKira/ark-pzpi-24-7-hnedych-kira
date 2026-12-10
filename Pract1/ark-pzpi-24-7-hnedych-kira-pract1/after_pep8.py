"""Модуль підрахунку базових метрик тексту з дотриманням PEP 8, PEP 257 та PEP 484."""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

MIN_WORD_LENGTH = 3
AVERAGE_READING_WPM = 200
WORD_PATTERN = re.compile(r"[A-Za-zА-Яа-яІіЇїЄє]+")


@dataclass(frozen=True)
class TextMetrics:
    """Результат підрахунку базових характеристик тексту."""

    word_count: int
    unique_word_count: int
    estimated_read_minutes: int


class TextAnalyzer:
    """Аналізатор тексту для обчислення кількості слів і часу читання."""

    def analyze(
        self,
        text: str | None,
        stop_words: Iterable[str] | None = None,
        ignore_case: bool = True,
    ) -> TextMetrics:
        """Обчислює базові метрики тексту з урахуванням стоп-слів.

        Args:
            text: Вхідний текст для аналізу.
            stop_words: Колекція слів, які потрібно виключити з підрахунку.
            ignore_case: Чи зводити слова до нижнього регістру.

        Returns:
            Об'єкт TextMetrics із кількістю слів, унікальних слів і хвилин читання.
        """
        if not text:
            return TextMetrics(0, 0, 0)

        excluded = self._normalize_stop_words(stop_words, ignore_case)
        words = self._extract_words(text, excluded, ignore_case)
        total = len(words)
        minutes = math.ceil(total / AVERAGE_READING_WPM) if total else 0

        return TextMetrics(
            word_count=total,
            unique_word_count=len(set(words)),
            estimated_read_minutes=minutes,
        )

    @staticmethod
    def _normalize_stop_words(
        stop_words: Iterable[str] | None,
        ignore_case: bool,
    ) -> set[str]:
        """Перетворює стоп-слова на множину для швидкої перевірки."""
        if stop_words is None:
            return set()
        return {word.lower() if ignore_case else word for word in stop_words}

    @staticmethod
    def _extract_words(
        text: str,
        excluded: set[str],
        ignore_case: bool,
    ) -> list[str]:
        """Виділяє слова достатньої довжини без стоп-слів."""
        raw_words = WORD_PATTERN.findall(text)
        normalized = [word.lower() if ignore_case else word for word in raw_words]
        return [
            word
            for word in normalized
            if len(word) >= MIN_WORD_LENGTH and word not in excluded
        ]
