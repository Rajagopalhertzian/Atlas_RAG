"""SQLAlchemy database models for AtlasRAG.

These models define the database schema and are used by Alembic for migrations.
"""

from datetime import datetime
from enum import Enum as PyEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    ARRAY,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import INET, UUID as PG_UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from pgvector.sqlalchemy import Vector


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class DocumentStatus(PyEnum):
    PENDING = "pending"
    PARSED = "parsed"
    INDEXED = "indexed"
    FAILED = "failed"
    QUARANTINED = "quarantined"


class ChunkType(PyEnum):
    CHILD = "child"
    PARENT = "parent"
    TABLE = "table"
    IMAGE_CAPTION = "image_caption"
    TRANSCRIPT = "transcript"


class IngestJobStatus(PyEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TenantTier(PyEnum):
    FREE = "free"
    PRO = "pro"
    ENTERPRISE = "enterprise"


class TenantStatus(PyEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    tier: Mapped[TenantTier] = mapped_column(Enum(TenantTier), default=TenantTier.FREE, nullable=False)
    status: Mapped[TenantStatus] = mapped_column(Enum(TenantStatus), default=TenantStatus.ACTIVE, nullable=False)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    quotas: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    documents: Mapped[list["Document"]] = relationship(back_populates="tenant", lazy="dynamic")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="tenant", lazy="dynamic")
    index_meta: Mapped["IndexMeta | None"] = relationship(back_populates="tenant", uselist=False)
    ingest_jobs: Mapped[list["IngestJob"]] = relationship(back_populates="tenant", lazy="dynamic")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="tenant", lazy="dynamic")
    cost_ledger_entries: Mapped[list["CostLedger"]] = relationship(back_populates="tenant", lazy="dynamic")

    __table_args__ = (
        Index("ix_tenants_status", "status"),
        Index("ix_tenants_tier", "tier"),
    )


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[str] = mapped_column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[str | None] = mapped_column(String, nullable=True)
    uri: Mapped[str | None] = mapped_column(String, nullable=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    mime: Mapped[str | None] = mapped_column(String, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_current: Mapped[bool] = mapped_column(default=True, nullable=False)
    acl_principals: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, nullable=False)
    parser_used: Mapped[str | None] = mapped_column(String, nullable=True)
    parse_confidence: Mapped[float | None] = mapped_column(nullable=True)
    status: Mapped[DocumentStatus] = mapped_column(Enum(DocumentStatus), default=DocumentStatus.PENDING, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="documents")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="document", lazy="dynamic")
    ingest_jobs: Mapped[list["IngestJob"]] = relationship(back_populates="document", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("tenant_id", "content_hash", "version", name="uq_document_tenant_hash_version"),
        Index("ix_documents_tenant", "tenant_id"),
        Index("ix_documents_hash", "tenant_id", "content_hash"),
        Index("ix_documents_status", "tenant_id", "status", postgresql_where=is_current == True),
        Index("ix_documents_acl", "acl_principals", postgresql_using="gin"),
        Index("ix_documents_current", "tenant_id", "is_current"),
    )


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    doc_version: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("chunks.id", ondelete="SET NULL"), nullable=True)
    tenant_id: Mapped[str] = mapped_column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    chunk_type: Mapped[ChunkType] = mapped_column(Enum(ChunkType), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    section_path: Mapped[str | None] = mapped_column(String, nullable=True)
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    t_start: Mapped[float | None] = mapped_column(nullable=True)
    t_end: Mapped[float | None] = mapped_column(nullable=True)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    acl_principals: Mapped[list[str]] = mapped_column(ARRAY(String), default=list, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)
    is_current: Mapped[bool] = mapped_column(default=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="chunks")
    document: Mapped["Document"] = relationship(back_populates="chunks")
    parent: Mapped["Chunk | None"] = relationship(remote_side=[id], backref="children")

    __table_args__ = (
        Index("ix_chunks_tenant", "tenant_id"),
        Index("ix_chunks_document", "document_id", "doc_version", postgresql_where=is_current == True),
        Index("ix_chunks_parent", "parent_id", postgresql_where=is_current == True),
        Index("ix_chunks_acl", "acl_principals", postgresql_using="gin"),
        Index("ix_chunks_embedding", "embedding", postgresql_using="hnsw", postgresql_with={"m": 16, "ef_construction": 64}, postgresql_ops={"embedding": "vector_cosine_ops"}),
        Index("ix_chunks_fts", "text", postgresql_using="gin", postgresql_ops={"text": "tsvector_ops"}),
        Index("ix_chunks_current", "tenant_id", "is_current"),
    )


class IndexMeta(Base):
    __tablename__ = "index_meta"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    tenant_id: Mapped[str] = mapped_column(String, ForeignKey("tenants.id", ondelete="CASCADE"), unique=True, nullable=False)
    embedding_model_id: Mapped[str] = mapped_column(String, nullable=False)
    dim: Mapped[int] = mapped_column(Integer, nullable=False)
    chunker_version: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="index_meta")

    __table_args__ = (
        Index("ix_index_meta_tenant", "tenant_id", unique=True),
    )


class IngestJob(Base):
    __tablename__ = "ingest_jobs"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    stage: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[IngestJobStatus] = mapped_column(Enum(IngestJobStatus), default=IngestJobStatus.PENDING, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="ingest_jobs")
    document: Mapped["Document"] = relationship(back_populates="ingest_jobs")

    __table_args__ = (
        Index("ix_ingest_jobs_status", "status", postgresql_where=status.in_([IngestJobStatus.PENDING, IngestJobStatus.RUNNING])),
        Index("ix_ingest_jobs_document", "document_id"),
        Index("ix_ingest_jobs_tenant", "tenant_id"),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[str] = mapped_column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    actor_user_id: Mapped[str] = mapped_column(String, nullable=False)
    action: Mapped[str] = mapped_column(String, nullable=False)
    resource_type: Mapped[str] = mapped_column(String, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String, nullable=True)
    severity: Mapped[str] = mapped_column(String, default="info", nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(INET, nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="audit_logs")

    __table_args__ = (
        Index("ix_audit_log_tenant_time", "tenant_id", "timestamp"),
        Index("ix_audit_log_actor_time", "actor_user_id", "timestamp"),
        Index("ix_audit_log_action_time", "action", "timestamp"),
        Index("ix_audit_log_severity", "severity"),
    )


class CostLedger(Base):
    __tablename__ = "cost_ledger"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    tenant_id: Mapped[str] = mapped_column(String, ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[str] = mapped_column(String, nullable=False)
    trace_id: Mapped[str] = mapped_column(String, nullable=False)
    model_role: Mapped[str] = mapped_column(String, nullable=False)
    provider: Mapped[str] = mapped_column(String, nullable=False)
    model: Mapped[str] = mapped_column(String, nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="cost_ledger_entries")

    __table_args__ = (
        Index("ix_cost_ledger_tenant_time", "tenant_id", "timestamp"),
        Index("ix_cost_ledger_user_time", "tenant_id", "user_id", "timestamp"),
        Index("ix_cost_ledger_trace", "trace_id"),
    )