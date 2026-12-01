"""Unit contracts for the fall_detection persistence models (plan Milestone 2, schema only).

Structure is checked against metadata and PostgreSQL DDL without opening a server
connection. Constraint behaviour (CHECK, cascade) is exercised on an in-memory SQLite
engine, which enforces the same portable expressions; PostgreSQL-only features (the
partial unique index) are asserted through the PostgreSQL DDL.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Index, create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import CheckConstraint, CreateIndex

from digitaltwin.db.base import Base as LegacyBase
from fall_detection.database import Base
from fall_detection.models import (
    FallActivityTransitionRecord,
    FallSessionRecord,
    FallSimulationGroundTruthRecord,
    FallSuspectedFallEventRecord,
    FallTelemetrySampleRecord,
    GroundTruthLabel,
)
from fall_detection.models.evaluation import GroundTruthLabel as EvaluationGroundTruthLabel
from fall_detection.schemas import (
    ActivityState,
    ActivityTransition,
    SessionSource,
    SessionStatus,
    SuspectedFallEvent,
    TelemetrySample,
)

PG = postgresql.dialect()

NEW_TABLES = {
    "fall_session",
    "fall_telemetry_sample",
    "fall_activity_transition",
    "fall_suspected_fall_event",
    "fall_simulation_ground_truth",
}
DETECTOR_TABLES = {
    "fall_telemetry_sample",
    "fall_activity_transition",
    "fall_suspected_fall_event",
}


def table(name: str):
    return Base.metadata.tables[name]


def pg_ddl(element: Index) -> str:
    return str(CreateIndex(element).compile(dialect=PG))


def column_shape(name: str) -> dict[str, tuple[str, bool]]:
    return {
        col.name: (str(col.type.compile(dialect=PG)), col.nullable)
        for col in table(name).columns
    }


def pk_columns(name: str) -> tuple[str, ...]:
    return tuple(col.name for col in table(name).primary_key.columns)


def foreign_keys(name: str) -> dict[str, tuple[str, str, str | None]]:
    return {
        fk.parent.name: (fk.column.table.name, fk.column.name, fk.ondelete)
        for fk in table(name).foreign_keys
    }


def check_texts(name: str) -> dict[str, str]:
    return {
        constraint.name: str(constraint.sqltext)
        for constraint in table(name).constraints
        if isinstance(constraint, CheckConstraint)
    }


def unique_column_sets(name: str) -> set[tuple[str, ...]]:
    found = set()
    for constraint in table(name).constraints:
        if constraint.__class__.__name__ == "UniqueConstraint":
            found.add(tuple(col.name for col in constraint.columns))
    return found


# --- structure -----------------------------------------------------------------------


def test_fall_detection_metadata_is_separate_from_legacy_metadata():
    assert Base.metadata is not LegacyBase.metadata
    assert set(Base.metadata.tables) == NEW_TABLES
    assert not set(LegacyBase.metadata.tables) & NEW_TABLES
    assert Base.metadata.naming_convention == LegacyBase.metadata.naming_convention


def test_session_columns_and_primary_key():
    assert column_shape("fall_session") == {
        "session_id": ("UUID", False),
        "device_id": ("VARCHAR(64)", False),
        "source": ("VARCHAR(16)", False),
        "status": ("VARCHAR(16)", False),
        "started_at": ("TIMESTAMP WITH TIME ZONE", False),
        "ended_at": ("TIMESTAMP WITH TIME ZONE", True),
        "scenario_id": ("VARCHAR(128)", True),
        "created_at": ("TIMESTAMP WITH TIME ZONE", False),
    }
    assert pk_columns("fall_session") == ("session_id",)


def test_session_partial_unique_index_allows_one_running_session_per_device():
    indexes = [ix for ix in table("fall_session").indexes if ix.unique]
    assert len(indexes) == 1
    ddl = pg_ddl(indexes[0])
    assert "UNIQUE INDEX" in ddl
    assert "(device_id)" in ddl
    assert "WHERE status = 'running'" in ddl


def test_session_check_constraints_name_every_allowed_value():
    checks = check_texts("fall_session")
    assert set(checks) == {
        "ck_fall_session_source_valid",
        "ck_fall_session_status_valid",
        "ck_fall_session_source_scenario_consistent",
        "ck_fall_session_status_ended_at_consistent",
        "ck_fall_session_ended_after_started",
    }
    for source in SessionSource:
        assert f"'{source.value}'" in checks["ck_fall_session_source_valid"]
    for status in SessionStatus:
        assert f"'{status.value}'" in checks["ck_fall_session_status_valid"]


def test_sample_columns_composite_primary_key_and_session_index():
    assert column_shape("fall_telemetry_sample") == {
        "device_id": ("VARCHAR(64)", False),
        "session_id": ("UUID", False),
        "boot_id": ("UUID", False),
        "seq": ("BIGINT", False),
        "event_time": ("TIMESTAMP WITH TIME ZONE", False),
        "received_at": ("TIMESTAMP WITH TIME ZONE", False),
        "accel_x": ("FLOAT", False),
        "accel_y": ("FLOAT", False),
        "accel_z": ("FLOAT", False),
        "gyro_x": ("FLOAT", False),
        "gyro_y": ("FLOAT", False),
        "gyro_z": ("FLOAT", False),
        "schema_version": ("INTEGER", False),
    }
    assert pk_columns("fall_telemetry_sample") == ("device_id", "session_id", "boot_id", "seq")
    assert foreign_keys("fall_telemetry_sample")["session_id"] == (
        "fall_session",
        "session_id",
        "CASCADE",
    )
    index_names = {ix.name for ix in table("fall_telemetry_sample").indexes}
    assert "ix_fall_telemetry_sample_session_seq" in index_names
    assert check_texts("fall_telemetry_sample") == {
        "ck_fall_telemetry_sample_seq_nonnegative": "seq >= 0"
    }


def test_activity_transition_structure_and_states():
    assert column_shape("fall_activity_transition") == {
        "session_id": ("UUID", False),
        "window_start_seq": ("BIGINT", False),
        "window_end_seq": ("BIGINT", False),
        "occurred_at": ("TIMESTAMP WITH TIME ZONE", False),
        "state": ("VARCHAR(16)", False),
    }
    assert pk_columns("fall_activity_transition") == (
        "session_id",
        "window_start_seq",
        "window_end_seq",
    )
    assert foreign_keys("fall_activity_transition")["session_id"] == (
        "fall_session",
        "session_id",
        "CASCADE",
    )
    checks = check_texts("fall_activity_transition")
    state_check = checks["ck_fall_activity_transition_state_valid"]
    for state in ActivityState:
        assert f"'{state.value}'" in state_check
    assert set(checks) == {
        "ck_fall_activity_transition_state_valid",
        "ck_fall_activity_transition_window_start_nonnegative",
        "ck_fall_activity_transition_window_end_nonnegative",
        "ck_fall_activity_transition_window_ordered",
    }


def test_suspected_fall_event_structure_and_fixed_type():
    assert column_shape("fall_suspected_fall_event") == {
        "session_id": ("UUID", False),
        "window_start_seq": ("BIGINT", False),
        "window_end_seq": ("BIGINT", False),
        "occurred_at": ("TIMESTAMP WITH TIME ZONE", False),
        "event_type": ("VARCHAR(32)", False),
    }
    assert pk_columns("fall_suspected_fall_event") == (
        "session_id",
        "window_start_seq",
        "window_end_seq",
    )
    assert foreign_keys("fall_suspected_fall_event")["session_id"] == (
        "fall_session",
        "session_id",
        "CASCADE",
    )
    checks = check_texts("fall_suspected_fall_event")
    assert "'suspected_fall'" in checks["ck_fall_suspected_fall_event_event_type_fixed"]


def test_ground_truth_structure_unique_window_and_label_check():
    assert column_shape("fall_simulation_ground_truth") == {
        "id": ("UUID", False),
        "session_id": ("UUID", False),
        "window_start_seq": ("BIGINT", False),
        "window_end_seq": ("BIGINT", False),
        "label": ("VARCHAR(16)", False),
        "scenario_id": ("VARCHAR(128)", False),
    }
    assert pk_columns("fall_simulation_ground_truth") == ("id",)
    assert ("session_id", "window_start_seq", "window_end_seq") in unique_column_sets(
        "fall_simulation_ground_truth"
    )
    assert foreign_keys("fall_simulation_ground_truth")["session_id"] == (
        "fall_session",
        "session_id",
        "CASCADE",
    )
    label_check = check_texts("fall_simulation_ground_truth")[
        "ck_fall_simulation_ground_truth_label_valid"
    ]
    for label in GroundTruthLabel:
        assert f"'{label.value}'" in label_check


# --- isolation -----------------------------------------------------------------------


def test_ground_truth_is_isolated_from_detector_facing_tables():
    for name in DETECTOR_TABLES:
        columns = set(column_shape(name))
        assert "label" not in columns, name
        assert "scenario_id" not in columns, name
        referenced = {fk.column.table.name for fk in table(name).foreign_keys}
        assert "fall_simulation_ground_truth" not in referenced, name


def test_ground_truth_lives_in_its_own_module():
    assert FallSimulationGroundTruthRecord.__module__ == "fall_detection.models.evaluation"
    assert GroundTruthLabel is EvaluationGroundTruthLabel
    records = (
        FallTelemetrySampleRecord,
        FallActivityTransitionRecord,
        FallSuspectedFallEventRecord,
    )
    for record in records:
        assert record.__module__ in {
            "fall_detection.models.sample",
            "fall_detection.models.derived",
        }


def test_detector_contracts_carry_no_ground_truth_fields():
    for contract in (TelemetrySample, ActivityTransition, SuspectedFallEvent):
        assert "label" not in contract.model_fields
        assert "scenario_id" not in contract.model_fields


# --- behaviour on an in-memory engine (portable CHECK and cascade semantics) --------

T0 = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)


@pytest.fixture
def conn():
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        yield connection
    engine.dispose()


def session_row(**overrides):
    row = {
        "session_id": uuid.uuid4(),
        "device_id": "dev-1",
        "source": "real",
        "status": "running",
        "started_at": T0,
        "ended_at": None,
        "scenario_id": None,
        "created_at": T0,
    }
    row.update(overrides)
    return row


def insert_session(conn, **overrides):
    row = session_row(**overrides)
    conn.execute(table("fall_session").insert().values(**row))
    return row["session_id"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"source": "simulated", "scenario_id": "walk-then-fall"},
        {"source": "real", "scenario_id": None},
        {"status": "completed", "ended_at": T0 + timedelta(minutes=5)},
        {"status": "interrupted", "ended_at": T0 + timedelta(minutes=1)},
    ],
)
def test_valid_sessions_are_accepted(conn, overrides):
    insert_session(conn, **overrides)


@pytest.mark.parametrize(
    "overrides",
    [
        {"source": "simulated", "scenario_id": None},
        {"source": "real", "scenario_id": "walk-then-fall"},
        {"source": "bogus"},
        {"status": "paused"},
        {"status": "running", "ended_at": T0 + timedelta(minutes=1)},
        {"status": "completed", "ended_at": None},
        {"status": "interrupted", "ended_at": None},
        {"status": "completed", "ended_at": T0 - timedelta(minutes=1)},
    ],
)
def test_invalid_sessions_are_rejected(conn, overrides):
    with pytest.raises(IntegrityError):
        insert_session(conn, **overrides)


def test_one_running_session_per_device_but_history_is_unbounded(conn):
    insert_session(conn, device_id="dev-1", status="running")
    with pytest.raises(IntegrityError):
        insert_session(conn, device_id="dev-1", status="running")
    insert_session(conn, device_id="dev-1", status="completed", ended_at=T0)
    insert_session(conn, device_id="dev-2", status="running")


def sample_row(session_id, seq=0, **overrides):
    row = {
        "device_id": "dev-1",
        "session_id": session_id,
        "boot_id": uuid.uuid4(),
        "seq": seq,
        "event_time": T0,
        "received_at": T0,
        "accel_x": 0.0,
        "accel_y": 0.0,
        "accel_z": 9.81,
        "gyro_x": 0.0,
        "gyro_y": 0.0,
        "gyro_z": 0.0,
        "schema_version": 1,
    }
    row.update(overrides)
    return row


def test_negative_sample_seq_is_rejected(conn):
    session_id = insert_session(conn)
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_telemetry_sample")
            .insert()
            .values(**sample_row(session_id, seq=-1))
        )


def test_deleting_session_cascades_to_all_owned_rows(conn):
    session_id = insert_session(conn, source="simulated", scenario_id="walk")
    conn.execute(table("fall_telemetry_sample").insert().values(**sample_row(session_id, seq=0)))
    conn.execute(
        table("fall_activity_transition").insert().values(
            session_id=session_id,
            window_start_seq=0,
            window_end_seq=49,
            occurred_at=T0,
            state="walking",
        )
    )
    conn.execute(
        table("fall_suspected_fall_event").insert().values(
            session_id=session_id,
            window_start_seq=0,
            window_end_seq=49,
            occurred_at=T0,
            event_type="suspected_fall",
        )
    )
    conn.execute(
        table("fall_simulation_ground_truth").insert().values(
            id=uuid.uuid4(),
            session_id=session_id,
            window_start_seq=0,
            window_end_seq=49,
            label="fall",
            scenario_id="walk",
        )
    )

    conn.execute(table("fall_session").delete())

    for name in NEW_TABLES - {"fall_session"}:
        remaining = conn.execute(table(name).select()).all()
        assert remaining == [], name


@pytest.mark.parametrize("state", ["stationary", "walking", "running", "unknown"])
def test_activity_states_accept_each_contract_value(conn, state):
    session_id = insert_session(conn)
    conn.execute(
        table("fall_activity_transition").insert().values(
            session_id=session_id,
            window_start_seq=0,
            window_end_seq=49,
            occurred_at=T0,
            state=state,
        )
    )


@pytest.mark.parametrize("state", ["sprinting", "fall", ""])
def test_activity_states_reject_unknown_values(conn, state):
    session_id = insert_session(conn)
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_activity_transition").insert().values(
                session_id=session_id,
                window_start_seq=0,
                window_end_seq=49,
                occurred_at=T0,
                state=state,
            )
        )


def test_window_identity_is_unique_per_session(conn):
    session_id = insert_session(conn)
    window = {
        "session_id": session_id,
        "window_start_seq": 0,
        "window_end_seq": 49,
        "occurred_at": T0,
    }
    conn.execute(
        table("fall_suspected_fall_event")
        .insert()
        .values(event_type="suspected_fall", **window)
    )
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_suspected_fall_event")
            .insert()
            .values(event_type="suspected_fall", **window)
        )


def test_suspected_fall_rejects_other_event_types_and_reversed_windows(conn):
    session_id = insert_session(conn)
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_suspected_fall_event").insert().values(
                session_id=session_id,
                window_start_seq=0,
                window_end_seq=49,
                occurred_at=T0,
                event_type="confirmed_fall",
            )
        )
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_suspected_fall_event").insert().values(
                session_id=session_id,
                window_start_seq=50,
                window_end_seq=10,
                occurred_at=T0,
                event_type="suspected_fall",
            )
        )


@pytest.mark.parametrize("label", ["fall", "non_fall"])
def test_ground_truth_accepts_each_label(conn, label):
    session_id = insert_session(conn, source="simulated", scenario_id="walk")
    conn.execute(
        table("fall_simulation_ground_truth").insert().values(
            id=uuid.uuid4(),
            session_id=session_id,
            window_start_seq=0,
            window_end_seq=49,
            label=label,
            scenario_id="walk",
        )
    )


def test_ground_truth_rejects_unknown_label_and_missing_scenario(conn):
    session_id = insert_session(conn, source="simulated", scenario_id="walk")
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_simulation_ground_truth").insert().values(
                id=uuid.uuid4(),
                session_id=session_id,
                window_start_seq=0,
                window_end_seq=49,
                label="maybe",
                scenario_id="walk",
            )
        )
    with pytest.raises(IntegrityError):
        conn.execute(
            table("fall_simulation_ground_truth").insert().values(
                id=uuid.uuid4(),
                session_id=session_id,
                window_start_seq=0,
                window_end_seq=49,
                label="fall",
                scenario_id=None,
            )
        )


def test_models_are_mapped_to_the_declared_tables():
    mapper_tables = {
        cls.__tablename__
        for cls in (
            FallSessionRecord,
            FallTelemetrySampleRecord,
            FallActivityTransitionRecord,
            FallSuspectedFallEventRecord,
            FallSimulationGroundTruthRecord,
        )
    }
    assert mapper_tables == NEW_TABLES
