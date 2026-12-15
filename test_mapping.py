import unittest

from mapping import apply_gateways, branch_points, factual_turn_ids, parse_map, recover_tasks, routing_rule, workflow_evidence


class ProcessMapTest(unittest.TestCase):
    def test_decision_outcomes_and_return_edge_retain_evidence(self):
        nodes = [{"id": i, "turn": 1, "role": role, "label": label, "kind": kind}
                 for i, role, label, kind in [(1,"Requester","Submit","task"),
                        (2,"Manager","Review","decision"), (3,"Finance","Pay","task")]]
        edges = [{"from": 1, "to": 2, "turn": 1, "label":"then"},
                 {"from": 2, "to": 3, "turn": 2, "label":"approved"},
                 {"from": 2, "to": 1, "turn": 3, "label":"rejected"}]
        dirty = {"nodes": nodes + [nodes[0], dict(nodes[0], id=4, turn=9)],
                 "edges": edges + [edges[0], dict(edges[0], to=77), dict(edges[0], turn=True)]}
        self.assertEqual(parse_map(dirty, {1,2,3}), {"nodes":nodes, "edges":edges})

    def test_sales_sample_and_map_feedback_are_not_operating_steps(self):
        rows = [{"id":i,"text":t} for i,t in enumerate([
            "Dispatch sends the manifest to the carrier each morning.",
            "I will send a redacted dispatch sheet.",
            "For that sheet, show which loads need an outside carrier.",
            "Yes, the planner decides.",
            "The carrier must have a refrigerated truck.",
            "If the carrier is unavailable, the planner contacts dispatch."], 1)]
        self.assertEqual([r["id"] for r in workflow_evidence(rows)], [1,6])

    def test_open_owner_and_no_inferred_connections(self):
        graph = parse_map({"nodes":[{"id":1,"label":"Log request","turn":1}], "edges":[]}, {1})
        self.assertEqual(graph["nodes"][0]["role"], "")
        self.assertEqual(graph["edges"], [])
        with self.assertRaises(ValueError):
            parse_map({"nodes":[]}, set())

    def test_split_requires_a_cited_routing_rule(self):
        for text, expected in [
            ("Both act independently.", "parallel"),
            ("Only one acts.", "exclusive"),
            ("We don't know whether both act independently.", "unknown"),
            ("Finance and Service receive the order.", "unknown"),
        ]:
            with self.subTest(text=text):
                graph = {"nodes":[{"id":i, "label":str(i), "turn":i} for i in (1, 2, 3)],
                         "edges":[{"from":1,"to":2,"turn":2},{"from":1,"to":3,"turn":2}]}
                question = apply_gateways(graph, branch_points(graph), [
                    {"id":2, "text":text}, {"id":4, "text":"An unrelated process runs in parallel."}
                ])
                self.assertEqual(graph["nodes"][0]["gateway"], expected)
                self.assertEqual(bool(question), expected == "unknown")
                self.assertEqual(graph["nodes"][0].get("gatewayTurn"), None if text.startswith("Finance and") else 2)
                self.assertNotIn("gateway", graph["nodes"][1])

    def test_pure_questions_do_not_ground_steps(self):
        turns = [{"id":1,"text":"Does the manager approve?"},
                 {"id":2,"text":"Finance pays. Who checks it?"}]
        self.assertEqual(factual_turn_ids(turns), {2})

    def test_questions_negation_and_optional_paths_do_not_confirm_a_gateway(self):
        for line in ["They are not independent; they never work in parallel.",
                     "Only one or both teams might act.", "They don't run in parallel."]:
            self.assertEqual(routing_rule(line), "unknown")
        turns = [{"id":1, "text":"Finance pays. Does Shipping ship in parallel?"},
                 {"id":2, "text":"I don't know whether both happen."},
                 {"id":3, "text":"Does either team act"}]
        self.assertEqual(workflow_evidence(turns), [{"id":1, "text":"Finance pays."}])

    def test_conditions_and_assertions_survive_a_hedged_tail(self):
        rows = workflow_evidence([
            {"id":1, "text":"When the manager approves, Finance pays, but I don't know who ships."},
            {"id":2, "text":"Finance pays, but does Operations ship?"},
            {"id":3, "text":"When does Operations ship"}
        ])
        self.assertEqual([r["text"] for r in rows], ["When the manager approves, Finance pays", "Finance pays"])

    def test_later_scoped_clarification_is_cited(self):
        for line, gateway, turn in [
            ("Finance and Service work independently.", "parallel", 3),
            ("They don't work in parallel.", "unknown", 3),
            ("Do they work in parallel?", "exclusive", 2),
            ("An unrelated queue runs in parallel.", "exclusive", 2),
        ]:
            with self.subTest(line=line):
                graph = {"nodes":[{"id":i, "label":role, "role":role, "turn":2}
                                  for i,role in [(1,"Manager"),(2,"Finance"),(3,"Service")]],
                         "edges":[{"from":1,"to":2,"turn":2},{"from":1,"to":3,"turn":2}]}
                apply_gateways(graph, branch_points(graph), [
                    {"id":2,"text":"Only one team acts."},{"id":3,"text":line}
                ])
                self.assertEqual((graph["nodes"][0]["gateway"], graph["nodes"][0]["gatewayTurn"]),
                                 (gateway, turn))

    def test_single_task_recovery_uses_the_cited_assertion(self):
        rows = [{"id":6, "text":"Finance pays the vendor."}]
        reply = {"nodes":[{"source":6, "actor":"Finance", "label":"Finance pays the vendor."},
                          {"turn":6, "role":"Operations", "label":"packs the goods"},
                          {"turn":7, "role":"Finance", "label":"pays"}]}
        self.assertEqual(recover_tasks(reply, rows), [
            {"id":1, "turn":6, "role":"Finance", "label":"pays the vendor", "kind":"task"}
        ])


    def test_isolated_stream_qualifiers_are_routing_evidence_only(self):
        from mapping import promised_action
        turns = [{"id":i, "text":text} for i,text in enumerate([
            "The manager approves.", "Finance pays and Operations ships.",
            "Both activities happen independently.", "Correction.",
            "Finance and Operations do not work independently.",
            "Finance pays first. Only after Finance pays does Operations ship.",
            "I will send the minutes after this call."
        ], 1)]
        rows = workflow_evidence(turns)
        self.assertEqual([r["id"] for r in rows], [1,2,6,7])
        self.assertEqual(promised_action(6, rows), 0)
        self.assertEqual(promised_action(7, rows), 7)
        graph = {"nodes":[{"id":i, "label":role,"turn":min(i,2),"role":role}
                          for i,role in [(1,"Manager"),(2,"Finance"),(3,"Operations")]],
                 "edges":[{"from":1,"to":2,"turn":2},{"from":1,"to":3,"turn":2}]}
        apply_gateways(graph, branch_points(graph), turns[:3])
        self.assertEqual(graph["nodes"][0]["gatewayTurn"], 3)
        self.assertEqual(graph["nodes"][0]["gateway"], "parallel")


class HandoffEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.graph = {"nodes":[{"id":i, "role":r, "label":a} for i,r,a in [
            (1,"Manager","approves a purchase"),(2,"Finance","pays vendor"),(3,"Operations","ships goods")
        ]], "edges":[{"from":1,"to":2,"turn":4},{"from":2,"to":3,"turn":4}]}

    def test_only_direct_positive_handoff_replaces_weak_source(self):
        from mapping import prefer_direct_citations
        rows = [{"id":2,"text":"After approval, Finance pays the vendor."},
                {"id":3,"text":"After approval, Finance does not pay the vendor."},
                {"id":4,"text":"Only after Finance pays does Operations ship goods."}]
        prefer_direct_citations(self.graph, rows)
        self.assertEqual([e["turn"] for e in self.graph["edges"]], [2,4])
        self.graph["edges"][0]["turn"] = 4
        self.graph["nodes"].append({"id":8,"role":"Legal","label":"approves documents"})
        prefer_direct_citations(self.graph, rows)
        self.assertEqual(self.graph["edges"][0]["turn"], 4)

    def test_answered_sequence_and_unanswered_exception(self):
        from mapping import next_map_question
        q = "What is the sequence of Finance and Operations?"
        self.assertIn("take over from Operations", next_map_question(self.graph, q))
        exception = "What is the sequence for Finance and Operations if payment fails?"
        self.assertEqual(next_map_question(self.graph, exception), exception)
        self.graph["nodes"][1]["gateway"] = "unknown"
        self.assertEqual(next_map_question(self.graph, q), q)


class MappingEndpointTest(unittest.IsolatedAsyncioTestCase):
    async def test_duplicate_turn_ids_are_rejected_before_model_access(self):
        from aiohttp.test_utils import TestClient, TestServer
        from server import PORT, app
        row = {"id":1, "source":"Meeting audio", "text":"Finance pays."}
        headers = {"Host":f"127.0.0.1:{PORT}", "Origin":f"http://127.0.0.1:{PORT}"}
        async with TestClient(TestServer(app())) as client:
            response = await client.post("/api/analyze", headers=headers, json={"mode":"mapping","turns":[row,row]})
            self.assertEqual(response.status, 400)
