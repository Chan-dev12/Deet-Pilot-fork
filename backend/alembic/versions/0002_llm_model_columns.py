"""record the local LLM model per compliance run and per extracted field (P11 honest labels)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09

Hand-written. Adds a nullable ``llm_model`` column to ``compliance_runs``, ``extracted_fields``
and ``vendor_extracted_fields``. Existing rows keep NULL (the model that produced them was never
recorded, so no value is invented for them). batch_alter_table keeps SQLite working; on
PostgreSQL it issues plain ALTER TABLE statements.
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None

_TABLES = ('compliance_runs', 'extracted_fields', 'vendor_extracted_fields')


def upgrade() -> None:
    for table in _TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.add_column(sa.Column('llm_model', sa.String(length=128), nullable=True))


def downgrade() -> None:
    for table in reversed(_TABLES):
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.drop_column('llm_model')
