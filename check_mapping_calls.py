"""Replay synthetic calls against the running preview and its configured local model."""
import json
import sys
from urllib.request import Request, urlopen

APPROVAL = "The manager approves the order."
ROUTES = "After the manager approves, the order goes to Finance for payment and to Operations for shipment."
UNCLEAR = "I don't know whether both happen independently or only one happens."
BOTH = "After approval, Finance pays the vendor and Operations ships the goods. Both activities happen independently."
ORDER = "Finance pays first. Only after Finance pays does Operations ship the goods."

CASES = {
    "open": [APPROVAL, ROUTES + " " + UNCLEAR],
    "parallel": [APPROVAL, BOTH],
    "ordered": [APPROVAL, "After approval, Finance pays the vendor. Operations ships only after Finance pays."],
    "correction": [APPROVAL, BOTH, "Correction: Finance and Operations do not work independently. " + ORDER],
    "question": [("Rep microphone", "Does Finance pay? Does Operations ship in parallel?")],
    "mixed": ["Finance pays the vendor. Does Operations also ship the goods?"],
    "loop": ["The requester submits a purchase request to the manager.",
             "The manager reviews the submitted request and decides whether to approve or reject it.",
             "If approved, Finance pays the vendor.",
             "If rejected, the requester revises the request and sends it back to the manager for the same review."],
}
live_split = [APPROVAL, "After approval, finance pays the vendor and operations ships the goods.",
              "Both activities happen independently."]
CASES["meet_handoff"] = live_split + [
    "Correction: finance and operations do not work independently. Finance pays first. Only after finance pays does operations ship the goods."
]
CASES["stream_parallel"] = live_split
CASES["stream_correction"] = live_split + [
    "Correction.", "Finance and operations do not work independently.",
    "Finance pays first. Only after finance pays does operations ship the goods."
]



def replay(name, lines, base):
    turns = []
    for i, line in enumerate(lines, 1):
        source, text = line if isinstance(line, tuple) else ("Meeting audio", line)
        turns.append(dict(id=i, source=source, text=text))
    if name == "open":
        # Reordering JSON fields or rows must not change the process evidence.
        turns = [dict(text=t["text"], id=t["id"], source=t["source"]) for t in reversed(turns)]
    request = Request(base + "/api/analyze", data=json.dumps(dict(mode="mapping", turns=turns)).encode(),
                      headers={"Content-Type":"application/json", "Origin":base})
    with urlopen(request, timeout=180) as response:
        result = json.load(response)
    graph = result["map"]
    nodes = graph["nodes"]
    by_id = {n["id"]: n for n in nodes}
    roles = [n["role"].lower() for n in nodes]
    edges = {(by_id[e["from"]]["role"].lower(), by_id[e["to"]]["role"].lower()) for e in graph["edges"]}
    gates = {n["gateway"] for n in nodes if n.get("gateway")}
    print(name, [(n["role"], n["label"], n.get("gateway")) for n in nodes], sorted(edges), flush=True)
    if name == "question":
        assert not nodes
    elif name == "mixed":
        assert roles == ["finance"] and not graph["edges"]
    elif name == "loop":
        assert gates == {"exclusive"} and ("requester","manager") in edges and ("manager","requester") in edges
        assert any(by_id[e["from"]]["turn"] == 4 and by_id[e["to"]]["turn"] == 2 for e in graph["edges"])
    else:
        assert sorted(roles) == ["finance","manager","operations"]
        if name in ("ordered","correction","stream_correction","meet_handoff"):
            assert edges == {("manager","finance"),("finance","operations")} and not gates
            assert result["action"] == 0
            if name == "meet_handoff":
                citations = {(by_id[e["from"]]["role"].lower(), by_id[e["to"]]["role"].lower()):e["turn"]
                             for e in graph["edges"]}
                assert citations == {("manager","finance"):2, ("finance","operations"):4}
                assert result["question"].endswith("?") and "sequence" not in result["question"].lower()
        else:
            assert gates == ({"parallel"} if name in ("parallel","stream_parallel") else {"unknown"})
            assert edges == {("manager","finance"),("manager","operations")}
            if name == "open":
                assert result["question"].endswith("?") and not result["need"] and not result["action"]


if __name__ == "__main__":
    failed = []
    for case in sys.argv[1:] or CASES:
        try:
            replay(case, CASES[case], "http://127.0.0.1:8747")
        except (AssertionError, OSError, KeyError) as error:
            failed.append(case)
            print("FAIL", case, str(error), flush=True)
    print("Failed cases:", failed)
    sys.exit(bool(failed))
