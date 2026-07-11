from core.config.settings import Settings

_REQUIRED_FIELDS = {"database_url": "x", "jwt_secret_key": "y", "openai_api_key": "z"}


def _settings(**overrides) -> Settings:
    # _env_file=None isolates the test from whatever real .env happens to
    # exist on disk - these tests must only ever see the declared defaults
    # or the explicit overrides given here, nothing ambient.
    return Settings(_env_file=None, **{**_REQUIRED_FIELDS, **overrides})


class TestRetrievalSettingsDefaultsMatchPreviousHardcodedConstants:
    """These defaults must exactly match what used to be hardcoded
    (HybridRetriever.DEFAULT_CANDIDATE_POOL_SIZE=50, DEFAULT_RRF_K=60,
    RagRetrievalService.DEFAULT_RERANK_TOP_K=5, query expansion and metadata
    filtering both always-on) - this refactor only relocates the values."""

    def test_candidate_pool_size_default(self):
        assert _settings().retrieval_candidate_pool_size == 50

    def test_rerank_top_k_default(self):
        assert _settings().retrieval_rerank_top_k == 5

    def test_rrf_k_default(self):
        assert _settings().retrieval_rrf_k == 60

    def test_query_expansion_enabled_by_default(self):
        assert _settings().retrieval_query_expansion_enabled is True

    def test_metadata_filtering_enabled_by_default(self):
        assert _settings().retrieval_metadata_filtering_enabled is True


class TestRetrievalSettingsAreConfigurable:
    def test_candidate_pool_size_can_be_overridden(self):
        assert _settings(retrieval_candidate_pool_size=100).retrieval_candidate_pool_size == 100

    def test_rerank_top_k_can_be_overridden(self):
        assert _settings(retrieval_rerank_top_k=10).retrieval_rerank_top_k == 10

    def test_rrf_k_can_be_overridden(self):
        assert _settings(retrieval_rrf_k=30).retrieval_rrf_k == 30

    def test_query_expansion_can_be_disabled(self):
        assert _settings(retrieval_query_expansion_enabled=False).retrieval_query_expansion_enabled is False

    def test_metadata_filtering_can_be_disabled(self):
        assert _settings(retrieval_metadata_filtering_enabled=False).retrieval_metadata_filtering_enabled is False

    def test_overridable_via_environment_variables(self, monkeypatch):
        monkeypatch.setenv("RETRIEVAL_CANDIDATE_POOL_SIZE", "75")
        monkeypatch.setenv("RETRIEVAL_QUERY_EXPANSION_ENABLED", "false")

        settings = Settings(_env_file=None, **_REQUIRED_FIELDS)

        assert settings.retrieval_candidate_pool_size == 75
        assert settings.retrieval_query_expansion_enabled is False
