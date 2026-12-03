"""Initial AEGISNET database schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-01 00:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "failure_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("failure_type", sa.String(length=32), nullable=False),
        sa.Column("targets_json", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("injected_step", sa.Integer(), nullable=False),
        sa.Column("resolved_step", sa.Integer(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_failure_events_event_id", "failure_events", ["event_id"], unique=True)
    op.create_index(
        "ix_failure_events_failure_type", "failure_events", ["failure_type"], unique=False
    )

    op.create_table(
        "recovery_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("metric_used", sa.String(length=32), nullable=False),
        sa.Column("recovery_time_ms", sa.Float(), nullable=False),
        sa.Column("pre_availability_pct", sa.Float(), nullable=False),
        sa.Column("post_availability_pct", sa.Float(), nullable=False),
        sa.Column("validation_passed", sa.Boolean(), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recovery_events_event_id", "recovery_events", ["event_id"], unique=True)
    op.create_index("ix_recovery_events_status", "recovery_events", ["status"], unique=False)

    op.create_table(
        "experiment_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("scenario_id", sa.String(length=64), nullable=False),
        sa.Column("scenario_name", sa.String(length=128), nullable=False),
        sa.Column("topology_preset", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("summary_json", sa.Text(), nullable=False),
        sa.Column("result_path", sa.String(length=256), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_experiment_runs_scenario_id", "experiment_runs", ["scenario_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_experiment_runs_scenario_id", table_name="experiment_runs")
    op.drop_table("experiment_runs")
    op.drop_index("ix_recovery_events_status", table_name="recovery_events")
    op.drop_index("ix_recovery_events_event_id", table_name="recovery_events")
    op.drop_table("recovery_events")
    op.drop_index("ix_failure_events_failure_type", table_name="failure_events")
    op.drop_index("ix_failure_events_event_id", table_name="failure_events")
    op.drop_table("failure_events")
