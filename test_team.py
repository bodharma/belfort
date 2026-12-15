import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer

import ai_brain
import daily_brief
import data_lake
import history
import team_knowledge
import work_calendar


class TeamTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(
            os.environ,
            BELFORT_HISTORY_DIR=tmp.name,
            BELFORT_KNOWLEDGE_DIR=tmp.name + "/knowledge",
            BELFORT_LAKE_TOKEN="synthetic",
            BELFORT_INTERNAL_DOMAINS="sales.example",
            BELFORT_REP_EMAIL="",
        )
        env.start()
        self.addCleanup(env.stop)
        self.root = Path(tmp.name) / "knowledge"
        self.root.mkdir()
        (self.root / "a.md").write_text(
            "# Chilled delivery\nCheck the trailer temperature.\nWhat does the label say?\n"
        )
        (self.root / "b.md").write_text(
            "# Chilled delivery\nRecord the trailer temperature.\nWho reviews the reading?\n"
        )
        self.client = TestClient(TestServer(data_lake.app("synthetic")))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        api = patch.dict(os.environ, BELFORT_LAKE_URL=str(self.client.make_url("")))
        api.start()
        self.addCleanup(api.stop)

    def call(self, days, good):
        return dict(
            id=str(uuid4()),
            date=(datetime.now(timezone.utc) - timedelta(days=days)).isoformat(),
            mode="mapping",
            stage="Pilot",
            turns=[
                dict(id=1, source="Meeting audio", text="A chilled delivery stopped.")
            ],
            exposures=[
                dict(
                    question="Who reviews the reading?",
                    topic="chilled delivery",
                    company=True,
                    asked=True,
                    useful=good,
                )
            ],
        )

    @unittest.skipUnless(os.getenv("BELFORT_TEST_LOCAL_MODEL") == "1", "requires local model")
    async def test_brain_generates_company_question_from_prose(self):
        passage = "Dispatch checks the recorded trailer temperature before releasing a chilled load."
        source = dict(document="Dispatch guide.md", line=2, quote=passage, question="")
        result = {"topics": [{"sources": [source]}]}
        await ai_brain.company_question(result, "Our chilled loads wait at dispatch.")
        self.assertTrue(source["question"].endswith("?"))
        self.assertRegex(source["question"].casefold(), r"trailer|temperatur|chill|dispatch")
        self.assertEqual(source["quote"], passage)

    async def test_real_http_handoff_learning_and_account_isolation(self):
        query = dict(topic="Chilled label xyz", mode="mapping", stage="Pilot")
        before = await data_lake.request("knowledge/search", query)
        initial = next(t for t in before["topics"] if t["topic"] == "chilled")
        self.assertEqual(initial["sources"][0]["question"], "What does the label say?")
        for name, days, good in [
            ("alpha", 10, False),
            ("alpha", 2, True),
            ("beta", 1, True),
        ]:
            call = self.call(days, good)
            saved = await data_lake.request("calls/save", dict(customer=name, **call))
            self.assertTrue(saved["saved"])
        latest = await data_lake.request("calls/lookup", dict(customer="beta"))
        self.assertEqual(latest["latest"]["id"], call["id"])
        self.assertIsNone(
            (await data_lake.request("calls/lookup", dict(customer="gamma")))["latest"]
        )
        self.assertEqual(
            daily_brief.write_day(datetime.now().date() - timedelta(days=1)), 0
        )
        report = await data_lake.request("team/report", {})
        self.assertEqual(report["previous"], {"shown": 1, "asked": 1, "useful": 0})
        self.assertEqual(report["current"], {"shown": 2, "asked": 2, "useful": 2})
        response = await data_lake.request("knowledge/search", query)
        term = next(t for t in response["topics"] if t["topic"] == "chilled")
        self.assertEqual(term["calls"], 2)
        self.assertEqual(term["sources"][0]["question"], "Who reviews the reading?")
        self.assertEqual(term["sources"][0]["line"], 2)
        self.assertEqual(term["sources"][0]["quote"], "Record the trailer temperature.")
        self.assertFalse(
            next(t for t in response["topics"] if t["topic"] == "xyz")["sources"]
        )
        self.assertNotIn("beta", str(response))
        self.assertEqual(report["patterns"][0]["by_customer"], {"alpha": 1, "beta": 1})

    async def test_auth_failure_does_not_save_locally_and_sources_respect_directory(
        self,
    ):
        response = await self.client.post("/v1/calls/lookup", json={"customer": "beta"})
        self.assertEqual(response.status, 401)
        with patch.dict(os.environ, BELFORT_LAKE_TOKEN="wrong"):
            with self.assertRaises(OSError):
                await data_lake.request(
                    "calls/save", dict(customer="unfiled", **self.call(1, False))
                )
        self.assertFalse(history.customer_folder("unfiled").exists())
        secret = self.root.parent / "not-for-reps.md"
        secret.write_text("Secret rule about refunds.")
        (self.root / "link.md").symlink_to(secret)
        (self.root / ".draft.md").write_text("Secret rule about refunds.")
        self.assertFalse(
            any(
                t["sources"]
                for t in team_knowledge.search("refunds", "mapping", "")["topics"]
            )
        )

    def test_calendar_paging_ambiguous_account_and_overlaps(self):
        now = datetime.now(timezone.utc)
        common = dict(
            summary="Sales",
            start={"dateTime": now.isoformat()},
            end={"dateTime": (now + timedelta(hours=1)).isoformat()},
        )
        first = dict(
            common,
            id="one",
            attendees=[
                {"email": "rep@sales.example"},
                {"email": "buyer@alpha.example"},
            ],
        )
        other = dict(
            common,
            id="two",
            attendees=[
                {"email": "other@sales.example"},
                {"email": "buyer@beta.example"},
            ],
        )

        def pages(_, params):
            self.assertEqual(params["singleEvents"], "true")
            return (
                {"items": [other]}
                if params.get("pageToken")
                else {"items": [first], "nextPageToken": "two"}
            )

        self.assertEqual(work_calendar.upcoming(pages, "shared", now)["auto"], "")
        with patch.dict(os.environ, BELFORT_REP_EMAIL="rep@sales.example"):
            data = work_calendar.upcoming(pages, "shared", now)
            self.assertEqual(
                (data["auto"], data["events"][0]["customer"]), ("one", "alpha.example")
            )
        first["attendees"].append({"email": "legal@external.example"})
        self.assertFalse(work_calendar.context(first, {"sales.example"})["customer"])
        first["extendedProperties"] = {
            "shared": {"belfortCustomer": "alpha", "belfortStage": "Pilot"}
        }
        self.assertEqual(
            work_calendar.context(first, {"sales.example"})["customer"], "alpha"
        )
        first["attendees"][0].update(self=True, responseStatus="declined")
        self.assertIsNone(work_calendar.context(first, {"sales.example"}))
