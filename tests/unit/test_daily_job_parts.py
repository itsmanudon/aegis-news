"""The daily job's own logic. The full run is in tests/integration/test_daily_job.py."""

import base64
import json
import stat
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import ValidationError

from aegis.jobs import daily
from aegis.jobs.daily import DirectGateway, JobReport, signing_keys, temporal_cli
from aegis.providers.models import FeedOutcome, ProviderOutcome, ProviderRun
from aegis.security.keys import FileKeyProvider
from aegis.settings import Settings

NOW = datetime(2026, 1, 5, tzinfo=UTC)


def report(*outcomes, failed=()):
    run = ProviderRun(run_id="r", created_at=NOW, status="submitted", outcomes=outcomes)
    return JobReport(started_at=NOW, finished_at=NOW, run=run, failed=failed)


def test_the_job_succeeds_only_when_every_provider_and_workflow_did():
    ok = ProviderOutcome(provider="newsdata", status="submitted")
    budget = ProviderOutcome(provider="gnews", status="failed", error="daily_budget_reached")
    assert report(ok).ok and report(ok, budget).ok
    assert not report(ok, failed=("ingestion-x",)).ok
    assert not report(ProviderOutcome(provider="newsdata", status="disabled")).ok
    assert not report(
        ProviderOutcome(provider="newsdata", status="failed", error="authentication")
    ).ok


def india(*outcomes, **values):
    run = ProviderRun(run_id="i", created_at=NOW, status="submitted", outcomes=outcomes)
    return report().model_copy(update={"india_run": run, **values})


def polled(provider, **feed):
    outcome = FeedOutcome(**{"feed": provider + "-feed", "status": 200, **feed})
    return ProviderOutcome(
        provider=provider, status="submitted", feeds=(outcome,), workflow_ids=("ingestion-1",)
    )


def test_a_feed_below_95_percent_is_a_warning_and_fails_the_run_only_when_strict():
    # What the audit found: 50 of 7,215 BSE items, 4,200 of them excluded.
    low = polled("bse_filings", items=7215, kept=50, excluded=4200, dropped=2965)
    result = india(low)
    assert result.warnings == (
        "bse_filings-feed: coverage 0.0166, kept 50 of 3015 (2965 over the limit, 0 malformed)",
    )
    assert result.ok
    assert not india(low, coverage_strict=True).ok


def test_full_and_unchanged_feeds_give_no_warning():
    result = india(
        polled("bse_filings", items=100, kept=19, excluded=80, skipped=1),  # exactly 0.95
        polled("nse_filings", status=304),
        coverage_strict=True,
    )
    assert result.warnings == () and result.ok


def test_the_safety_cap_and_an_unread_feed_warn_whatever_the_coverage():
    result = india(
        polled("bse_filings", items=1000, kept=999, dropped=1),
        polled("nse_filings", error="invalid_xml"),
    )
    assert [w.split(":")[1].split(",")[0] for w in result.warnings] == [
        " coverage 0.9990",
        " not read (invalid_xml)",
    ]


def test_a_capped_publisher_feed_warns_but_never_fails_a_strict_run():
    result = india(polled("rss", items=60, kept=50, dropped=10), coverage_strict=True)
    assert len(result.warnings) == 1 and result.ok


def test_filings_waiting_for_analysis_are_a_warning():
    result = india(filings_waiting=12, coverage_strict=True)
    assert result.warnings == ("12 stored filings wait for analysis",) and result.ok


def test_a_missing_company_list_is_the_first_warning_and_never_fails_the_run():
    result = india(indian_companies=54, filings_waiting=12, coverage_strict=True)
    assert result.warnings == (
        "Indian company list not loaded (54 listed companies stored, at least 1000 expected):"
        " filings are stored and signed without a company",
        "12 stored filings wait for analysis",
    )
    assert result.ok
    assert india(indian_companies=1000).warnings == ()
    # Not counted when the Indian feeds are off.
    assert report().indian_companies is None and report().warnings == ()


def test_the_printed_report_leads_with_warnings_and_shows_coverage(monkeypatch, capsys):
    result = india(polled("bse_filings", items=10, kept=5, dropped=5))

    async def run(settings, *, india_only=False):
        return result

    monkeypatch.setattr(daily, "run", run)
    monkeypatch.setattr(daily, "configure_logging", lambda path: None)
    assert daily.main([]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert list(printed)[:2] == ["ok", "warnings"] and len(printed["warnings"]) == 1
    outcome = printed["india_run"]["outcomes"][0]
    assert outcome["feeds"][0]["coverage"] == 0.5
    assert "workflow_ids" not in outcome
    result = result.model_copy(update={"coverage_strict": True})
    assert daily.main([]) == 1


def test_a_signing_key_from_the_environment_becomes_private_key_files():
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    settings = Settings(_env_file=None, provenance_key_id="daily", provenance_signing_key=pem)
    with signing_keys(settings) as scoped:
        folder = scoped.security_key_directory
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
        for suffix in ("ed25519.key", "ed25519.pub"):
            assert stat.S_IMODE((folder / f"daily.{suffix}").stat().st_mode) == 0o600
        provider = FileKeyProvider(folder)
        provider.verification_key("daily").verify(provider.signing_key("daily").sign(b"x"), b"x")
    assert not folder.exists()
    # Without a key in the environment the configured directory is used as before.
    plain = Settings(_env_file=None)
    with signing_keys(plain) as unchanged:
        assert unchanged is plain


def test_a_signing_key_that_is_not_ed25519_is_refused():
    with (
        pytest.raises(ValueError),
        signing_keys(Settings(_env_file=None, provenance_signing_key="not a key")),
    ):
        pass


def test_the_cli_must_be_installed():
    with pytest.raises(FileNotFoundError):
        temporal_cli(Settings(_env_file=None, temporal_cli_path="no-such-temporal"))


def test_job_settings_are_bounded():
    for changes in ({"job_limit": 31}, {"job_providers": []}, {"job_timeout_seconds": 5}):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **changes)


class Repository:
    def __init__(self):
        self.sources = []

    def create_source(self, source):
        self.sources.append(source)
        return source


class Submissions:
    def __init__(self):
        self.requests = []

    async def submit(self, request):
        self.requests.append(request)
        return {"workflow_id": "ingestion-1"}


async def test_the_gateway_creates_sources_and_validates_before_submitting():
    repository, submissions = Repository(), Submissions()
    gateway = DirectGateway(repository, submissions)
    created = await gateway.request(
        "POST", "/api/v1/sources", {"name": "Pub", "kind": "web", "url": "https://pub.test/"}
    )
    assert created == {"source_id": repository.sources[0].source_id}
    body = {
        "source_id": created["source_id"],
        "idempotency_key": "live:test:1",
        "content_type": "text/plain",
        "content_base64": base64.b64encode(b"Synthetic headline").decode(),
        "first_seen_at": NOW.isoformat(),
    }
    assert await gateway.request("POST", "/api/v1/ingestions", body) == {
        "workflow_id": "ingestion-1"
    }
    with pytest.raises(ValueError):
        await gateway.request(
            "POST", "/api/v1/ingestions", {**body, "content_base64": "not base64!"}
        )
    with pytest.raises(ValueError):
        await gateway.request("DELETE", "/api/v1/sources", {})
    assert len(submissions.requests) == 1
