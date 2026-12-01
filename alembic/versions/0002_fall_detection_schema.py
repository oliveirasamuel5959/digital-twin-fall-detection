"""Add the fall_detection prototype schema.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-25
"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fall_session",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scenario_id", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source IN ('simulated', 'real')", name="ck_fall_session_source_valid"
        ),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'interrupted')",
            name="ck_fall_session_status_valid",
        ),
        sa.CheckConstraint(
            "(source = 'simulated' AND scenario_id IS NOT NULL) "
            "OR (source = 'real' AND scenario_id IS NULL)",
            name="ck_fall_session_source_scenario_consistent",
        ),
        sa.CheckConstraint(
            "(status = 'running' AND ended_at IS NULL) "
            "OR (status IN ('completed', 'interrupted') AND ended_at IS NOT NULL)",
            name="ck_fall_session_status_ended_at_consistent",
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_fall_session_ended_after_started",
        ),
        sa.PrimaryKeyConstraint("session_id", name="pk_fall_session"),
    )
    op.create_index(
        "uq_fall_session_running_device",
        "fall_session",
        ["device_id"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )

    op.create_table(
        "fall_telemetry_sample",
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("boot_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accel_x", sa.Float(), nullable=False),
        sa.Column("accel_y", sa.Float(), nullable=False),
        sa.Column("accel_z", sa.Float(), nullable=False),
        sa.Column("gyro_x", sa.Float(), nullable=False),
        sa.Column("gyro_y", sa.Float(), nullable=False),
        sa.Column("gyro_z", sa.Float(), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.CheckConstraint("seq >= 0", name="ck_fall_telemetry_sample_seq_nonnegative"),
        sa.ForeignKeyConstraint(
            ["session_id"], ["fall_session.session_id"],
            name="fk_fall_telemetry_sample_session_id_fall_session",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "device_id", "session_id", "boot_id", "seq",
            name="pk_fall_telemetry_sample",
        ),
    )
    op.create_index(
        "ix_fall_telemetry_sample_session_seq",
        "fall_telemetry_sample",
        ["session_id", "seq"],
    )

    op.create_table(
        "fall_activity_transition",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("window_start_seq", sa.BigInteger(), nullable=False),
        sa.Column("window_end_seq", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.CheckConstraint(
            "state IN ('stationary', 'walking', 'running', 'unknown')",
            name="ck_fall_activity_transition_state_valid",
        ),
        sa.CheckConstraint(
            "window_start_seq >= 0",
            name="ck_fall_activity_transition_window_start_nonnegative",
        ),
        sa.CheckConstraint(
            "window_end_seq >= 0",
            name="ck_fall_activity_transition_window_end_nonnegative",
        ),
        sa.CheckConstraint(
            "window_end_seq >= window_start_seq",
            name="ck_fall_activity_transition_window_ordered",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["fall_session.session_id"],
            name="fk_fall_activity_transition_session_id_fall_session",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "session_id", "window_start_seq", "window_end_seq",
            name="pk_fall_activity_transition",
        ),
    )

    op.create_table(
        "fall_suspected_fall_event",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("window_start_seq", sa.BigInteger(), nullable=False),
        sa.Column("window_end_seq", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.CheckConstraint(
            "event_type = 'suspected_fall'",
            name="ck_fall_suspected_fall_event_event_type_fixed",
        ),
        sa.CheckConstraint(
            "window_start_seq >= 0",
            name="ck_fall_suspected_fall_event_window_start_nonnegative",
        ),
        sa.CheckConstraint(
            "window_end_seq >= 0",
            name="ck_fall_suspected_fall_event_window_end_nonnegative",
        ),
        sa.CheckConstraint(
            "window_end_seq >= window_start_seq",
            name="ck_fall_suspected_fall_event_window_ordered",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["fall_session.session_id"],
            name="fk_fall_suspected_fall_event_session_id_fall_session",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "session_id", "window_start_seq", "window_end_seq",
            name="pk_fall_suspected_fall_event",
        ),
    )

    op.create_table(
        "fall_simulation_ground_truth",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("window_start_seq", sa.BigInteger(), nullable=False),
        sa.Column("window_end_seq", sa.BigInteger(), nullable=False),
        sa.Column("label", sa.String(length=16), nullable=False),
        sa.Column("scenario_id", sa.String(length=128), nullable=False),
        sa.CheckConstraint(
            "label IN ('fall', 'non_fall')",
            name="ck_fall_simulation_ground_truth_label_valid",
        ),
        sa.CheckConstraint(
            "window_start_seq >= 0",
            name="ck_fall_simulation_ground_truth_window_start_nonnegative",
        ),
        sa.CheckConstraint(
            "window_end_seq >= 0",
            name="ck_fall_simulation_ground_truth_window_end_nonnegative",
        ),
        sa.CheckConstraint(
            "window_end_seq >= window_start_seq",
            name="ck_fall_simulation_ground_truth_window_ordered",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["fall_session.session_id"],
            name="fk_fall_simulation_ground_truth_session_id_fall_session",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_fall_simulation_ground_truth"),
        sa.UniqueConstraint(
            "session_id", "window_start_seq", "window_end_seq",
            name="uq_fall_simulation_ground_truth_window",
        ),
    )


def downgrade() -> None:
    op.drop_table("fall_simulation_ground_truth")
    op.drop_table("fall_suspected_fall_event")
    op.drop_table("fall_activity_transition")
    op.drop_index(
        "ix_fall_telemetry_sample_session_seq", table_name="fall_telemetry_sample"
    )
    op.drop_table("fall_telemetry_sample")
    op.drop_index(
        "uq_fall_session_running_device", table_name="fall_session"
    )
    op.drop_table("fall_session")
