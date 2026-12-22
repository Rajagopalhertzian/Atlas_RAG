from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
import yaml


class ModelConfig(BaseSettings):
    provider: str
    model: str
    temperature: float = 0.1
    max_tokens: int = 900


class EmbedderConfig(BaseSettings):
    provider: str
    model: str
    dim: int = 384


class RerankerConfig(BaseSettings):
    provider: str
    model: str
    top_n: int = 6
    candidates: int = 30


class RetrievalConfig(BaseSettings):
    dense_k: int = 40
    keyword_k: int = 40
    rrf_k: int = 60
    min_rerank_score: float = 0.15
    parent_context: bool = True


class ChunkingConfig(BaseSettings):
    child_tokens: int = 300
    child_overlap: int = 40
    parent_max_tokens: int = 1500
    table_as_chunk: bool = True
    contextual_prefix: bool = False


class OrchestratorConfig(BaseSettings):
    mode: Literal["agentic", "deterministic"] = "agentic"
    max_steps: int = 8
    timeout_s: int = 45
    max_tokens_per_request: int = 12000


class RailsConfig(BaseSettings):
    config_file: str = "config/rails.yaml"


class ResilienceConfig(BaseSettings):
    llm_timeout_s: int = 30
    retries: int = 3
    breaker_failure_threshold: int = 5
    breaker_reset_s: int = 30


class LimitsConfig(BaseSettings):
    per_user_rpm: int = 30
    per_user_daily_tokens: int = 200000


class CacheConfig(BaseSettings):
    semantic_enabled: bool = False
    semantic_threshold: float = 0.95
    semantic_public_only: bool = True


class ObservabilityConfig(BaseSettings):
    tracer: Literal["otel", "langsmith", "langfuse", "none"] = "otel"


class MultiTenancyQuota(BaseSettings):
    max_documents: int = 10000
    max_storage_gb: int = 10
    max_chunks: int = 100000
    max_api_calls_per_minute: int = 60
    max_api_calls_per_day: int = 100000


class MultiTenancyTierQuotas(BaseSettings):
    free: MultiTenancyQuota = Field(default_factory=lambda: MultiTenancyQuota(
        max_documents=100,
        max_storage_gb=1,
        max_chunks=5000,
        max_api_calls_per_minute=10,
        max_api_calls_per_day=1000,
    ))
    pro: MultiTenancyQuota = Field(default_factory=lambda: MultiTenancyQuota(
        max_documents=100000,
        max_storage_gb=100,
        max_chunks=1000000,
        max_api_calls_per_minute=300,
        max_api_calls_per_day=500000,
    ))
    enterprise: MultiTenancyQuota = Field(default_factory=lambda: MultiTenancyQuota(
        max_documents=-1,
        max_storage_gb=-1,
        max_chunks=-1,
        max_api_calls_per_minute=1000,
        max_api_calls_per_day=-1,
    ))


class MultiTenancyConfig(BaseSettings):
    enabled: bool = True
    default_tenant: str = "default"
    isolation_mode: Literal["strict", "shared_schema", "shared_db"] = "strict"
    quotas: MultiTenancyTierQuotas = Field(default_factory=MultiTenancyTierQuotas)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ATLAS__",
        env_nested_delimiter="__",
        extra="ignore",
    )

    # Profile
    profile: str = "dev-local"

    # Database
    database_url: str = "postgresql+asyncpg://atlasrag:atlasrag@localhost:5432/atlasrag"
    database_url_sync: str = "postgresql://atlasrag:atlasrag@localhost:5432/atlasrag"

    # Models
    generator: ModelConfig = Field(default_factory=lambda: ModelConfig(provider="groq", model="llama-3.3-70b-versatile"))
    router: ModelConfig = Field(default_factory=lambda: ModelConfig(provider="groq", model="llama-3.1-8b-instant", max_tokens=200))
    judge: ModelConfig = Field(default_factory=lambda: ModelConfig(provider="openai", model="gpt-4o-mini", max_tokens=400))
    guard: ModelConfig = Field(default_factory=lambda: ModelConfig(provider="groq", model="llama-3.1-8b-instant", max_tokens=100))
    vision: ModelConfig = Field(default_factory=lambda: ModelConfig(provider="openai", model="gpt-4o-mini"))
    embedder: EmbedderConfig = Field(default_factory=lambda: EmbedderConfig(provider="local_st", model="sentence-transformers/all-MiniLM-L6-v2", dim=384))
    reranker: RerankerConfig = Field(default_factory=lambda: RerankerConfig(provider="cross_encoder", model="cross-encoder/ms-marco-MiniLM-L-6-v2"))

    # Fallback chains
    fallback_chains: dict[str, list[str]] = Field(default_factory=lambda: {
        "generator": ["groq", "openai", "ollama"],
    })

    # Retrieval
    retrieval: RetrievalConfig = Field(default_factory=RetrievalConfig)

    # Chunking
    chunking: ChunkingConfig = Field(default_factory=ChunkingConfig)

    # Orchestrator
    orchestrator: OrchestratorConfig = Field(default_factory=OrchestratorConfig)

    # Rails
    rails: RailsConfig = Field(default_factory=RailsConfig)

    # Resilience
    resilience: ResilienceConfig = Field(default_factory=ResilienceConfig)

    # Limits
    limits: LimitsConfig = Field(default_factory=LimitsConfig)

    # Cache
    cache: CacheConfig = Field(default_factory=CacheConfig)

    # Observability
    observability: ObservabilityConfig = Field(default_factory=ObservabilityConfig)

    # Multi-tenancy
    multi_tenancy: MultiTenancyConfig = Field(default_factory=MultiTenancyConfig)

    # Auth
    jwt_secret: str = "dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60

    # LocalStack
    localstack_endpoint: str = "http://localhost:4566"
    aws_region: str = "us-east-1"

    @property
    def database_url_async(self) -> str:
        return self.database_url

    @field_validator("database_url", mode="before")
    @classmethod
    def ensure_async_driver(cls, v: str) -> str:
        if v.startswith("postgresql://"):
            return v.replace("postgresql://", "postgresql+asyncpg://", 1)
        return v


def load_yaml_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with open(path) as f:
        return yaml.safe_load(f) or {}


def merge_configs(base: dict, override: dict) -> dict:
    result = base.copy()
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = value
    return result


@lru_cache
def get_settings() -> Settings:
    config_dir = Path(__file__).parent.parent.parent.parent / "config"

    # Load base config
    base_config = load_yaml_config(config_dir / "base.yaml")

    # Load profile-specific config
    profile = base_config.get("profile", "dev-local")
    profile_config = load_yaml_config(config_dir / f"{profile}.yaml")

    # Merge configs
    merged = merge_configs(base_config, profile_config)

    # Create settings with merged config as defaults
    # Environment variables (via BaseSettings) will override these
    return Settings(**merged)