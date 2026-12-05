"""Keras LSTM fall detector (base-w-600) behind the Detector protocol.

Input preparation mirrors the offline ``fall-anomaly-detection/src/app/inference.py``:
rotate acceleration and gyroscope by -pi about z, then standardize. Each window is
standardized on its own (see docs/adr/0001-live-lstm-inference-parity.md).
TensorFlow is imported only by ``load_keras_predict``.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from statistics import fmean, pstdev

from digitaltwin.detectors import DetectorOutput
from digitaltwin.windowing import InferenceWindow

MODEL_VERSION = "lstm-base-w600-e19"
# The model's softmax classes are the sorted labels ["Fall", "Normal"].
FALL_INDEX = 0

Matrix = Sequence[Sequence[float]]
PredictFn = Callable[[list[list[list[float]]]], Sequence[Sequence[float]]]


def prepare_window(matrix: Matrix) -> list[list[float]]:
    """Rotate -pi about z (x -> -x, y -> -y for acc and gyro), then z-score each feature."""
    rotated = [[-ax, -ay, az, -gx, -gy, gz] for ax, ay, az, gx, gy, gz in matrix]
    columns = list(zip(*rotated, strict=True))
    means = [fmean(column) for column in columns]
    stds = [pstdev(column, mu) or 1.0 for column, mu in zip(columns, means, strict=True)]
    return [
        [(value - mean) / std for value, mean, std in zip(row, means, stds, strict=True)]
        for row in rotated
    ]


class LstmDetector:
    def __init__(
        self,
        predict_fn: PredictFn,
        window_size: int = 600,
        stride: int = 100,
        model_version: str = MODEL_VERSION,
    ) -> None:
        self._predict_fn = predict_fn
        self.window_size = window_size
        self.stride = stride
        self.model_version = model_version

    def predict(self, window: InferenceWindow) -> DetectorOutput:
        if len(window.samples) != self.window_size:
            raise ValueError(
                f"LSTM expects windows of {self.window_size} samples, got {len(window.samples)}"
            )
        probabilities = list(self._predict_fn([prepare_window(window.to_feature_matrix())])[0])
        predicted = max(range(len(probabilities)), key=probabilities.__getitem__)
        return DetectorOutput(
            label=predicted == FALL_INDEX,
            score=float(probabilities[FALL_INDEX]),
            model_version=self.model_version,
            mode="real",
        )


def _strip_key(obj: object, key: str) -> None:
    if isinstance(obj, dict):
        obj.pop(key, None)
        for value in obj.values():
            _strip_key(value, key)
    elif isinstance(obj, list):
        for item in obj:
            _strip_key(item, key)


def load_keras_predict(path: Path) -> PredictFn:
    """Load the legacy .h5 model without modifying the file.

    The training repository's ``load_model`` rewrites the file to drop ``quantization_config``
    (rejected by Keras 3). Here a temporary copy is patched instead, so the artifact can be
    mounted read-only.
    """
    import h5py
    import numpy as np
    import tensorflow as tf

    with tempfile.TemporaryDirectory() as tmp:
        patched = Path(tmp) / path.name
        shutil.copyfile(path, patched)
        with h5py.File(patched, "r+") as handle:
            config = json.loads(handle.attrs["model_config"])
            _strip_key(config, "quantization_config")
            handle.attrs["model_config"] = json.dumps(config)
        model = tf.keras.models.load_model(patched, compile=False)

    # Compiled once: calling the model eagerly steps the LSTM through its timesteps in Python,
    # about 2 s per window on CPU instead of about 0.03 s.
    window_size, features = model.input_shape[1:]
    infer = tf.function(
        lambda inputs: model(inputs, training=False),
        input_signature=[tf.TensorSpec([None, window_size, features], tf.float32)],
    )

    def predict(batch: list[list[list[float]]]) -> list[list[float]]:
        return infer(np.asarray(batch, dtype=np.float32)).numpy().tolist()

    return predict


def load_lstm_detector(path: Path, window_size: int, stride: int) -> LstmDetector:
    if not Path(path).is_file():
        raise ValueError(f"LSTM model file not found: {path}")
    return LstmDetector(load_keras_predict(Path(path)), window_size=window_size, stride=stride)
