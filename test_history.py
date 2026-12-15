import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from uuid import uuid4

import history


def record(quote, date="2026-01-01", question="Who takes over?", topic="approvals"):
    return {"id": str(uuid4()), "date": date+"T09:00:00+00:00", "mode": "discovery", "stage": "pilot",
            "next": question, "need": 1, "action": 0, "helpful": [{"question":question,"topic":topic}],
            "turns": [{"id":1, "source":"Meeting audio", "text":quote},
                      {"id":2, "source":"Rep microphone", "text":"What is your pricing?"}]}


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = patch.dict(os.environ, BELFORT_HISTORY_DIR=self.temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_isolation_counts_feedback_and_pre_call_handoff(self):
        a = record("Approvals wait for legal.")
        b = record("Approvals go to the director.", "2026-01-03")
        for key, call in [("ONE", a), ("one", b), ("two", record("Approvals go to a different customer."))]:
            history.save(key, call)
        result = history.search("one", "Approval", "mapping", "", "")
        self.assertEqual({e["quote"] for e in result["evidence"]}, {a["turns"][0]["text"], b["turns"][0]["text"]})
        self.assertEqual(result["recurring"], {"approval":2})
        self.assertEqual(result["helpful"], ["Who takes over?"])
        self.assertEqual(result["latest"]["need"], b["turns"][0])
        self.assertEqual(history.search("unknown", "approvals","mapping","","")["latest"], None)
        self.assertFalse(history.search("one", "pricing","mapping","","")["evidence"])
        self.assertFalse(history.search("one","approvals","mapping","",a["id"])["recurring"])

    def test_concurrent_saves_retries_and_corrections(self):
        calls = [record("Approval stalled.") for _ in range(8)]
        with ThreadPoolExecutor(max_workers=4) as threads:
            list(threads.map(lambda c:history.save("example", c), calls * 2))
        calls[0]["turns"][0]["text"] = "Payment cleared."
        history.save("example", calls[0])
        self.assertEqual(history.search("example","approval","mapping","","")["recurring"], {"approval":7})

    def test_invalid_key_or_citation_never_persists(self):
        for key in ("", "../escape", "/absolute"):
            with self.assertRaises(ValueError):
                history.save(key, record("text"))
        call = record("text")
        call["need"] = 100
        with self.assertRaises(ValueError):
            history.save("one", call)
        self.assertFalse(history.search("one", "text", "mapping","","")["latest"])


@unittest.skipUnless(os.getenv("BELFORT_TEST_LOCAL_MODEL") == "1", "requires the running local model")
class HistoryModelReplay(unittest.IsolatedAsyncioTestCase):
    async def test_saved_calls_reopen_with_scoped_questions_in_both_modes(self):
        from aiohttp.test_utils import TestClient, TestServer
        import server
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ, BELFORT_HISTORY_DIR=root):
            async with TestClient(TestServer(server.app())) as writer:
                with patch.object(server, "PORT", writer.port):
                    origin = {"Origin": f"http://127.0.0.1:{writer.port}"}
                    for key, text, day in [("alpha","Finance holds approvals until a director signs.","2026-01-01"),
                                           ("alpha","Approval delays happen before the director signs.","2026-01-02"),
                                           ("beta","Approvals require a purple stamp from a clerk.","2026-01-02")]:
                        resp = await writer.post("/api/history/save", json={**record(text,day),"customer":key},headers=origin)
                        self.assertEqual(await resp.json(), {"saved":True})
            async with TestClient(TestServer(server.app())) as reader:
                with patch.object(server, "PORT", reader.port):
                    origin = {"Origin": f"http://127.0.0.1:{reader.port}"}
                    data = {"customer":"alpha","topic":"We still have approval delays.","stage":"pilot"}
                    hits = await (await reader.post("/api/history/lookup",json=data,headers=origin)).json()
                    self.assertEqual(hits["recurring"]["approval"],2)
                    self.assertEqual(len(hits["evidence"]),2)
                    self.assertTrue(hits["helpful"])
                    for mode in ("discovery","mapping"):
                        body = dict(data,mode=mode,turns=[{"id":1,"source":"Meeting audio",
                            "text":"We still have approval delays. The coordinator submits each invoice."}])
                        out = await (await reader.post("/api/analyze",json=body,headers=origin)).json()
                        self.assertEqual(out.get("history_source"),[hits["evidence"][0]["call"],1],out)
                        self.assertNotIn("purple",str(out))
                        self.assertTrue(out["history_question"])
                        if mode == "mapping":
                            self.assertNotIn("director",str(out["map"]).lower())
                        print(mode, out["history_question"])

class ContextPackTest(unittest.TestCase):
    def test_scoped_pack_review_and_legacy_records(self):
        old = record("The planner selects a carrier.")
        row = dict(id=2, source="Meeting audio", text="Correct. The planner owns the decision.")
        change = dict(step=1,label="planner · selects carrier",quote=2,status="Confirmed")
        graph = dict(nodes=[dict(id=1,turn=1,label="selects carrier",role="planner",kind="decision")],edges=[])
        call = {**old, "turns":[old["turns"][0],row],"map":graph,"reviews":[change],"pack":{"decision":1}}
        last = history.lookup([history.reviewed(call)], "", "mapping", "")["latest"]
        self.assertEqual(last["pack"]["decision"]["id"],1)
        self.assertEqual(last["reviews"][0]["text"],row["text"])
        self.assertEqual(last["map"],graph)
        self.assertEqual(history.lookup([old], "", "mapping", "")["latest"]["pack"],{})
        with self.assertRaises(ValueError):
            history.reviewed({**call, "turns":[call["turns"][0],{**row,"source":"Rep microphone"}]})
        with self.assertRaises(ValueError):
            history.reviewed({**call, "pack":{"decision":999}})

    def test_questions_and_sample_evidence_stay_in_scope(self):
        import ai_brain
        def row(i, text, source="Meeting audio"):
            return dict(id=i,source=source,text=text)
        first = [row(1, "Our trucks wait at dispatch.")]
        self.assertNotIn("invoice", ai_brain.playbook(first))
        self.assertNotIn("sample",ai_brain.pack_citations({"sample":1},first))
        rows = first+[row(2,"Could you send a sheet for the demo?", "Rep microphone"),
                      row(3,"I will send a redacted sheet."),row(4,"For the demo, show which loads need a carrier.")]
        refs = ai_brain.pack_citations({}, rows)
        self.assertEqual(refs, {"sample":2,"input":3,"owner":3,"outcome":4})
        refused = ai_brain.pack_citations({"owner":3,"input":3}, rows+[row(5,"Correction: we cannot send that sheet.")])
        self.assertNotIn("owner",refused)
        self.assertNotIn("input",ai_brain.pack_citations({},[row(1,"I will send the invoice.")]))
