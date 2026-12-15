"""Run from the checkout with the archive service environment."""

import asyncio
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
from fastembed import TextEmbedding

import archive_sources
import data_lake
import history
from archive_service.__main__ import Archive, MODEL, app, next_run

QUERY = "How do you stop groceries spoiling during transit?"
POLICY = "Keep perishable freight refrigerated throughout shipment."
QUOTE = "We use a chilled truck to prevent fresh produce from rotting on the journey."


class ArchiveTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = TextEmbedding(
            MODEL, cache_dir=str(Path.home() / ".cache/belfort/embeddings"), threads=2
        )

    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        env = patch.dict(
            os.environ,
            BELFORT_HISTORY_DIR=str(root),
            BELFORT_ARCHIVE_TOKEN="index-test",
        )
        env.start()
        self.addCleanup(env.stop)
        self.policy = root / "knowledge" / "Transport.md"
        self.policy.parent.mkdir()
        self.policy.write_text("# Shipping\n" + POLICY)
        for key in ["alpha", "beta"]:
            path = root / "meetings" / key / "Review.txt"
            path.parent.mkdir(parents=True)
            path.write_text(QUOTE)
        self.lake = TestClient(TestServer(data_lake.app("rep-test")))
        await self.lake.start_server()
        self.addAsyncCleanup(self.lake.close)
        self.db = root / "archive.sqlite"
        self.index = Archive(self.db, self.model)

    async def fetch(self, operation, data):
        return await data_lake.post_json(
            str(self.lake.make_url("")), "index-test", "/v1/archive/" + operation, data
        )

    async def test_daily_ingestion_and_retrieval(self):
        for text in (POLICY, QUOTE):
            self.assertFalse(history.words(QUERY).keys() & history.words(text).keys())
        self.assertEqual(self.index.search(QUERY, "alpha")["status"], "building")
        self.assertEqual((await self.index.sync(self.fetch))["changed"], 3)
        self.assertEqual((await self.index.sync(self.fetch))["changed"], 0)
        self.index = Archive(self.db, self.model)
        for account in ["alpha", "beta", "unknown", ""]:
            sources = self.index.search(QUERY, account)["sources"]
            self.assertEqual(sources[0]["quote"], POLICY)
            self.assertEqual(sources[0]["line"], 2)
            if account in ("alpha", "beta"):
                self.assertEqual(
                    [s["source_id"] for s in sources],
                    ["document/Transport.md", f"meeting/{account}/Review.txt"],
                )
                self.assertEqual(sources[1]["quote"], QUOTE)
            else:
                self.assertEqual(len(sources), 1)
        self.assertFalse(
            self.index.search("Does a pianist need sheet music?", "alpha")["sources"]
        )
        self.policy.write_text("# Changes\nReplace every tyre before a race.")
        other = self.policy.parent / "z.md"
        other.write_text("Another change.")

        async def broken(operation, data):
            if data.get("source") == "document/z.md":
                raise OSError("fixture: upstream unavailable")
            return await self.fetch(operation, data)

        with self.assertRaises(OSError):
            await self.index.sync(broken)
        stale = self.index.search(QUERY, "alpha")
        self.assertEqual(
            (stale["status"], stale["sources"][0]["quote"]), ("stale", POLICY)
        )
        (self.db.parent / "meetings/alpha/Review.txt").unlink()
        self.assertEqual(
            await self.index.sync(self.fetch),
            {"sources": 3, "changed": 2, "removed": 1},
        )
        self.assertFalse(self.index.search(QUERY, "alpha")["sources"])

    async def test_related_meetings_across_accounts_and_revisions(self):
        first = "Invoices sit unpaid while we wait for a manager to approve them."
        second = (
            "Supplier bills are overdue because the supervisor takes days to sign off."
        )
        paths = [
            self.db.parent / f"meetings/{customer}/Review.txt"
            for customer in ("alpha", "beta")
        ]
        for path, quote in zip(paths, [first, second]):
            path.write_text(quote)
        await self.index.sync(self.fetch)
        index = Archive(self.db, self.model)
        (pair,) = index.report()["findings"]
        self.assertEqual(
            [(h["customer"], h["quote"], h["line"]) for h in pair["evidence"]],
            [("alpha", first, 1), ("beta", second, 1)],
        )
        self.assertNotIn(second, str(index.report("alpha")))
        self.assertEqual(index.report("")["findings"], [])
        paths[1].write_text("The violin needs a new bow before the concert.")
        await index.sync(self.fetch)
        self.assertEqual(index.report()["findings"], [])
        paths[1].write_text(second)
        await index.sync(self.fetch)
        self.assertEqual(len(index.report()["findings"]), 1)
        paths[0].unlink()
        await index.sync(self.fetch)
        self.assertEqual(index.report()["findings"], [])

    async def test_http_and_worker_schedule(self):
        for path in ("list", "read"):
            response = await self.lake.post(
                "/v1/archive/" + path,
                json={},
                headers={"Authorization": "Bearer rep-test"},
            )
            self.assertEqual(response.status, 401)
        entered, release = asyncio.Event(), asyncio.Event()

        async def gate(operation, data):
            if operation == "list":
                entered.set()
                await release.wait()
            return await self.fetch(operation, data)

        worker = TestClient(TestServer(app(self.index, "index-test", gate)))
        await worker.start_server()
        self.addAsyncCleanup(worker.close)
        await asyncio.wait_for(entered.wait(), 3)
        headers = {"Authorization": "Bearer index-test"}
        try:
            self.assertEqual(
                (await worker.post("/v1/sync", headers=headers)).status, 409
            )
            self.assertEqual(
                (await worker.post("/v1/search", json={"query": QUERY})).status, 401
            )
        finally:
            release.set()
        async with asyncio.timeout(30):
            async with self.index.lock:
                pass
        with patch.dict(os.environ, BELFORT_ARCHIVE_URL=str(worker.make_url(""))):
            result = await data_lake.post_json(
                str(self.lake.make_url("")),
                "rep-test",
                "/v1/knowledge/search",
                {"topic": QUERY, "customer": "alpha"},
            )
            self.assertEqual(result["archive_status"], "ready")
            self.assertEqual(
                [hit["quote"] for hit in result["topics"][0]["sources"]],
                [POLICY, QUOTE],
            )
            report = await data_lake.post_json(
                str(self.lake.make_url("")),
                "rep-test",
                "/v1/team/report",
                {"customer": "alpha"},
            )
            self.assertEqual(
                [
                    h["customer"]
                    for h in report["comparison"]["findings"][0]["evidence"]
                ],
                ["alpha"],
            )
            await worker.close()
            result = await data_lake.post_json(
                str(self.lake.make_url("")),
                "rep-test",
                "/v1/knowledge/search",
                {"topic": "refrigerated"},
            )
            self.assertEqual(result["archive_status"], "unavailable")
            self.assertEqual(result["topics"][0]["sources"][0]["quote"], POLICY)

    def test_daily_run_boundary(self):
        due = datetime(2026, 12, 31, 2, tzinfo=timezone.utc)
        self.assertEqual(next_run(due - timedelta(seconds=1)), due)
        self.assertEqual(next_run(due), due + timedelta(days=1))

    def test_scoped_exports(self):
        root = self.db.parent
        target = root / "customer-alpha.calls"
        target.mkdir()
        (target / "saved.json").write_text(
            '{"date":"2026-01-01","turns":[{"id":2,"source":"Meeting audio","text":"Earlier customer words."},{"id":3,"source":"Rep microphone","text":"Private suggestion."}]}'
        )
        (self.policy.parent / ".ignore.txt").write_text("private")
        (self.policy.parent / "link.md").symlink_to(root / "meetings/alpha/Review.txt")
        transcript = root / "meetings/alpha/export.md"
        transcript.write_text(
            "---\ntitle: metadata\n---\n## Participants\nAnonymous speaker\n## Transcript\n`[1.2s - 9.3s]` **Speaker 1:** Original words.\n## Notes\nDraft summary."
        )
        manifest = archive_sources.manifest()["sources"]
        imported = archive_sources.read(
            "meeting/alpha/export.md", manifest["meeting/alpha/export.md"]
        )
        self.assertEqual(
            imported["passages"],
            [
                {
                    "line": 7,
                    "section": "Transcript",
                    "timestamp": "1.2s - 9.3s",
                    "speaker": "Speaker 1",
                    "quote": "Original words.",
                }
            ],
        )
        self.assertNotIn("document/link.md", manifest)
        self.assertNotIn("document/.ignore.txt", manifest)
        record = archive_sources.read("call/alpha/saved", manifest["call/alpha/saved"])
        self.assertEqual(
            record["passages"],
            [
                {
                    "turn": 2,
                    "quote": "Earlier customer words.",
                    "section": "Prior customer call",
                }
            ],
        )
        with patch.dict(os.environ, BELFORT_KNOWLEDGE_DIR=str(root)):
            with self.assertRaises(OSError):
                archive_sources.manifest()
