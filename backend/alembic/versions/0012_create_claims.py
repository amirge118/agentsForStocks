"""create claims (testable assumptions behind results, written once and resolved once)

Additive: no stored row changes. On Postgres a row trigger allows one change only, from
`open` to a final status, touching nothing but the resolution columns, and a statement
trigger refuses TRUNCATE (ADR-0001 §1).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Comparing the rows as JSON minus these columns keeps every other one, including any
# added later, unchangeable
_WRITE_ONCE_FUNCTION = """
CREATE FUNCTION claims_write_once() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'TRUNCATE' THEN  -- a statement trigger: there is no OLD row to name
        RAISE EXCEPTION 'claims are written once: TRUNCATE refused';
    END IF;
    IF TG_OP = 'UPDATE'
       AND OLD.status = 'open'
       AND NEW.status IN ('held', 'broken', 'cannot_check')
       AND to_jsonb(NEW) - ARRAY['status', 'status_reason', 'actual_value',
                                 'actual_period', 'actual_source', 'resolved_at']
         = to_jsonb(OLD) - ARRAY['status', 'status_reason', 'actual_value',
                                 'actual_period', 'actual_source', 'resolved_at']
    THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'claims are written once: % of claim % refused', TG_OP, OLD.id;
END;
$$
"""
_WRITE_ONCE_TRIGGER = """
CREATE TRIGGER claims_write_once BEFORE UPDATE OR DELETE ON claims
FOR EACH ROW EXECUTE FUNCTION claims_write_once()
"""
_NO_TRUNCATE_TRIGGER = """
CREATE TRIGGER claims_no_truncate BEFORE TRUNCATE ON claims
FOR EACH STATEMENT EXECUTE FUNCTION claims_write_once()
"""


def upgrade() -> None:
    op.create_table(
        "claims",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("symbol", sa.String(), nullable=False),
        sa.Column("agent", sa.String(), nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("signal", sa.String(), nullable=False),
        sa.Column("claim_type", sa.String(), nullable=False),
        sa.Column("rule_version", sa.Integer(), nullable=False),
        sa.Column("metric", sa.String(), nullable=False),
        sa.Column("direction", sa.String(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("baseline_value", sa.Float(), nullable=True),
        sa.Column("baseline_period", sa.Date(), nullable=True),
        sa.Column("baseline_source", sa.String(), nullable=True),
        sa.Column("due_event", sa.String(), nullable=False),
        sa.Column("due_by", sa.Date(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="open"),
        sa.Column("status_reason", sa.String(), nullable=True),
        sa.Column("actual_value", sa.Float(), nullable=True),
        sa.Column("actual_period", sa.Date(), nullable=True),
        sa.Column("actual_source", sa.String(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "symbol", "agent", "claim_type", "run_date", name="uq_claim_symbol_agent_type_date"
        ),
    )
    if op.get_context().dialect.name == "postgresql":
        op.execute(_WRITE_ONCE_FUNCTION)
        op.execute(_WRITE_ONCE_TRIGGER)
        op.execute(_NO_TRUNCATE_TRIGGER)


def downgrade() -> None:
    op.drop_table("claims")  # the triggers go with their table
    if op.get_context().dialect.name == "postgresql":
        op.execute("DROP FUNCTION claims_write_once()")
