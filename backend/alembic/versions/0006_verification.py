"""Verification targets, runs, check results and behaviour states.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-01
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

JSON = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def _fk(table: str, column: str, target: str, ondelete: str = "CASCADE"
        ) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], ondelete=ondelete,
                                   name=f"fk_{table}_{column}_{target}")


def upgrade() -> None:
    op.create_table(
        "verification_targets",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("base_url", sa.String(2000), nullable=False),
        sa.Column("label", sa.String(200), nullable=False),
        sa.Column("allow_replay_traffic", sa.Boolean(), nullable=False),
        sa.Column("allow_generated_traffic", sa.Boolean(), nullable=False),
        sa.Column("allow_state_changing_traffic", sa.Boolean(), nullable=False),
        sa.Column("sandbox_headers", JSON, nullable=False),
        sa.Column("reset_path", sa.String(500), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_verification_targets"),
        _fk("verification_targets", "project_id", "projects"),
        sa.UniqueConstraint("project_id", name="uq_verification_targets_project_id"),
    )
    op.create_table(
        "verification_runs",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("project_id", sa.String(36), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("adapter_version_id", sa.String(36), nullable=False),
        sa.Column("reconstruction_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("layers", JSON, nullable=False),
        sa.Column("config", JSON, nullable=False),
        sa.Column("target", JSON, nullable=True),
        sa.Column("evidence_version", sa.Integer(), nullable=False),
        sa.Column("evidence_fingerprint", sa.String(64), nullable=False),
        sa.Column("inventory_size", sa.Integer(), nullable=False),
        sa.Column("inventory_fingerprint", sa.String(64), nullable=False),
        sa.Column("oracle_fingerprint", sa.String(64), nullable=False),
        sa.Column("formula_version", sa.String(16), nullable=False),
        sa.Column("weights", JSON, nullable=False),
        sa.Column("summary", JSON, nullable=True),
        sa.Column("state_changing_traffic", JSON, nullable=True),
        sa.Column("behavioural_compatibility", sa.Float(), nullable=True),
        sa.Column("evidence_coverage", sa.Float(), nullable=True),
        sa.Column("incomplete", sa.Boolean(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_verification_runs"),
        _fk("verification_runs", "project_id", "projects"),
        _fk("verification_runs", "adapter_version_id", "adapter_versions"),
        _fk("verification_runs", "reconstruction_id", "reconstructions"),
        sa.UniqueConstraint("project_id", "sequence", name="uq_verification_runs_project_id"),
        sa.CheckConstraint("status IN ('queued', 'running', 'completed', 'errored')",
                           name="ck_verification_runs_status"),
    )
    op.create_table(
        "test_results",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("behaviour_id", sa.String(36), nullable=False),
        sa.Column("behaviour_key", sa.String(700), nullable=False),
        sa.Column("endpoint_id", sa.String(36), nullable=True),
        sa.Column("group_key", sa.String(700), nullable=False),
        sa.Column("layer", sa.String(16), nullable=False),
        sa.Column("category", sa.String(16), nullable=False),
        sa.Column("traffic_source", sa.String(16), nullable=True),
        sa.Column("effect", sa.String(16), nullable=True),
        sa.Column("name", sa.String(700), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("oracle", sa.String(32), nullable=False),
        sa.Column("evidence_overlap", sa.Boolean(), nullable=False),
        sa.Column("ignored_fields", sa.Integer(), nullable=False),
        sa.Column("detail", JSON, nullable=False),
        sa.Column("evidence_refs", JSON, nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_test_results"),
        _fk("test_results", "run_id", "verification_runs"),
        _fk("test_results", "behaviour_id", "behaviours"),
        sa.CheckConstraint(
            "outcome IN ('passed', 'failed', 'unresolved', 'skipped', 'error')",
            name="ck_test_results_outcome"),
        sa.CheckConstraint(
            "category IN ('replay_offline', 'contract', 'property', 'integration')",
            name="ck_test_results_category"),
    )
    op.create_index("ix_test_results_run_id_outcome", "test_results", ["run_id", "outcome"])
    op.create_table(
        "verification_behaviour_states",
        sa.Column("run_id", sa.String(36), nullable=False),
        sa.Column("behaviour_id", sa.String(36), nullable=False),
        sa.Column("behaviour_key", sa.String(700), nullable=False),
        sa.Column("group_key", sa.String(700), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("partial", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("checks_planned_executable", sa.Integer(), nullable=False),
        sa.Column("checks_executed", sa.Integer(), nullable=False),
        sa.Column("checks_unresolved", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("run_id", "behaviour_id",
                                name="pk_verification_behaviour_states"),
        _fk("verification_behaviour_states", "run_id", "verification_runs"),
        _fk("verification_behaviour_states", "behaviour_id", "behaviours"),
        sa.CheckConstraint(
            "state IN ('verified', 'failed', 'not_executed', 'unresolved', 'not_assessed')",
            name="ck_verification_behaviour_states_state"),
    )


def downgrade() -> None:
    op.drop_table("verification_behaviour_states")
    op.drop_index("ix_test_results_run_id_outcome", table_name="test_results")
    op.drop_table("test_results")
    op.drop_table("verification_runs")
    op.drop_table("verification_targets")
