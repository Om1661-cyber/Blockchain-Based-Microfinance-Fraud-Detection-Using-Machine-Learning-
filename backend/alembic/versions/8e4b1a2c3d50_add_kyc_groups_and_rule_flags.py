"""Add borrower KYC profiles, group lending, and rule flags

Revision ID: 8e4b1a2c3d50
Revises: 7d3a9b1c2e40
Create Date: 2026-10-27 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '8e4b1a2c3d50'
down_revision = '7d3a9b1c2e40'
branch_labels = None
depends_on = None


def upgrade():
    # 1. Create groups table
    op.create_table(
        'groups',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('leader_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['leader_id'], ['users.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_groups_id'), 'groups', ['id'], unique=False)
    op.create_index(op.f('ix_groups_name'), 'groups', ['name'], unique=False)
    op.create_index(op.f('ix_groups_leader_id'), 'groups', ['leader_id'], unique=False)

    # 2. Create group_members table
    op.create_table(
        'group_members',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('group_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('joined_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['group_id'], ['groups.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('group_id', 'user_id', name='uq_group_member')
    )
    op.create_index(op.f('ix_group_members_id'), 'group_members', ['id'], unique=False)
    op.create_index(op.f('ix_group_members_group_id'), 'group_members', ['group_id'], unique=False)
    op.create_index(op.f('ix_group_members_user_id'), 'group_members', ['user_id'], unique=False)

    # 3. Create borrower_profiles table
    # Create enum type if not exists
    kyc_status_enum = postgresql.ENUM('PENDING', 'VERIFIED', 'REJECTED', name='kyc_status_enum')
    kyc_status_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        'borrower_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('full_name_encrypted', sa.Text(), nullable=False),
        sa.Column('phone_encrypted', sa.Text(), nullable=False),
        sa.Column('phone_hash', sa.String(length=64), nullable=False),
        sa.Column('national_id_hmac', sa.String(length=64), nullable=False),
        sa.Column('kyc_status', postgresql.ENUM('PENDING', 'VERIFIED', 'REJECTED', name='kyc_status_enum', create_type=False), server_default='PENDING', nullable=False),
        sa.Column('kyc_verified_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('kyc_verified_by', sa.Integer(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['kyc_verified_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('national_id_hmac', name='uq_borrower_national_id_hmac'),
        sa.UniqueConstraint('user_id', name='uq_borrower_user_id')
    )
    op.create_index(op.f('ix_borrower_profiles_id'), 'borrower_profiles', ['id'], unique=False)
    op.create_index(op.f('ix_borrower_profiles_user_id'), 'borrower_profiles', ['user_id'], unique=True)
    op.create_index(op.f('ix_borrower_profiles_national_id_hmac'), 'borrower_profiles', ['national_id_hmac'], unique=True)
    op.create_index(op.f('ix_borrower_profiles_phone_hash'), 'borrower_profiles', ['phone_hash'], unique=False)
    op.create_index(op.f('ix_borrower_profiles_kyc_status'), 'borrower_profiles', ['kyc_status'], unique=False)

    # 4. Add columns to loan_applications
    op.add_column('loan_applications', sa.Column('purpose', sa.String(length=100), server_default='Business Expansion', nullable=False))
    op.add_column('loan_applications', sa.Column('group_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_loan_applications_group_id', 'loan_applications', 'groups', ['group_id'], ['id'], ondelete='SET NULL')
    op.create_index(op.f('ix_loan_applications_group_id'), 'loan_applications', ['group_id'], unique=False)

    # 5. Add columns to fraud_predictions
    op.add_column('fraud_predictions', sa.Column('rule_flags', sa.JSON(), nullable=True))
    op.add_column('fraud_predictions', sa.Column('flagged_for_manual_review', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade():
    op.drop_column('fraud_predictions', 'flagged_for_manual_review')
    op.drop_column('fraud_predictions', 'rule_flags')

    op.drop_constraint('fk_loan_applications_group_id', 'loan_applications', type_='foreignkey')
    op.drop_index(op.f('ix_loan_applications_group_id'), table_name='loan_applications')
    op.drop_column('loan_applications', 'group_id')
    op.drop_column('loan_applications', 'purpose')

    op.drop_index(op.f('ix_borrower_profiles_kyc_status'), table_name='borrower_profiles')
    op.drop_index(op.f('ix_borrower_profiles_phone_hash'), table_name='borrower_profiles')
    op.drop_index(op.f('ix_borrower_profiles_national_id_hmac'), table_name='borrower_profiles')
    op.drop_index(op.f('ix_borrower_profiles_user_id'), table_name='borrower_profiles')
    op.drop_index(op.f('ix_borrower_profiles_id'), table_name='borrower_profiles')
    op.drop_table('borrower_profiles')

    op.drop_index(op.f('ix_group_members_user_id'), table_name='group_members')
    op.drop_index(op.f('ix_group_members_group_id'), table_name='group_members')
    op.drop_index(op.f('ix_group_members_id'), table_name='group_members')
    op.drop_table('group_members')

    op.drop_index(op.f('ix_groups_leader_id'), table_name='groups')
    op.drop_index(op.f('ix_groups_name'), table_name='groups')
    op.drop_index(op.f('ix_groups_id'), table_name='groups')
    op.drop_table('groups')
