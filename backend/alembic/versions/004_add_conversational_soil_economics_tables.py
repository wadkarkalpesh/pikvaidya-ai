"""Add soil_reports, farm_expenses, farmer_feedback, conversation_threads, conversation_messages, and farmer_memories tables

Revision ID: 004_add_conversational_soil_economics_tables
Revises: 003_add_diagnostic_metadata
Create Date: 2026-11-27 12:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '004_add_conversational_soil_economics_tables'
down_revision: Union[str, None] = '003_add_diagnostic_metadata'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. soil_reports
    op.create_table(
        'soil_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('farm_id', sa.Integer(), nullable=True),
        sa.Column('crop_name', sa.String(length=64), nullable=True),
        sa.Column('growth_stage', sa.String(length=64), nullable=True),
        sa.Column('soil_type', sa.String(length=100), nullable=True),
        sa.Column('ph', sa.Float(), nullable=True),
        sa.Column('ec_ds_m', sa.Float(), nullable=True),
        sa.Column('organic_carbon_pct', sa.Float(), nullable=True),
        sa.Column('nitrogen_kg_ha', sa.Float(), nullable=True),
        sa.Column('phosphorus_kg_ha', sa.Float(), nullable=True),
        sa.Column('potassium_kg_ha', sa.Float(), nullable=True),
        sa.Column('zinc_ppm', sa.Float(), nullable=True),
        sa.Column('iron_ppm', sa.Float(), nullable=True),
        sa.Column('boron_ppm', sa.Float(), nullable=True),
        sa.Column('sulphur_ppm', sa.Float(), nullable=True),
        sa.Column('manganese_ppm', sa.Float(), nullable=True),
        sa.Column('copper_ppm', sa.Float(), nullable=True),
        sa.Column('soil_moisture_pct', sa.Float(), nullable=True),
        sa.Column('source_type', sa.String(length=64), server_default='farmer_reported', nullable=False),
        sa.Column('measured_parameters', sa.JSON(), nullable=False),
        sa.Column('raw_report_filename', sa.String(length=255), nullable=True),
        sa.Column('raw_extracted_text', sa.Text(), nullable=True),
        sa.Column('measured_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['farm_id'], ['farms.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_soil_reports_id'), 'soil_reports', ['id'], unique=False)
    op.create_index(op.f('ix_soil_reports_user_id'), 'soil_reports', ['user_id'], unique=False)
    op.create_index(op.f('ix_soil_reports_farm_id'), 'soil_reports', ['farm_id'], unique=False)
    op.create_index(op.f('ix_soil_reports_crop_name'), 'soil_reports', ['crop_name'], unique=False)

    # 2. farm_expenses
    op.create_table(
        'farm_expenses',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('farm_id', sa.Integer(), nullable=True),
        sa.Column('crop_cycle_id', sa.Integer(), nullable=True),
        sa.Column('crop_name', sa.String(length=100), nullable=False),
        sa.Column(
            'category',
            sa.Enum(
                'land_preparation',
                'seeds_planting_materials',
                'fertilizers',
                'crop_protection',
                'irrigation',
                'electricity_fuel',
                'labour',
                'machinery',
                'harvesting',
                'transportation',
                'storage',
                'other_costs',
                name='expense_category_enum',
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column('amount_inr', sa.Float(), nullable=False),
        sa.Column('quantity_note', sa.String(length=255), nullable=True),
        sa.Column('source_type', sa.String(length=50), server_default='farmer_entered', nullable=False),
        sa.Column('incurred_date', sa.Date(), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['crop_cycle_id'], ['crop_cycles.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['farm_id'], ['farms.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_farm_expenses_id'), 'farm_expenses', ['id'], unique=False)
    op.create_index(op.f('ix_farm_expenses_user_id'), 'farm_expenses', ['user_id'], unique=False)
    op.create_index(op.f('ix_farm_expenses_farm_id'), 'farm_expenses', ['farm_id'], unique=False)
    op.create_index(op.f('ix_farm_expenses_crop_cycle_id'), 'farm_expenses', ['crop_cycle_id'], unique=False)
    op.create_index(op.f('ix_farm_expenses_crop_name'), 'farm_expenses', ['crop_name'], unique=False)
    op.create_index(op.f('ix_farm_expenses_category'), 'farm_expenses', ['category'], unique=False)

    # 3. farmer_feedback
    op.create_table(
        'farmer_feedback',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('diagnosis_id', sa.Integer(), nullable=True),
        sa.Column('session_id', sa.String(length=128), nullable=True),
        sa.Column('crop_name', sa.String(length=100), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column(
            'treatment_outcome',
            sa.Enum(
                'improved',
                'no_change',
                'worsened',
                'not_applied',
                name='treatment_outcome_enum',
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column('feedback_text', sa.Text(), nullable=True),
        sa.Column('is_verified_by_expert', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['diagnosis_id'], ['diagnoses.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_farmer_feedback_id'), 'farmer_feedback', ['id'], unique=False)
    op.create_index(op.f('ix_farmer_feedback_user_id'), 'farmer_feedback', ['user_id'], unique=False)
    op.create_index(op.f('ix_farmer_feedback_diagnosis_id'), 'farmer_feedback', ['diagnosis_id'], unique=False)
    op.create_index(op.f('ix_farmer_feedback_session_id'), 'farmer_feedback', ['session_id'], unique=False)
    op.create_index(op.f('ix_farmer_feedback_crop_name'), 'farmer_feedback', ['crop_name'], unique=False)
    op.create_index(op.f('ix_farmer_feedback_is_verified_by_expert'), 'farmer_feedback', ['is_verified_by_expert'], unique=False)

    # 4. conversation_threads
    op.create_table(
        'conversation_threads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.String(length=128), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('client_session_key', sa.String(length=128), nullable=True),
        sa.Column('title', sa.String(length=255), nullable=True),
        sa.Column('language', sa.String(length=10), server_default='en', nullable=False),
        sa.Column('active_crop', sa.String(length=64), nullable=True),
        sa.Column('active_disease', sa.String(length=128), nullable=True),
        sa.Column('active_farm_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['active_farm_id'], ['farms.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_conversation_threads_id'), 'conversation_threads', ['id'], unique=False)
    op.create_index(op.f('ix_conversation_threads_session_id'), 'conversation_threads', ['session_id'], unique=True)
    op.create_index(op.f('ix_conversation_threads_user_id'), 'conversation_threads', ['user_id'], unique=False)
    op.create_index(op.f('ix_conversation_threads_client_session_key'), 'conversation_threads', ['client_session_key'], unique=False)
    op.create_index(op.f('ix_conversation_threads_active_farm_id'), 'conversation_threads', ['active_farm_id'], unique=False)

    # 5. conversation_messages
    op.create_table(
        'conversation_messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('thread_id', sa.Integer(), nullable=False),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('language', sa.String(length=10), server_default='en', nullable=False),
        sa.Column('attachments_json', sa.JSON(), nullable=True),
        sa.Column('tools_json', sa.JSON(), nullable=True),
        sa.Column('sources_json', sa.JSON(), nullable=True),
        sa.Column('structured_data_json', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['thread_id'], ['conversation_threads.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_conversation_messages_id'), 'conversation_messages', ['id'], unique=False)
    op.create_index(op.f('ix_conversation_messages_thread_id'), 'conversation_messages', ['thread_id'], unique=False)

    # 6. farmer_memories
    op.create_table(
        'farmer_memories',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('client_session_key', sa.String(length=128), nullable=True),
        sa.Column('consent_granted', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('farmer_location', sa.String(length=255), nullable=True),
        sa.Column('district', sa.String(length=100), nullable=True),
        sa.Column('farm_size_acres', sa.Float(), nullable=True),
        sa.Column('active_crop', sa.String(length=64), nullable=True),
        sa.Column('crop_variety', sa.String(length=128), nullable=True),
        sa.Column('sowing_date', sa.String(length=64), nullable=True),
        sa.Column('growth_stage', sa.String(length=64), nullable=True),
        sa.Column('soil_type', sa.String(length=100), nullable=True),
        sa.Column('irrigation_system', sa.String(length=100), nullable=True),
        sa.Column('water_availability', sa.String(length=100), nullable=True),
        sa.Column('fertilizer_history', sa.JSON(), nullable=True),
        sa.Column('pesticide_history', sa.JSON(), nullable=True),
        sa.Column('previous_disease_observations', sa.JSON(), nullable=True),
        sa.Column('budget_constraints', sa.String(length=255), nullable=True),
        sa.Column('farming_preferences', sa.Text(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_farmer_memories_id'), 'farmer_memories', ['id'], unique=False)
    op.create_index(op.f('ix_farmer_memories_user_id'), 'farmer_memories', ['user_id'], unique=False)
    op.create_index(op.f('ix_farmer_memories_client_session_key'), 'farmer_memories', ['client_session_key'], unique=False)


def downgrade() -> None:
    # Drop in reverse FK order
    op.drop_index(op.f('ix_farmer_memories_client_session_key'), table_name='farmer_memories')
    op.drop_index(op.f('ix_farmer_memories_user_id'), table_name='farmer_memories')
    op.drop_index(op.f('ix_farmer_memories_id'), table_name='farmer_memories')
    op.drop_table('farmer_memories')

    op.drop_index(op.f('ix_conversation_messages_thread_id'), table_name='conversation_messages')
    op.drop_index(op.f('ix_conversation_messages_id'), table_name='conversation_messages')
    op.drop_table('conversation_messages')

    op.drop_index(op.f('ix_conversation_threads_active_farm_id'), table_name='conversation_threads')
    op.drop_index(op.f('ix_conversation_threads_client_session_key'), table_name='conversation_threads')
    op.drop_index(op.f('ix_conversation_threads_user_id'), table_name='conversation_threads')
    op.drop_index(op.f('ix_conversation_threads_session_id'), table_name='conversation_threads')
    op.drop_index(op.f('ix_conversation_threads_id'), table_name='conversation_threads')
    op.drop_table('conversation_threads')

    op.drop_index(op.f('ix_farmer_feedback_is_verified_by_expert'), table_name='farmer_feedback')
    op.drop_index(op.f('ix_farmer_feedback_crop_name'), table_name='farmer_feedback')
    op.drop_index(op.f('ix_farmer_feedback_session_id'), table_name='farmer_feedback')
    op.drop_index(op.f('ix_farmer_feedback_diagnosis_id'), table_name='farmer_feedback')
    op.drop_index(op.f('ix_farmer_feedback_user_id'), table_name='farmer_feedback')
    op.drop_index(op.f('ix_farmer_feedback_id'), table_name='farmer_feedback')
    op.drop_table('farmer_feedback')

    op.drop_index(op.f('ix_farm_expenses_category'), table_name='farm_expenses')
    op.drop_index(op.f('ix_farm_expenses_crop_name'), table_name='farm_expenses')
    op.drop_index(op.f('ix_farm_expenses_crop_cycle_id'), table_name='farm_expenses')
    op.drop_index(op.f('ix_farm_expenses_farm_id'), table_name='farm_expenses')
    op.drop_index(op.f('ix_farm_expenses_user_id'), table_name='farm_expenses')
    op.drop_index(op.f('ix_farm_expenses_id'), table_name='farm_expenses')
    op.drop_table('farm_expenses')

    op.drop_index(op.f('ix_soil_reports_crop_name'), table_name='soil_reports')
    op.drop_index(op.f('ix_soil_reports_farm_id'), table_name='soil_reports')
    op.drop_index(op.f('ix_soil_reports_user_id'), table_name='soil_reports')
    op.drop_index(op.f('ix_soil_reports_id'), table_name='soil_reports')
    op.drop_table('soil_reports')

