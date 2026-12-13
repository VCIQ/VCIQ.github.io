from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from tools.build_pipeline_health import extract_news_crawl_clock, validate_health_snapshot
from tools.pipeline_health_runtime import (
    _merge_previous_health,
    _merge_previous_lineage,
    build_snapshots,
)


class PipelineRuntimeHealthTests(unittest.TestCase):
    def test_concurrent_health_merge_keeps_newest_job_heartbeat(self) -> None:
        older = {
            "jobs": [
                {
                    "jobId": "tracking",
                    "status": "stale",
                    "lastSuccessfulRunAt": "2026-09-01T00:00:00Z",
                },
                {
                    "jobId": "refresh",
                    "status": "healthy",
                    "lastSuccessfulRunAt": "2026-09-18T04:00:00Z",
                },
            ]
        }
        newer = {
            "jobs": [
                {
                    "jobId": "tracking",
                    "status": "healthy",
                    "lastSuccessfulRunAt": "2026-09-18T03:55:00Z",
                },
                {
                    "jobId": "refresh",
                    "status": "stale",
                    "lastSuccessfulRunAt": "2026-09-17T21:00:00Z",
                },
            ]
        }
        merged = _merge_previous_health(older, newer)
        rows = {row["jobId"]: row for row in merged["jobs"]}
        self.assertEqual(
            rows["tracking"]["lastSuccessfulRunAt"], "2026-09-18T03:55:00Z"
        )
        self.assertEqual(
            rows["refresh"]["lastSuccessfulRunAt"], "2026-09-18T04:00:00Z"
        )

    def test_concurrent_lineage_merge_keeps_newer_producer_for_same_content(self) -> None:
        older = {
            "artifacts": {
                "public/data/shared.json": {
                    "contentSha256": "same",
                    "producer": {"completedAt": "2026-09-01T00:00:00Z"},
                }
            }
        }
        newer = {
            "artifacts": {
                "public/data/shared.json": {
                    "contentSha256": "same",
                    "producer": {"completedAt": "2026-09-18T03:55:00Z"},
                }
            }
        }
        merged = _merge_previous_lineage(older, newer)
        producer = merged["artifacts"]["public/data/shared.json"]["producer"]
        self.assertEqual(producer["completedAt"], "2026-09-18T03:55:00Z")

    def test_news_crawl_clock_is_bound_to_snapshot_and_not_derived_time(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "articles.json"
            now = datetime(2026, 12, 13, 7, tzinfo=UTC)
            crawl = "2026-12-13T05:44:46Z"

            def write(payload):
                raw = json.dumps(payload).encode()
                path.write_bytes(raw)
                return hashlib.sha256(raw).hexdigest()

            payload = {
                "generatedAt": "2026-12-13T06:55:00Z",
                "refreshAudit": {"lastNewsCrawlAt": crawl, "completedAt": "2026-12-13T06:55:00Z"},
            }
            sha = write(payload)
            self.assertEqual(extract_news_crawl_clock(path, sha, now), crawl)
            self.assertIsNone(extract_news_crawl_clock(path, "0" * 64, now))
            self.assertIsNone(extract_news_crawl_clock(path, None, now))
            for invalid in ("not-a-date", "2026-12-13T08:00:00Z"):
                sha = write({"generatedAt": payload["generatedAt"], "refreshAudit": {"lastNewsCrawlAt": invalid}})
                self.assertIsNone(extract_news_crawl_clock(path, sha, now))
            sha = write({"generatedAt": payload["generatedAt"]})
            self.assertIsNone(extract_news_crawl_clock(path, sha, now))
            sha = write({"refreshAudit": {"mode": "full", "pipelineCompleted": True, "completedAt": crawl,
                                          "stages": ["core-and-tracking-sources"]}})
            self.assertEqual(extract_news_crawl_clock(path, sha, now), crawl)
            sha = write({"refreshAudit": {"mode": "frequent", "pipelineCompleted": True, "completedAt": crawl,
                                          "stages": ["derived-data"]}})
            self.assertIsNone(extract_news_crawl_clock(path, sha, now))
            path.unlink()
            self.assertIsNone(extract_news_crawl_clock(path, sha, now))

    def test_successful_heartbeat_keeps_runtime_healthy_when_data_is_stale(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / ".github/workflows").mkdir(parents=True)
            (root / ".github/workflows/alpha.yml").write_text(
                "name: alpha\n", encoding="utf-8"
            )
            output = root / "public/data/articles.json"
            output.parent.mkdir(parents=True)
            output.write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "generatedAt": "2026-08-01T00:00:00Z",
                        "refreshAudit": {"lastNewsCrawlAt": "2026-07-31T23:55:00Z"},
                        "value": 1,
                    }
                ),
                encoding="utf-8",
            )

            registry = {
                "schemaVersion": 1,
                "pipelineVersion": "test-v1",
                "timezone": "UTC",
                "publicObjectTypes": [
                    {"id": "technology", "label": "Technology", "route": "/technology"},
                    {"id": "track", "label": "Track", "route": "/track"},
                    {"id": "person", "label": "Person", "route": "/person"},
                    {"id": "company", "label": "Company", "route": "/company"},
                ],
                "jobs": [
                    {
                        "id": "alpha-job",
                        "name": "Alpha",
                        "owner": "test",
                        "workflow": ".github/workflows/alpha.yml",
                        "schedule": "0 * * * * @ UTC",
                        "trigger": "scheduled-and-manual",
                        "dependencies": [],
                        "inputs": [],
                        "outputs": [
                            {
                                "path": "public/data/articles.json",
                                "required": True,
                                "shared": False,
                                "public": True,
                            }
                        ],
                        "freshnessSlaHours": 6,
                        "timeoutMinutes": 5,
                        "retry": 1,
                        "failurePolicy": "retain-last-good",
                        "qualityGate": "alpha-quality",
                    }
                ],
            }
            current_run = {
                "schemaVersion": 1,
                "pipelineVersion": "test-v1",
                "jobId": "alpha-job",
                "runId": "gha:test:alpha-job",
                "codeSha": "abc123",
                "sourceRef": "refs/heads/main",
                "startedAt": "2026-08-10T11:30:00Z",
                "completedAt": "2026-08-10T12:00:00Z",
                "status": "success",
                "qualityGate": "passed",
                "inputs": [],
                "outputs": registry["jobs"][0]["outputs"],
                "freshnessSlaHours": 6,
                "failurePolicy": "retain-last-good",
            }

            lineage, health = build_snapshots(
                root,
                registry,
                current_run=current_run,
                now=datetime(2026, 8, 10, 13, 0, tzinfo=UTC),
                previous_health={},
            )

            artifact = lineage["artifacts"]["public/data/articles.json"]
            job = next(row for row in health["jobs"] if row["jobId"] == "alpha-job")

            self.assertEqual(health["lastNewsCrawlAt"], "2026-07-31T23:55:00Z")
            self.assertEqual(artifact["status"], "stale")
            self.assertEqual(artifact["freshnessStatus"], "stale")
            self.assertEqual(job["status"], "healthy")
            self.assertEqual(job["freshnessStatus"], "stale")
            self.assertEqual(job["lastSuccessfulRunAt"], "2026-08-10T12:00:00Z")
            self.assertEqual(job["lastCompletedAt"], "2026-08-10T12:00:00Z")
            self.assertEqual(job["runAgeHours"], 1.0)
            self.assertEqual(health["summary"]["staleJobs"], 0)
            self.assertEqual(health["summary"]["freshnessWarningJobs"], 1)
            self.assertEqual(health["summary"]["staleArtifacts"], 1)
            self.assertEqual(health["overallStatus"], "healthy")
            validate_health_snapshot(health, registry)


if __name__ == "__main__":
    unittest.main()
