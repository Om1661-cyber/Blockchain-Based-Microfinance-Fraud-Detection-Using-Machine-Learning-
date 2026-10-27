"""add model governance and anomaly columns

Revision ID: 9f5a2b3c4d60
Revises: 8e4b1a2c3d50
Create Date: 2026-10-27 12:40:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9f5a2b3c4d60'
down_revision = '8e4b1a2c3d50'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('fraud_predictions', sa.Column('credit_risk_score', sa.Float(), nullable=True))
    op.add_column('fraud_predictions', sa.Column('anomaly_score', sa.Float(), nullable=True))
    op.add_column('fraud_predictions', sa.Column('model_hash', sa.String(length=66), nullable=True))


def downgrade():
    op.drop_column('fraud_predictions', 'model_hash')
    op.drop_column('fraud_predictions', 'anomaly_score')
    op.drop_column('fraud_predictions', 'credit_risk_score')
