"""Initial schema with multi-tenancy

Revision ID: 001_initial_schema
Revises:
Create Date: 2024-01-15 10:00:00.000000

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '001_initial_schema'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable required extensions
    op.execute('CREATE EXTENSION IF NOT EXISTS vector')
    op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    op.execute('CREATE EXTENSION IF NOT EXISTS btree_gin')
    op.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp"')

    # Create tenants table
    op.create_table(
        'tenants',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('display_name', sa.String(), nullable=False),
        sa.Column('tier', sa.String(), nullable=False, server_default='free'),
        sa.Column('status', sa.String(), nullable=False, server_default='active'),
        sa.Column('settings', postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default='{}'),
        sa.Column('quotas', postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_tenants_status', 'tenants', ['status'])
    op.create_index('ix_tenants_tier', 'tenants', ['tier'])

    # Create documents table
    op.create_table(
        'documents',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('source', sa.String(), nullable=True),
        sa.Column('uri', sa.String(), nullable=True),
        sa.Column('title', sa.String(), nullable=True),
        sa.Column('mime', sa.String(), nullable=True),
        sa.Column('content_hash', sa.String(length=64), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('acl_principals', postgresql.ARRAY(sa.String()),
                  nullable=False, server_default='{}'),
        sa.Column('parser_used', sa.String(), nullable=True),
        sa.Column('parse_confidence', sa.Float(), nullable=True),
        sa.Column('status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'content_hash', 'version',
                            name='uq_document_tenant_hash_version')
    )
    op.create_index('ix_documents_tenant', 'documents', ['tenant_id'])
    op.create_index('ix_documents_hash', 'documents', ['tenant_id', 'content_hash'])
    op.create_index('ix_documents_status', 'documents', ['tenant_id', 'status'],
                    postgresql_where=sa.text('is_current = true'))
    op.create_index('ix_documents_acl', 'documents', ['acl_principals'], postgresql_using='gin')
    op.create_index('ix_documents_current', 'documents', ['tenant_id', 'is_current'])

    # Create chunks table
    op.create_table(
        'chunks',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('doc_version', sa.Integer(), nullable=False),
        sa.Column('parent_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('chunk_type', sa.String(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('section_path', sa.String(), nullable=True),
        sa.Column('page', sa.Integer(), nullable=True),
        sa.Column('t_start', sa.Float(), nullable=True),
        sa.Column('t_end', sa.Float(), nullable=True),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default='{}'),
        sa.Column('acl_principals', postgresql.ARRAY(sa.String()),
                  nullable=False, server_default='{}'),
        sa.Column('embedding', postgresql.VECTOR(384), nullable=True),
        sa.Column('is_current', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_id'], ['chunks.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_chunks_tenant', 'chunks', ['tenant_id'])
    op.create_index('ix_chunks_document', 'chunks', ['document_id', 'doc_version'],
                    postgresql_where=sa.text('is_current = true'))
    op.create_index('ix_chunks_parent', 'chunks', ['parent_id'],
                    postgresql_where=sa.text('is_current = true'))
    op.create_index('ix_chunks_acl', 'chunks', ['acl_principals'], postgresql_using='gin')
    op.create_index('ix_chunks_embedding', 'chunks', ['embedding'],
                    postgresql_using='hnsw',
                    postgresql_with={'m': 16, 'ef_construction': 64},
                    postgresql_ops={'embedding': 'vector_cosine_ops'})
    op.create_index('ix_chunks_fts', 'chunks', ['text'],
                    postgresql_using='gin', postgresql_ops={'text': 'tsvector_ops'})
    op.create_index('ix_chunks_current', 'chunks', ['tenant_id', 'is_current'])

    # Create index_meta table
    op.create_table(
        'index_meta',
        sa.Column('id', sa.Integer(), nullable=False, server_default='1'),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('embedding_model_id', sa.String(), nullable=False),
        sa.Column('dim', sa.Integer(), nullable=False),
        sa.Column('chunker_version', sa.String(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id')
    )
    op.create_index('ix_index_meta_tenant', 'index_meta', ['tenant_id'], unique=True)

    # Create ingest_jobs table
    op.create_table(
        'ingest_jobs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('stage', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default='{}'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ingest_jobs_status', 'ingest_jobs', ['status'],
                    postgresql_where=sa.text("status IN ('pending', 'running')"))
    op.create_index('ix_ingest_jobs_document', 'ingest_jobs', ['document_id'])
    op.create_index('ix_ingest_jobs_tenant', 'ingest_jobs', ['tenant_id'])

    # Create audit_log table
    op.create_table(
        'audit_log',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('actor_user_id', sa.String(), nullable=False),
        sa.Column('action', sa.String(), nullable=False),
        sa.Column('resource_type', sa.String(), nullable=False),
        sa.Column('resource_id', sa.String(), nullable=True),
        sa.Column('severity', sa.String(), nullable=False, server_default='info'),
        sa.Column('details', postgresql.JSONB(astext_type=sa.Text()),
                  nullable=False, server_default='{}'),
        sa.Column('ip_address', postgresql.INET(), nullable=True),
        sa.Column('user_agent', sa.String(), nullable=True),
        sa.Column('timestamp', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_audit_log_tenant_time', 'audit_log', ['tenant_id', 'timestamp'])
    op.create_index('ix_audit_log_actor_time', 'audit_log', ['actor_user_id', 'timestamp'])
    op.create_index('ix_audit_log_action_time', 'audit_log', ['action', 'timestamp'])
    op.create_index('ix_audit_log_severity', 'audit_log', ['severity'])

    # Create cost_ledger table
    op.create_table(
        'cost_ledger',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('tenant_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('trace_id', sa.String(), nullable=False),
        sa.Column('model_role', sa.String(), nullable=False),
        sa.Column('provider', sa.String(), nullable=False),
        sa.Column('model', sa.String(), nullable=False),
        sa.Column('input_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        sa.Column('estimated_cost_usd', sa.Numeric(10, 6), nullable=False),
        sa.Column('timestamp', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_cost_ledger_tenant_time', 'cost_ledger', ['tenant_id', 'timestamp'])
    op.create_index('ix_cost_ledger_user_time', 'cost_ledger',
                    ['tenant_id', 'user_id', 'timestamp'])
    op.create_index('ix_cost_ledger_trace', 'cost_ledger', ['trace_id'])

    # Create RLS functions
    op.execute("""
        CREATE OR REPLACE FUNCTION set_tenant_context(p_tenant_id TEXT, p_principals TEXT[])
        RETURNS VOID AS $$
        BEGIN
            PERFORM set_config('app.current_tenant', p_tenant_id, false);
            PERFORM set_config('app.current_principals', array_to_string(p_principals, ','), false);
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION check_quota(p_tenant_id TEXT, p_type TEXT,
                                               p_amount INT DEFAULT 1)
        RETURNS BOOLEAN AS $$
        DECLARE
            v_limit INT;
            v_current INT;
        BEGIN
            SELECT quotas->p_type->>'max' INTO v_limit FROM tenants WHERE id = p_tenant_id;
            IF v_limit IS NULL OR v_limit = '-1' THEN
                RETURN TRUE;
            END IF;

            SELECT COUNT(*) INTO v_current FROM documents
            WHERE tenant_id = p_tenant_id AND is_current;

            RETURN (v_current + p_amount) <= v_limit;
        END;
        $$ LANGUAGE plpgsql SECURITY DEFINER;
    """)

    # Enable RLS on all tenant-scoped tables
    op.execute('ALTER TABLE tenants ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE documents ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE chunks ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE index_meta ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE ingest_jobs ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY')
    op.execute('ALTER TABLE cost_ledger ENABLE ROW LEVEL SECURITY')

    # Create RLS policies for tenants
    op.execute("""
        CREATE POLICY tenant_isolation ON tenants
        USING (id = current_setting('app.current_tenant', true));
    """)

    # Create RLS policies for documents
    op.execute("""
        CREATE POLICY doc_tenant_isolation ON documents
        USING (tenant_id = current_setting('app.current_tenant', true));
    """)
    op.execute("""
        CREATE POLICY doc_acl_check ON documents
        USING (
            acl_principals = '{}' OR
            acl_principals && string_to_array(current_setting('app.current_principals', true), ',')
        );
    """)

    # Create RLS policies for chunks
    op.execute("""
        CREATE POLICY chunk_tenant_isolation ON chunks
        USING (tenant_id = current_setting('app.current_tenant', true));
    """)
    op.execute("""
        CREATE POLICY chunk_acl_check ON chunks
        USING (
            acl_principals = '{}' OR
            acl_principals && string_to_array(current_setting('app.current_principals', true), ',')
        );
    """)

    # Create RLS policies for index_meta
    op.execute("""
        CREATE POLICY index_meta_tenant_isolation ON index_meta
        USING (tenant_id = current_setting('app.current_tenant', true));
    """)

    # Create RLS policies for ingest_jobs
    op.execute("""
        CREATE POLICY ingest_jobs_tenant_isolation ON ingest_jobs
        USING (tenant_id = current_setting('app.current_tenant', true));
    """)

    # Create RLS policies for audit_log
    op.execute("""
        CREATE POLICY audit_log_tenant_isolation ON audit_log
        USING (tenant_id = current_setting('app.current_tenant', true));
    """)

    # Create RLS policies for cost_ledger
    op.execute("""
        CREATE POLICY cost_ledger_tenant_isolation ON cost_ledger
        USING (tenant_id = current_setting('app.current_tenant', true));
    """)


def downgrade() -> None:
    # Drop RLS policies
    op.execute('DROP POLICY IF EXISTS cost_ledger_tenant_isolation ON cost_ledger')
    op.execute('DROP POLICY IF EXISTS audit_log_tenant_isolation ON audit_log')
    op.execute('DROP POLICY IF EXISTS ingest_jobs_tenant_isolation ON ingest_jobs')
    op.execute('DROP POLICY IF EXISTS index_meta_tenant_isolation ON index_meta')
    op.execute('DROP POLICY IF EXISTS chunk_acl_check ON chunks')
    op.execute('DROP POLICY IF EXISTS chunk_tenant_isolation ON chunks')
    op.execute('DROP POLICY IF EXISTS doc_acl_check ON documents')
    op.execute('DROP POLICY IF EXISTS doc_tenant_isolation ON documents')
    op.execute('DROP POLICY IF EXISTS tenant_isolation ON tenants')

    # Drop RLS functions
    op.execute('DROP FUNCTION IF EXISTS check_quota(TEXT, TEXT, INT)')
    op.execute('DROP FUNCTION IF EXISTS set_tenant_context(TEXT, TEXT[])')

    # Drop tables in reverse order
    op.drop_table('cost_ledger')
    op.drop_table('audit_log')
    op.drop_table('ingest_jobs')
    op.drop_table('index_meta')
    op.drop_table('chunks')
    op.drop_table('documents')
    op.drop_table('tenants')

    # Drop extensions (optional, might affect other databases)
    # op.execute('DROP EXTENSION IF EXISTS vector')
    # op.execute('DROP EXTENSION IF EXISTS pg_trgm')
    # op.execute('DROP EXTENSION IF EXISTS btree_gin')
    # op.execute('DROP EXTENSION IF EXISTS "uuid-ossp"')
