from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARDS = ROOT / "grafana" / "dashboards"


def load(name: str) -> dict:
    return json.loads((DASHBOARDS / name).read_text())


def test_context_dashboard_reads_only_the_cygnus_schema() -> None:
    dashboard = load("fiware-context-history.json")
    assert dashboard["uid"] == "fall-detection-fiware-context"
    assert dashboard["uid"] != load("fall-detection.json")["uid"]
    panels = dashboard["panels"]
    assert len(panels) == 5
    queries = [t["rawSql"] for p in panels for t in p["targets"]]
    queries += [v["query"] for v in dashboard["templating"]["list"]]
    for sql in queries:
        assert "falldetection." in sql
        assert "telemetry_sample" not in sql
        assert "FROM prediction" not in sql
    assert {p["datasource"]["uid"] for p in panels} == {"digitaltwin-postgres"}
