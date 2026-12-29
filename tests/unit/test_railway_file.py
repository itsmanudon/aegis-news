"""The production settings file declares every setting the daily job has.

``railway config apply`` deletes a variable that is set on Railway but missing from
``.railway/railway.ts``. A job setting that is not declared is therefore one the owner can
set and then lose on the next apply. Nothing here talks to Railway.
"""

import re
from pathlib import Path

import pytest

from aegis.settings import Settings

FILE = Path(__file__).parents[2] / ".railway" / "railway.ts"
# NAME: "literal", NAME: 'literal' or NAME: preserve(), one to a line.
DECLARED = re.compile(r"""^\s*(AEGIS_\w+):\s*(?:"([^"]*)"|'([^']*)'|preserve\(\)),$""", re.M)


@pytest.fixture(scope="module")
def daily() -> dict[str, str | None]:
    """The variables of the aegis-daily service; None for a value kept on Railway."""
    source = FILE.read_text(encoding="utf-8")
    env = source[source.index("env: {", source.index('service("aegis-daily"')) :]
    block = env[: env.index("\n    },\n")]
    found = {name: double or single or None for name, double, single in DECLARED.findall(block)}
    # A line the pattern cannot read would look undeclared, or hide a wrong value.
    assert len(found) == len(re.findall(r"^\s*AEGIS_\w+:", block, re.M))
    return found


def test_every_job_setting_is_declared(daily):
    settings = {"AEGIS_" + name.upper() for name in Settings.model_fields if name[:4] == "job_"}
    assert len(settings) > 10
    assert settings - set(daily) == set()
    # And no misspelt one, which the job would ignore.
    assert {name for name in daily if name.startswith("AEGIS_JOB_")} - settings == set()


def test_the_file_leaves_india_off_and_would_read_filings_only(daily, monkeypatch):
    assert daily["AEGIS_JOB_INDIA_ENABLED"] == "false"
    assert daily["AEGIS_JOB_INDIA_PROVIDERS"] == '["nse_filings","bse_filings"]'
    for name, value in daily.items():
        if value is not None:
            monkeypatch.setenv(name, value)
    written = Settings(_env_file=None)
    assert written.job_india_enabled is False
    assert written.job_india_providers == ["nse_filings", "bse_filings"]
    assert written.job_india_publisher_feeds == []
    # Declaring the others changes nothing about a run: each is written at its default.
    for name in ("feed_file", "limit", "analysis_limit"):
        field = f"job_india_{name}"
        assert getattr(written, field) == Settings.model_fields[field].default
    assert written.job_timeout_seconds == Settings.model_fields["job_timeout_seconds"].default
    assert written.job_coverage_strict is False
