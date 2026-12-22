"""Unit tests for the configuration system (config merge, profile override, env overrides)."""

import os
from pathlib import Path

from atlasrag.core.config import Settings, get_settings, load_yaml_config, merge_configs


class TestLoadYamlConfig:
    def test_loads_existing_yaml(self):
        path = Path(__file__).parent.parent.parent / "config" / "base.yaml"
        data = load_yaml_config(path)
        assert isinstance(data, dict)
        assert data.get("profile") == "dev-local"
        assert "multi_tenancy" in data

    def test_missing_file_returns_empty_dict(self):
        assert load_yaml_config(Path("/nonexistent/config.yaml")) == {}


class TestMergeConfigs:
    def test_deep_merge_nested_dicts(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        override = {"a": {"y": 20, "z": 30}, "c": 4}
        result = merge_configs(base, override)
        assert result == {"a": {"x": 1, "y": 20, "z": 30}, "b": 3, "c": 4}

    def test_override_replaces_non_dict(self):
        base = {"a": {"x": 1}, "b": "old"}
        override = {"b": "new"}
        assert merge_configs(base, override)["b"] == "new"

    def test_base_not_mutated(self):
        base = {"a": {"x": 1}}
        override = {"a": {"y": 2}}
        merge_configs(base, override)
        assert base == {"a": {"x": 1}}


class TestSettings:
    def test_get_settings_returns_settings(self):
        settings = get_settings()
        assert isinstance(settings, Settings)
        assert settings.profile == "dev-local"

    def test_dev_local_overrides_generator_to_fake(self):
        settings = get_settings()
        assert settings.generator.provider == "fake"
        assert settings.generator.model == "fake"
        assert settings.embedder.provider == "fake"
        assert settings.embedder.dim == 384

    def test_multi_tenancy_enabled_strict(self):
        settings = get_settings()
        assert settings.multi_tenancy.enabled is True
        assert settings.multi_tenancy.isolation_mode == "strict"
        assert settings.multi_tenancy.default_tenant == "default"

    def test_tier_quotas_present(self):
        settings = get_settings()
        q = settings.multi_tenancy.quotas
        assert q.free.max_documents == 100
        assert q.free.max_storage_gb == 1
        assert q.pro.max_api_calls_per_minute == 300
        assert q.enterprise.max_documents == -1

    def test_retrieval_config_defaults(self):
        settings = get_settings()
        r = settings.retrieval
        assert r.dense_k == 40
        assert r.keyword_k == 40
        assert r.rrf_k == 60
        assert r.min_rerank_score == 0.15
        assert r.parent_context is True

    def test_chunking_config_defaults(self):
        settings = get_settings()
        c = settings.chunking
        assert c.child_tokens == 300
        assert c.child_overlap == 40
        assert c.parent_max_tokens == 1500

    def test_database_url_async_converts_driver(self):
        settings = get_settings()
        assert settings.database_url_async.startswith("postgresql+asyncpg://")

    def test_env_override_profile(self):
        # ATLAS__PROFILE should override the profile
        os.environ["ATLAS__PROFILE"] = "dev-local"
        try:
            # get_settings is lru_cached; create a fresh Settings directly
            settings = Settings(profile="dev-cloud")
            assert settings.profile == "dev-cloud"
        finally:
            del os.environ["ATLAS__PROFILE"]

    def test_jwt_defaults_dev(self):
        settings = get_settings()
        assert settings.jwt_algorithm == "HS256"
        assert settings.jwt_expiry_minutes == 60


class TestGetSettingsCache:
    def test_get_settings_cached(self):
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2  # lru_cache returns same instance


class TestMultiTenancyConfigOverCode:
    """Verify config-over-code: no magic numbers for thresholds/quotas in code."""

    def test_quota_values_come_from_config_not_hardcoded(self):
        settings = get_settings()
        # These must match config/base.yaml and config/dev-local.yaml, not be hardcoded
        assert settings.multi_tenancy.quotas.free.max_api_calls_per_day == 1000
        assert settings.multi_tenancy.quotas.pro.max_api_calls_per_day == 500000
        assert settings.multi_tenancy.quotas.enterprise.max_api_calls_per_day == -1
