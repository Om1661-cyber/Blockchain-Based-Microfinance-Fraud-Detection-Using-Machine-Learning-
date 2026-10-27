"""add blockchain outbox and reconciliation
Revision ID: a1b2c3d4e5f6
Revises: 9f5a2b3c4d60
Create Date: 2026-10-27 14:10:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'a1b2c3d4e5f6'
down_revision = '9f5a2b3c4d60'
branch_labels = None
depends_on = None


def upgrade():
    # 1. Update loan_status_enum for PostgreSQL if running on PostgreSQL
    bind = op.get_bind()
    if bind.engine.name == "postgresql":
        for val in ['DISBURSED', 'REPAYING', 'DEFAULTED', 'CLOSED']:
            op.execute(sa.text(f"ALTER TYPE loan_status_enum ADD VALUE IF NOT EXISTS '{val}'"))

    # 2. Add columns to loan_applications
    op.add_column('loan_applications', sa.Column('hash_version', sa.Integer(), server_default='2', nullable=False))
    op.add_column('loan_applications', sa.Column('borrower_consent_signature', sa.String(length=132), nullable=True))
    op.add_column('loan_applications', sa.Column('borrower_wallet_address', sa.String(length=42), nullable=True))

    # 3. Add columns to blockchain_transactions
    op.add_column('blockchain_transactions', sa.Column('hash_version', sa.Integer(), server_default='2', nullable=False))
    op.add_column('blockchain_transactions', sa.Column('status', sa.String(length=30), nullable=True))

    # 4. Create blockchain_outbox table
    op.create_table(
        'blockchain_outbox',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('loan_id', sa.Integer(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('payload', sa.Text(), nullable=False),
        sa.Column('status', sa.Enum('PENDING', 'SUBMITTED', 'CONFIRMED', 'FAILED', name='outbox_status_enum'), server_default='PENDING', nullable=False),
        sa.Column('tx_hash', sa.String(length=66), nullable=True),
        sa.Column('attempts', sa.Integer(), server_default='0', nullable=False),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['loan_id'], ['loan_applications.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_blockchain_outbox_id'), 'blockchain_outbox', ['id'], unique=False)
    op.create_index(op.f('ix_blockchain_outbox_loan_id'), 'blockchain_outbox', ['loan_id'], unique=False)
    op.create_index(op.f('ix_blockchain_outbox_status'), 'blockchain_outbox', ['status'], unique=False)
    op.create_index(op.f('ix_blockchain_outbox_tx_hash'), 'blockchain_outbox', ['tx_hash'], unique=False)

    # 5. Create blockchain_sync_state table
    op.create_table(
        'blockchain_sync_state',
        sa.Column('key', sa.String(length=50), nullable=False),
        sa.Column('last_block', sa.Integer(), server_default='0', nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('key')
    )


def downgrade():
    op.drop_table('blockchain_sync_state')
    op.drop_index(op.f('ix_blockchain_outbox_tx_hash'), table_name='blockchain_outbox')
    op.drop_index(op.f('ix_blockchain_outbox_status'), table_name='blockchain_outbox')
    op.drop_index(op.f('ix_blockchain_outbox_loan_id'), table_name='blockchain_outbox')
    op.drop_index(op.f('ix_blockchain_outbox_id'), table_name='blockchain_outbox')
    op.drop_table('blockchain_outbox')
    op.execute(sa.text("DROP TYPE IF EXISTS outbox_status_enum"))

    op.drop_column('blockchain_transactions', 'status')
    op.drop_column('blockchain_transactions', 'hash_version')

    op.drop_column('loan_applications', 'borrower_wallet_address')
    op.drop_column('loan_applications', 'borrower_consent_signature')
    op.drop_column('loan_applications', 'hash_version')
