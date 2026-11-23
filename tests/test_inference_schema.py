import pytest
from pydantic import ValidationError

from digitaltwin.schemas.inference import InferenceResult

VALID = {
    "schema_version": 1,
    "prediction_id": "11111111-2222-3333-4444-555555555555",
    "device_id": "demo-esp32-01",
    "boot_id": "b5ea3cb9-739a-4f02-81cf-92f87a754c1f",
    "window_start_seq": 0,
    "window_end_seq": 99,
    "window_start_utc": "2026-01-15T12:00:00.000Z",
    "window_end_utc": "2026-01-15T12:01:59.000Z",
    "label": False,
    "score": 0.87,
    "model_version": "demo-v1",
    "mode": "demo",
}


def test_valid_inference_round_trips():
    result = InferenceResult.model_validate(VALID)
    assert result.label is False
    assert result.score == 0.87
    assert result.mode == "demo"


def test_real_mode_accepted():
    result = InferenceResult.model_validate({**VALID, "mode": "real", "label": True})
    assert result.mode == "real"


@pytest.mark.parametrize(
    "patch",
    [
        {"schema_version": 2},
        {"mode": "lstm"},  # not a declared mode
        {"window_end_seq": -1},  # < window_start_seq
        {"score": float("inf")},
        {"score": float("nan")},
        {"window_start_utc": "2026-01-15T12:00:00"},  # naive
        {"window_end_utc": "2026-01-15T11:00:00Z"},  # before start
    ],
)
def test_invalid_inference_rejected(patch):
    with pytest.raises(ValidationError):
        InferenceResult.model_validate({**VALID, **patch})
