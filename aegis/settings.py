from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AEGIS_", env_file=".env", extra="ignore", frozen=True
    )
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://aegis:aegis_dev_only@localhost:5432/aegisnews"
    )
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: SecretStr = SecretStr("aegis_dev")
    s3_secret_key: SecretStr = SecretStr("aegis_dev_only")
    s3_bucket: str = "aegisnews"
    s3_region: str = "us-east-1"
    s3_addressing_style: Literal["path", "virtual"] = "path"
    temporal_address: str = "localhost:7233"
    temporal_namespace: str = "default"
    temporal_task_queue: str = "aegis-foundation"
    temporal_enabled: bool = False
    ai_profile: Literal["offline", "light", "full"] = "offline"
    # Fail a document's workflow when a model is missing or returns an invalid prediction,
    # instead of signing it without that analysis. The daily job always turns it on.
    ai_strict: bool = False
    # Downloaded sentiment models (light and full profiles). Off pending N3: their model,
    # ProsusAI/finbert, is non-commercial and Aegis's use is commercial (board N3a, 12 Dec
    # 2026). The stage is kept, returns "disabled", and signs no sentiment analysis. The
    # offline lexicon is unaffected. docs/sentiment-licences.md.
    ai_sentiment_enabled: bool = False
    # Entity-level tone (N3g): a run trained by aegis.intelligence.tone.train, on disk only,
    # pinned by the SHA-256 of model/model.safetensors. Used only when sentiment is on.
    # docs/tone-training.md.
    ai_tone_model_dir: Path | None = None
    ai_tone_sha256: str = ""
    ai_tone_device: str = "cpu"
    newsdata_api_key: SecretStr = SecretStr("")
    gnews_api_key: SecretStr = SecretStr("")
    newsapi_api_key: SecretStr = SecretStr("")
    youtube_api_key: SecretStr = SecretStr("")
    provider_ingestion_api_url: str = "http://127.0.0.1:8000"
    provenance_key_id: str = "local"
    # Ed25519 private key as PEM, for a host with no persistent disk. When set, the daily
    # job writes it to a private temporary directory instead of reading key files.
    provenance_signing_key: SecretStr = SecretStr("")
    # Ed25519 public key as PEM for provenance_key_id. Lets a host with no key files verify
    # manifests, and is what GET /api/v1/feed/keys publishes.
    provenance_public_key: str = ""
    # The encrypted provenance archive needs a nonce counter kept between runs. The daily
    # job turns it off; the signed manifest does not depend on it.
    provenance_archive_enabled: bool = True
    security_persist_audit: bool = False
    cors_origins: list[str] = ["http://localhost:3000"]
    log_file: str = ""
    otel_enabled: bool = False
    otel_endpoint: str = "http://localhost:4318/v1/traces"
    environment: Literal["development", "test", "production"] = "development"
    security_enabled: bool = False
    # The API serves with security off only when this is set. Never set it on a host.
    allow_insecure_local: bool = False
    dev_identity_enabled: bool = False
    oidc_issuer: str = ""
    oidc_audience: str = ""
    oidc_jwks_url: str = ""
    oidc_public_keys: dict[str, str] = {}
    oidc_algorithms: list[Literal["RS256", "EdDSA"]] = ["RS256"]
    oidc_token_types: list[str] = ["at+jwt"]
    oidc_max_token_lifetime: int = 86400  # seconds between a token's iat and exp
    security_key_directory: Path = Path(".keys")
    security_rate_limit: int = 60
    security_rate_backend: Literal["memory", "redis"] = "memory"
    security_max_body_bytes: int = 262144
    # Requests each provider may receive per UTC day, counted across runs in Postgres.
    # A provider not listed has no budget. Defaults are the free tiers in the handover.
    provider_daily_requests: dict[str, int] = {"newsdata": 200, "gnews": 100, "newsapi": 100}
    # The daily job (python -m aegis.jobs.daily): what it fetches and how long it waits.
    job_providers: list[Literal["newsdata", "gnews", "newsapi", "gdelt"]] = ["newsdata"]
    job_query: str = "stocks OR markets OR earnings"
    job_limit: int = 10  # articles per provider per run, at most 30
    job_country: Literal["in", "us"] | None = None
    # The whole job, from its start. It must end before StockViz reads the feed: the job
    # starts at 21:30 UTC, so the default ends it by 21:55 and the most allowed by 22:10.
    job_timeout_seconds: int = 1500
    # Company searches (16 Nov 2026, owner-approved NewsData allowance): after the
    # general query, up to this many provider requests search the seeded companies by
    # name (jobs/company_queries.py), job_limit articles each. 0 turns them off.
    job_company_file: Path | None = None
    job_company_requests: int = 0
    # Indian sources (board task N1): exchange filings and publisher RSS headlines, read
    # from the feeds in job_india_feed_file. Off by default; when on, the daily job polls
    # each enabled feed once. Exchange filing feeds are kept whole; job_india_limit caps
    # the publisher headline feeds only. Those are all off in the feed file until the owner
    # confirms each publisher's terms (board O7): job_india_publisher_feeds names, by feed
    # id, the ones to poll anyway, and is the only way to turn one on from a setting.
    job_india_enabled: bool = False
    job_india_providers: list[Literal["nse_filings", "bse_filings", "rss"]] = [
        "nse_filings",
        "bse_filings",
    ]
    job_india_publisher_feeds: list[str] = []
    job_india_feed_file: Path = Path("data/feeds/india.json")
    job_india_limit: int = 50
    # Every filing is stored, but at most this many are analysed and signed per run: that
    # is the slow stage (docs/daily-job.md, "Filing volume"). The rest wait for a later run.
    job_india_analysis_limit: int = 1500
    # Exit 1 when an exchange feed was not read whole. Off: the report only warns.
    job_coverage_strict: bool = False
    # The Temporal CLI the job starts as a throwaway development server.
    temporal_cli_path: str = "temporal"

    @model_validator(mode="after")
    def validate_security(self) -> "Settings":
        if (
            not self.oidc_algorithms
            or not self.oidc_token_types
            or self.oidc_max_token_lifetime < 1
            or self.security_rate_limit < 1
            or self.security_max_body_bytes < 1
            or any(value < 1 for value in self.provider_daily_requests.values())
            or not self.job_providers
            or not 1 <= self.job_limit <= 30
            or not 0 <= self.job_company_requests <= 50
            or (self.job_company_requests > 0 and self.job_company_file is None)
            or not 60 <= self.job_timeout_seconds <= 2400
            or not 1 <= self.job_india_limit <= 1000
            or not 1 <= self.job_india_analysis_limit <= 20000
            or (self.job_india_enabled and not self.job_india_providers)
        ):
            raise ValueError("Invalid security policy")
        if self.security_enabled and (not self.oidc_issuer or not self.oidc_audience):
            raise ValueError("Explicit issuer and audience required")
        if self.environment == "production":
            # The in-memory limiter is accepted: it is per process, so run one API instance.
            if self.allow_insecure_local:
                raise ValueError("Production forbids AEGIS_ALLOW_INSECURE_LOCAL")
            if not self.security_enabled or self.dev_identity_enabled:
                raise ValueError(
                    "Production requires OIDC security and forbids development identity"
                )
            if not self.oidc_issuer.startswith("https://"):
                raise ValueError("Production issuer must use HTTPS")
            if self.oidc_jwks_url and not self.oidc_jwks_url.startswith("https://"):
                raise ValueError("Production JWKS must use HTTPS")
            if not self.oidc_jwks_url and not self.oidc_public_keys:
                raise ValueError("Production requires trusted verification keys")
            if "*" in self.cors_origins:
                raise ValueError("Production CORS requires explicit origins")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
