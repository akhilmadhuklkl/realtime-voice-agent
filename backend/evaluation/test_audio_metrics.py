import json
import wave
from pathlib import Path

import pytest

from evaluation.audio_metrics import character_error_rate, normalize_text, word_error_rate


def test_normalization_ignores_case_and_punctuation() -> None:
    assert normalize_text("  Hello, WORLD! ") == "hello world"
    assert word_error_rate("Hello, world!", "hello WORLD") == 0


def test_word_and_character_error_rates_are_reference_normalized() -> None:
    assert word_error_rate("book my appointment", "book appointment") == pytest.approx(1 / 3)
    assert character_error_rate("cat", "cut") == pytest.approx(1 / 3)


def test_empty_reference_is_defined() -> None:
    assert word_error_rate("", "") == 0
    assert word_error_rate("", "spoken words") == 1


def test_audio_dataset_references_valid_16khz_pcm_clips() -> None:
    root = Path(__file__).resolve().parent
    scenarios = json.loads((root / "audio_scenarios.json").read_text(encoding="utf-8"))
    assert len(scenarios) == 5
    for scenario in scenarios:
        audio_path = root / scenario["audio"]
        with wave.open(str(audio_path), "rb") as audio:
            assert audio.getnchannels() == 1
            assert audio.getsampwidth() == 2
            assert audio.getframerate() == 16000
            assert audio.getnframes() > 0
        assert scenario["reference"].strip()
