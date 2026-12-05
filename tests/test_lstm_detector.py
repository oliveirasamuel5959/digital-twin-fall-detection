import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import fmean, pstdev
from types import SimpleNamespace
from uuid import UUID

import pytest

from digitaltwin.lstm_detector import MODEL_VERSION, LstmDetector, prepare_window
from digitaltwin.windowing import InferenceWindow

BOOT = UUID("b5ea3cb9-739a-4f02-81cf-92f87a754c1f")
BASE_TIME = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)


def make_window(size: int) -> InferenceWindow:
    rows = tuple(
        SimpleNamespace(
            device_id="sensor-a",
            boot_id=BOOT,
            seq=seq,
            event_time=BASE_TIME + timedelta(milliseconds=20 * seq),
            accel_x=float(seq),
            accel_y=2.0 * seq,
            accel_z=9.81,
            gyro_x=0.1 * seq,
            gyro_y=-0.2 * seq,
            gyro_z=0.3 * seq,
        )
        for seq in range(size)
    )
    return InferenceWindow("sensor-a", BOOT, rows)


class FakeModel:
    def __init__(self, probabilities):
        self.probabilities = probabilities
        self.batches = []

    def __call__(self, batch):
        self.batches.append(batch)
        return [self.probabilities]


def test_prepare_window_rotates_about_z_before_standardizing():
    matrix = [(1.0, 1.0, 1.0, 1.0, 1.0, 1.0), (3.0, 3.0, 3.0, 3.0, 3.0, 3.0)]

    prepared = prepare_window(matrix)

    # x and y are negated, z kept: after z-scoring the first row of x/y is +1, of z is -1.
    assert prepared == [[1.0, 1.0, -1.0, 1.0, 1.0, -1.0], [-1.0, -1.0, 1.0, -1.0, -1.0, 1.0]]


def test_prepare_window_gives_each_feature_zero_mean_unit_variance():
    prepared = prepare_window(make_window(600).to_feature_matrix())

    assert len(prepared) == 600 and all(len(row) == 6 for row in prepared)
    for index in (0, 1, 3, 4, 5):
        column = [row[index] for row in prepared]
        assert fmean(column) == pytest.approx(0.0, abs=1e-9)
        assert pstdev(column) == pytest.approx(1.0)


def test_prepare_window_leaves_constant_features_at_zero():
    prepared = prepare_window(make_window(600).to_feature_matrix())

    assert {row[2] for row in prepared} == {0.0}


def test_fall_probability_above_normal_is_a_fall():
    model = FakeModel([0.8, 0.2])
    detector = LstmDetector(model)

    output = detector.predict(make_window(600))

    assert output.label is True
    assert output.score == pytest.approx(0.8)
    assert output.model_version == MODEL_VERSION
    assert output.mode == "real"
    batch = model.batches[0]
    assert (len(batch), len(batch[0]), len(batch[0][0])) == (1, 600, 6)


def test_normal_probability_above_fall_is_not_a_fall():
    output = LstmDetector(FakeModel([0.3, 0.7])).predict(make_window(600))

    assert output.label is False
    assert output.score == pytest.approx(0.3)


def test_detector_exposes_window_spec_and_rejects_wrong_window_size():
    detector = LstmDetector(FakeModel([0.5, 0.5]), window_size=600, stride=100)

    assert (detector.window_size, detector.stride) == (600, 100)
    with pytest.raises(ValueError, match="600"):
        detector.predict(make_window(100))


MODEL_PATH = Path(
    os.environ.get(
        "DIGITALTWIN_TEST_MODEL_PATH",
        "../fall-anomaly-detection/models/base-w-600/lstm-epoch_19_valloss_0.2680_valacc_0.8901.h5",
    )
)


@pytest.mark.skipif(
    importlib.util.find_spec("tensorflow") is None or not MODEL_PATH.is_file(),
    reason="needs the lstm extra and the base-w-600 model file",
)
def test_real_model_loads_read_only_and_returns_two_class_probabilities():
    from digitaltwin.lstm_detector import load_lstm_detector

    before = (MODEL_PATH.stat().st_mtime_ns, MODEL_PATH.read_bytes())
    detector = load_lstm_detector(MODEL_PATH, window_size=600, stride=100)

    output = detector.predict(make_window(600))

    assert 0.0 <= output.score <= 1.0
    assert (MODEL_PATH.stat().st_mtime_ns, MODEL_PATH.read_bytes()) == before
