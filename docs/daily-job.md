# Daily news job

`python -m aegis.jobs.daily` fetches news, ingests, analyses and signs it, then exits. It
is built to run once a day as a cron container with no persistent disk. The owner chose
this design (option B in the workspace note `phase-0-hosted-ingestion-path.md`) on 11 Nov
2026.

## What one run does

1. Starts a throwaway Temporal development server from the Temporal CLI, in memory, on a
   free local port. The image carries a pinned CLI (`infrastructure/docker/job.Dockerfile`);
   the job never downloads one.
2. Starts the normal worker in the same process. `apps/worker/main.py:build_worker` builds
   it for both the long-running worker and the job, so they cannot drift.
3. Runs the provider runner for `AEGIS_JOB_PROVIDERS`. Articles go straight to ingestion
   and to `NewsIngestionWorkflow`, with the same checks the API route makes, instead of
   through the API over HTTP. Every article gets the workflow's retries (five attempts,
   backoff from 1 to 30 seconds).
4. Follows the workflows until all have ended or the job's time limit is reached, links each
   finished article to its document, prints a JSON report and shuts the server down
   ("Finished, failed or still running" below).

Exit code 0 means every provider it asked for ran (or had spent its daily budget) and
every workflow finished. Anything else exits 1. Feeds that lost items are listed in the
report's `warnings` and change the exit code only with `AEGIS_JOB_COVERAGE_STRICT` (see
"Feed coverage"). A crash prints only the exception type,
because provider and key errors can carry secrets.

## Repeat and interrupted runs

The Temporal server forgets everything when it stops, so all state is in Postgres and the
object store:

- An article whose document is signed is not submitted again, also when the run that signed
  it never recorded that. Each run starts by linking those.
- An article an interrupted run left unfinished is submitted again. Its workflow
  identity, analysis identities and provenance identity are derived from the article, so
  the repeat writes nothing new.
- The provider budget (`AEGIS_PROVIDER_DAILY_REQUESTS`) is counted in Postgres, so it holds
  across runs on the same day.

### Finished, failed or still running

What the report says of an article comes from what is stored, not from the wait:

| Report | Means | Exit code |
| --- | --- | --- |
| `completed` | Its document is analysed and signed | 0 |
| `failed` | Temporal says its workflow ended without that. The ids are listed | 1 |
| `still_running` | Neither, when the time limit was reached. The next run continues it, using the analyses already stored | 0, with a warning |

The next run finds what is unfinished in its own tables, not in the feed or the search, which
may no longer return it: filings as in "Filing volume" below, and every other article for
three days (`news_resumed`). That includes one whose workflow failed. `--india-only` leaves
the other articles for the next full run.

`AEGIS_JOB_TIMEOUT_SECONDS` limits the **whole job** from its start: 25 minutes, so a job that
starts at 21:30 UTC ends by about 21:55, before StockViz reads. After it no filing is
submitted; what the feeds gave is still stored. Steps in progress are finished first.

The job reads the stored signatures every two seconds, and asks Temporal only which workflows
ended badly. If Temporal does not answer it tries again after 2, 4, 8 and up to 30 seconds.
After eight refusals in a row with nothing finishing it gives up: `temporal_error` is set and
the job exits 1, but no filing is called failed.

**Until 29 Dec 2026 finished filings could be reported as failed.** The job held one long
request per workflow on a single connection. After about four minutes the client's HTTP/2
library closed that connection (`too_many_data_frames`), in a test with only 800 idle
workflows, and Temporal refuses more than 1,200 such requests at once. Every request open at
that moment was counted as a failure (892 and 736 filings in two local runs), and the next
night submitted those filings again.

`tests/integration/test_job_wait.py` covers the above, and `tests/integration/test_daily_job.py` a first run, a repeat run, a run after an
interruption, company searches and the daily budget. It needs the Temporal CLI on the `PATH` or in `AEGIS_TEMPORAL_CLI`.

## Company searches

The general query rarely names a StockViz company, so most symbols got no news. Since
16 Nov 2026 (the owner approved the NewsData.io allowance) the job then searches the
companies in `AEGIS_JOB_COMPANY_FILE` by name (`aegis/jobs/company_queries.py`): each
company's shortest alias of four or more characters, else its name without legal forms
(a long name uses its three-letter acronym: BMW, AMD, TCS), quoted when it has a space,
joined with OR into queries of at most 100 characters. The 161 StockViz companies fit in
24 queries, one request each, `AEGIS_JOB_LIMIT` articles each. Production sends all 24
nightly (25 requests with the general query, under the 200 a day budget). With fewer
requests than queries, each day starts where the last stopped.

The provider's daily budget is checked before every request: a search past it is
recorded as `daily_budget_reached`, which does not fail the run. An article several
searches return is stored once. A search only fetches candidates; a document links to a
company only when entity extraction and the resolver say so. A query of nine names
returns ten articles, so a busy name (Apple) can take most of a query's articles.

## Indian sources (off by default)

With `AEGIS_JOB_INDIA_ENABLED=true` the job also polls the Indian feeds after the
providers and company searches: NSE and BSE filings, each enabled feed in
`AEGIS_JOB_INDIA_FEED_FILE` once. Publisher RSS feeds are off until the owner confirms their
terms, and are polled only when `AEGIS_JOB_INDIA_PUBLISHER_FEEDS` names them. Exchange feeds are kept whole;
publisher feeds keep at most `AEGIS_JOB_INDIA_LIMIT` items each. They need no key and no
budget; a feed that answers 403 or 429 stops its provider for the run and the day. See
[india-sources.md](india-sources.md).

    python -m aegis.jobs.daily --india-only

polls only the Indian feeds (it turns them on for that run) and skips the providers. Its
report's `india_run` holds one outcome per provider and one entry per feed.

### Feed coverage

Each feed's entry in the report counts `items` as `kept` + `excluded` (left out on purpose
by the feed file, such as NAV notices) + `skipped` (malformed) + `dropped` (over the feed's
limit), and gives

    coverage = kept / (items - excluded)

It is 1.0 when everything was excluded and null when nothing was read (a 304, a refusal,
invalid XML). The report starts with `warnings`, also written to the log, with a line for
each feed whose coverage is below 0.95, an exchange feed that hit its safety cap (20,000
items, `FILING_CAP`), a feed that could not be read, and filings waiting for analysis.
Publisher feeds warn too when `AEGIS_JOB_INDIA_LIMIT` cuts them: that limit is a choice,
so they never fail the run.

With `AEGIS_JOB_COVERAGE_STRICT=true` the job exits 1 when an exchange feed was not read
whole. It is off by default.

### Filings read before the company list

Load the Indian company list ([instruments.md](instruments.md)) before turning the Indian
feeds on. Until at least 1,000 listed companies are stored, filings are kept, analysed and
signed **without a company**, and the report's first warning says so:

    Indian company list not loaded (54 listed companies stored, at least 1000 expected):
    filings are stored and signed without a company

`indian_companies` in the report is the number stored. The run still exits 0. Once the list
is loaded, link those filings by analysing them again, oldest first because novelty reads
the earlier ones:

    psql "$DATABASE_URL" -Atc "
      SELECT d.document_id FROM documents d JOIN ingestions i USING (ingestion_id)
      WHERE (i.idempotency_key LIKE 'live:nse_filings:%'
          OR i.idempotency_key LIKE 'live:bse_filings:%')
        AND NOT EXISTS (SELECT 1 FROM analyses a WHERE a.document_id = d.document_id
                        AND a.analysis_type = 'entity_link')
      ORDER BY d.first_seen_at, d.document_id" | xargs python -m aegis.jobs.reanalyse

`$DATABASE_URL` is the plain `postgresql://` form of `AEGIS_DATABASE_URL`. The list also holds
filings that no list will link, such as those of companies with debt listed only. Each
document gets a new signed run and is delivered again, now with its company, so StockViz may
alert on filings that are days old.

### Filing volume

The poll of 11 Dec 2026 held about 3,000 BSE and 400 NSE filings once the NAV notices were
excluded. How many of them are new each day is not known yet (`feeds` and `duplicates` in
the report will show it). Storing a filing is cheap. Analysing and signing it is not: a dozen activities each, and
novelty compares it with every document of the 24 hours before, so the cost per filing
grows with the day's volume. So every filing is stored, and at most
`AEGIS_JOB_INDIA_ANALYSIS_LIMIT` a run are submitted for analysis, in feed order (NSE, then
BSE, newest first).

The rest keep their stored request with no workflow. A later run submits them, oldest
first, with whatever its limit has left after the feeds, whether or not the feed still
lists them. It does the same for three days for a filing whose analysis failed or timed
out. In the report, `deferred` counts a feed provider's filings left for later,
`filings_resumed` the stored ones this run picked up and `filings_waiting` those still not
submitted. A filing is not in the feed StockViz reads until it is analysed and signed, and
its `available_at` is then, not when it was stored.

**If `filings_waiting` grows every night, the limit is below the real volume**: raise it, or
run the job more often. Keep the run shorter than the 30 minutes between this job (21:30
UTC) and the StockViz cron that reads the feed (22:00 UTC).

Measured on 28 Dec 2026 with 3,000 synthetic BSE filings, the `offline` profile and local
Postgres and MinIO, on an arm64 Mac that was busy with other work (load 45 to 90 on 14
cores). Railway is not measured.

| | All 3,000 analysed | Limit 1,500 |
| --- | --- | --- |
| Run time | 1,310 s | 508 s |
| Peak memory, job + Temporal server | 437 + 825 MB | 356 + 587 MB |
| Postgres growth | 152 MB | 83 MB, all 3,000 stored |

Nothing prunes Postgres. What grows, by table, and a proposed rule: [retention.md](retention.md).

No paid model is called. A downloaded-model profile (`light`, `full`) would be slower and
was not measured. The 3,000 signed documents were 30 pages of the read feed, 28 MB of JSON
in all, at most 0.5 s to read a page.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `AEGIS_JOB_PROVIDERS` | `["newsdata"]` | Providers to fetch. Each needs its key, except GDELT |
| `AEGIS_JOB_QUERY` | `stocks OR markets OR earnings` | Provider query |
| `AEGIS_JOB_LIMIT` | `10` | Articles per provider per run, 1 to 30. NewsData.io returns 10 per page |
| `AEGIS_JOB_COUNTRY` | none | `in` or `us` |
| `AEGIS_JOB_COMPANY_FILE` | none | Seed file whose companies are searched by name, e.g. `data/instruments/stockviz.json` |
| `AEGIS_JOB_COMPANY_REQUESTS` | `0` | NewsData.io requests for company searches per run, 0 to 50. 0 turns them off |
| `AEGIS_JOB_INDIA_ENABLED` | `false` | Poll the Indian feeds too (N1) |
| `AEGIS_JOB_INDIA_PROVIDERS` | `["nse_filings","bse_filings"]` | Which feed collectors run. `rss` alone polls nothing: no publisher feed is on in the feed file |
| `AEGIS_JOB_INDIA_PUBLISHER_FEEDS` | `[]` | Ids of publisher feeds to poll, e.g. `["et-markets"]`. Only for publishers whose terms the owner has confirmed ([india-sources.md](india-sources.md)) |
| `AEGIS_JOB_INDIA_FEED_FILE` | `data/feeds/india.json` | The feeds; nothing else is requested |
| `AEGIS_JOB_INDIA_LIMIT` | `50` | Headlines kept per publisher feed per run, 1 to 1000. Exchange feeds are kept whole |
| `AEGIS_JOB_INDIA_ANALYSIS_LIMIT` | `1500` | Filings analysed and signed per run, 1 to 20000. The rest are stored and wait |
| `AEGIS_JOB_COVERAGE_STRICT` | `false` | Exit 1 when an exchange feed was not read whole |
| `AEGIS_JOB_TIMEOUT_SECONDS` | `1500` | Time limit of the whole job, 60 to 2400 |
| `AEGIS_TEMPORAL_CLI_PATH` | `temporal` | The CLI to start |
| `AEGIS_PROVENANCE_SIGNING_KEY` | none | Ed25519 private key as PEM. When set, the job writes it to a private temporary directory for the run |
| `AEGIS_PROVENANCE_KEY_ID` | `local` | Key identifier written into each signed manifest |
| `AEGIS_S3_ADDRESSING_STYLE` | `path` | `virtual` for Railway buckets, `path` for MinIO |

In production these are declared in `.railway/railway.ts`, with India off and only the NSE and
BSE collectors. Change a value there, not on Railway: the next `railway config apply` puts a
hand-set value back, and deletes a variable the file does not declare.
`tests/unit/test_railway_file.py` fails when a job setting is not declared. Only
`AEGIS_JOB_PROVIDERS`, `_QUERY`, `_LIMIT` and `_COUNTRY` keep the value Railway holds.

The job always runs the analysis in strict mode (`AEGIS_AI_STRICT`): a missing model or
an invalid prediction fails that article's workflow before it is signed, so it never
reaches the feed half-analysed. The job exits 1, and the article is retried on the next
run. A stage that simply finds nothing (no entity, an unsupported language) is not a
failure.

To analyse and sign documents again, for example after a model was fixed or replaced:

    python -m aegis.jobs.reanalyse DOCUMENT_ID [DOCUMENT_ID ...]

Each document gets a new signed run and moves forward in the feed.

The job always turns off the encrypted provenance archive
(`AEGIS_PROVENANCE_ARCHIVE_ENABLED`), because it needs a nonce counter kept between runs.
The signed manifest does not depend on it.

It also needs `AEGIS_DATABASE_URL`, the `AEGIS_S3_*` settings and `AEGIS_AI_PROFILE`
(with `light` or `full`, sentiment stays off unless `AEGIS_AI_SENTIMENT_ENABLED` is set;
it is off pending N3, see `docs/sentiment-licences.md`)
(`offline` for now). Run `alembic upgrade head` before the first run. The job does not
migrate.

## Railway bucket

Railway buckets are S3-compatible and use virtual-hosted URLs. From the bucket's
Credentials tab set `AEGIS_S3_ENDPOINT_URL` (for example `https://t3.storageapi.dev`),
`AEGIS_S3_ACCESS_KEY`, `AEGIS_S3_SECRET_KEY`, `AEGIS_S3_BUCKET`, `AEGIS_S3_REGION=auto`
and `AEGIS_S3_ADDRESSING_STYLE=virtual`. This was read from Railway's documentation and has
not been tried against a real bucket.

## Measured locally

On 11 Nov 2026, in the job image on an arm64 Mac, against the baseline Postgres and MinIO:

- The image is 520 MB, against 379 MB for the API image. The Temporal CLI is the difference.
- A run with no provider key starts the server, reports the provider disabled and exits 1
  in about 2 seconds.
- The integration test (three runs of two synthetic articles each, `offline` profile)
  passes in about 4 seconds.

No real provider was called. Memory and run time on Railway are still to be measured.
