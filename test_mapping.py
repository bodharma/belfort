import unittest

from mapping import factual_turn_ids, mark_branches, parse_map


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

    def test_open_owner_and_no_inferred_connections(self):
        graph = parse_map({"nodes":[{"id":1,"label":"Log request","turn":1}], "edges":[]}, {1})
        self.assertEqual(graph["nodes"][0]["role"], "")
        self.assertEqual(graph["edges"], [])
        with self.assertRaises(ValueError):
            parse_map({"nodes":[]}, set())

    def test_drawn_branches_follow_the_validated_connections(self):
        graph = {"nodes":[{"id":1,"kind":"task"},{"id":2,"kind":"decision"},{"id":3,"kind":"decision"}],
                 "edges":[{"from":1,"to":2},{"from":1,"to":3},{"from":2,"to":1}]}
        mark_branches(graph)
        self.assertEqual([n["kind"] for n in graph["nodes"]], ["decision", "task", "task"])

    def test_pure_questions_do_not_ground_steps(self):
        turns = [{"id":1,"text":"Does the manager approve?"},
                 {"id":2,"text":"Finance pays. Who checks it?"}]
        self.assertEqual(factual_turn_ids(turns), {2})
