from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

import pytest

from digitaltwin.config import Settings
from digitaltwin.detectors import build_detector
from digitaltwin.windowing import InferenceWindow

BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")


def make_window(gyro_value: float) -> InferenceWindow:
    rows = tuple(
        SimpleNamespace(
            device_id="sensor-a",
            boot_id=BOOT,
            seq=seq,
            event_time=datetime(2026, 1, 15, 12, 0, seq, tzinfo=UTC),
            accel_x=0.0,
            accel_y=0.0,
            accel_z=9.81,
            gyro_x=gyro_value,
            gyro_y=gyro_value,
            gyro_z=gyro_value,
        )
        for seq in range(2)
    )
    return InferenceWindow("sensor-a", BOOT, rows)


def test_demo_detector_is_deterministic_and_identifies_test_output():
    detector = build_detector("demo")
    calm = make_window(0.0)

    first = detector.predict(calm)
    second = detector.predict(calm)

    assert first == second
    assert first.label is False
    assert first.score == 0.0
    assert first.model_version == "demo-v1"
    assert first.mode == "demo"


def test_demo_detector_output_depends_on_window_features():
    detector = build_detector("demo")

    calm = detector.predict(make_window(0.0))
    active = detector.predict(make_window(1.0))

    assert calm.label is False
    assert active.label is True
    assert 0.0 <= active.score <= 1.0


def test_real_mode_fails_clearly_instead_of_falling_back_to_demo():
    with pytest.raises(ValueError, match="DIGITALTWIN_MODEL_PATH"):
        build_detector("real", Settings(_env_file=None, model_path=None))


def test_real_mode_rejects_a_missing_model_file(tmp_path):
    settings = Settings(_env_file=None, model_path=tmp_path / "missing.h5")
    with pytest.raises(ValueError, match="not found"):
        build_detector("real", settings)


def test_demo_detector_windows_do_not_overlap():
    detector = build_detector("demo", Settings(_env_file=None, window_size=50))

    assert (detector.window_size, detector.stride) == (50, 50)
