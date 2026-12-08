"""One bench folder plus the database becomes the report, with no manual steps (spec/09 I4)."""

import csv
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from digitaltwin.metrics.report import build_report
from digitaltwin.repositories.inference_repository import InferenceRepository
from digitaltwin.repositories.sample_repository import SampleRepository
from digitaltwin.schemas.inference import InferenceResult
from digitaltwin.schemas.telemetry import AxisVector, TelemetrySample


async def test_report_writes_summary_csv_and_plots(session_factory, tmp_path):
    boot = uuid4()
    start = datetime.now(UTC) - timedelta(seconds=20)
    samples = SampleRepository(session_factory)
    predictions = InferenceRepository(session_factory)
    zero = AxisVector(x=0, y=0, z=0)
    for seq in range(100):
        await samples.insert(
            TelemetrySample(
                schema_version=1,
                device_id="d",
                boot_id=boot,
                seq=seq,
                ts_utc=start + timedelta(seconds=seq / 25),
                accel=zero,
                gyro=zero,
            )
        )
    for first in (0, 50):
        result = InferenceResult(
            schema_version=1,
            prediction_id=uuid4(),
            device_id="d",
            boot_id=boot,
            window_start_seq=first,
            window_end_seq=first + 49,
            window_start_utc=start + timedelta(seconds=first / 25),
            window_end_utc=start + timedelta(seconds=(first + 49) / 25),
            label=False,
            score=0.1,
            model_version="m",
            mode="demo",
        )
        await predictions.save_prediction(result, "fall/v1/devices/d/inference", 12.5)

    bench = tmp_path / "2026-01-01-s1-r1"
    bench.mkdir()
    (bench / "commit.txt").write_text("abc1234\n")
    now = datetime.now(UTC).timestamp()
    (bench / "probe.jsonl").write_text(
        "".join(
            json.dumps(
                {
                    "kind": "mqtt",
                    "recv_ns": int(t * 1e9),
                    "topic": "fall/v1/devices/d/telemetry",
                    "bytes": 200,
                    "device_id": "d",
                    "seq": i,
                    "prediction_id": None,
                    "payload": "{}",
                }
            )
            + "\n"
            for i, t in enumerate((start.timestamp(), now))
        )
    )
    out = tmp_path / "report"

    url = session_factory.kw["bind"].url.render_as_string(hide_password=False)

    await build_report([bench], out, url, orion_url=None)

    summary = (out / "summary.md").read_text()
    assert "Resultados medidos" in summary
    assert "abc1234" in summary
    with (out / "metrics.csv").open() as handle:
        rows = {row["name"]: row for row in csv.DictReader(handle)}
    assert float(rows["Achieved sample rate"]["value"]) == 25.0
    assert rows["Achieved sample rate"]["result"] == "pass"
    # The first prediction is the model's warm-up and is not counted.
    assert rows["Inference time"]["n"] == "1"
    for plot in ("P1-rate", "P2-intervals", "P3-bytes", "P5-latency-ecdf", "P7-inference"):
        assert (out / f"{plot}.png").stat().st_size > 1000
