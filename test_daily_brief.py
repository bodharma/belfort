import asyncio
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

import daily_brief
import history
from test_history import record


class DailyBriefTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, BELFORT_HISTORY_DIR=self.temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_exact_customer_date_retries_and_source_links(self):
        day = date(2026, 1, 3)
        prior = record("Legal owns approvals.")
        latest = record("Approvals are slow.", day.isoformat())
        later = record("Approvals changed in February.", "2026-02-01")
        for customer, call in (("one", prior), ("one", latest), ("one", later),
                               ("two", record("Approvals require a purple stamp.", day.isoformat()))):
            history.save(customer, call)
        self.assertEqual(daily_brief.write_day(day), 0)
        path = daily_brief.write_brief("one", day)
        body, mtime = path.read_text(), path.stat().st_mtime_ns
        self.assertIn("Legal owns approvals", body)
        self.assertIn(prior["id"], body)
        self.assertTrue((path.parent / ".." / (prior["id"]+".json")).is_file())
        self.assertNotIn("purple", body)
        self.assertNotIn(later["id"], body)
        self.assertEqual(daily_brief.write_day(day), 0)
        self.assertEqual(path.stat().st_mtime_ns, mtime)
        latest["need"] = 0
        history.save("one", latest)
        self.assertIn("Customer need is open", daily_brief.write_brief("one", day).read_text())
        self.assertNotIn("Legal owns approvals", path.read_text())
        self.assertIsNone(daily_brief.write_brief("one", day + timedelta(days=1)))

    def test_uses_local_calendar_date_and_literal_customer_text(self):
        call = record("[click](https://example.org)")
        call["date"] = "2026-01-03T00:15:00+13:00"
        history.save("one", call)
        local_day = datetime.fromisoformat(call["date"]).astimezone().date()
        body = daily_brief.write_brief("one", local_day).read_text()
        self.assertIn(r"\[click\]", body)
        self.assertNotIn("](https://", body)


class DailyWorkerTest(unittest.IsolatedAsyncioTestCase):
    async def test_daily_run_catches_up_after_sleep_and_shuts_down(self):
        stop = asyncio.Event()
        today = date(2026, 1, 3)
        written = []
        def write(day):
            nonlocal today
            written.append(day)
            today = date(2026, 1, 5)
            return 0
        async def finish(wait, timeout):
            stop.set()
            await wait
        with patch.object(asyncio, "wait_for", finish):
            await daily_brief.daily_worker(stop, lambda: today, write)
        self.assertEqual(written, [date(2026,1,i) for i in (2,3,4)])
