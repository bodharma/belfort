"""Customer-scoped retrieval over reviewed calls. Only transcript quotes are evidence."""
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import mapping


STOP = set("""a about after again all also an and any are as ask at be been before both but by
can call could customer did do does for from get got had has have how i if in into is it its like
me meeting more my now of on one or our out really said say so some still than that the their
them then there these they this to up us was we well were what when where which who will with
would yeah yes you your tell just talk talking happens happened thanks thank please today""".split())


def customer_key(value):
    if not isinstance(value, str):
        raise ValueError("Enter a customer ID.")
    key = unicodedata.normalize("NFKC", value).strip().casefold()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._@-]{0,95}", key):
        raise ValueError("Use a customer ID or domain with letters, numbers, dots, @, dashes or underscores.")
    return key


def words(text):
    result = {}
    for word in re.findall(r"[^\W_]+", text.casefold()):
        if len(word) < 3 or word in STOP:
            continue
        key = word[:-1] if len(word) > 4 and word.endswith("s") and not word.endswith("ss") else word
        result.setdefault(key, word)
    return result


def short(value, limit):
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError("Invalid call text.")
    return value.strip()


PACK_FIELDS = ("decision", "constraint", "sample", "owner", "input", "outcome")


def supports_field(key, row):
    if key == "sample":
        return True
    if row["text"].rstrip().endswith("?"):
        return False
    return row["source"] == "Meeting audio" or (key == "owner" and bool(mapping.COMMITMENT.search(row["text"])))


def pack_record(data, turns):
    ids = {row["id"] for row in turns}
    refs = data.get("pack", {})
    if not isinstance(refs, dict) or any(
        key not in PACK_FIELDS or type(ref) is not int or ref not in ids or not supports_field(key, turns[ref-1])
        for key, ref in refs.items()
    ):
        raise ValueError("Invalid context pack citation.")
    graph = data.get("map")
    if graph is not None:
        if not isinstance(graph, dict):
            raise ValueError("Invalid process map.")
        parsed = mapping.parse_map(graph, ids)
        if len(parsed["nodes"]) != len(graph["nodes"]) or len(parsed["edges"]) != len(graph["edges"]):
            raise ValueError("Invalid process map evidence.")
        by_id = {n["id"]: n for n in graph["nodes"]}
        for node in parsed["nodes"]:
            original = by_id[node["id"]]
            gateway = original.get("gateway")
            if gateway in ("exclusive", "parallel", "unknown"):
                node["gateway"] = gateway
                ref = original.get("gatewayTurn")
                if type(ref) is int and ref in ids:
                    node["gatewayTurn"] = ref
        graph = parsed
    reviews = data.get("reviews", [])
    if not isinstance(reviews, list) or len(reviews) > len(turns):
        raise ValueError("Invalid map reviews.")
    checked = []
    for review in reviews:
        if not isinstance(review, dict) or review.get("status") not in ("Confirmed", "Corrected"):
            raise ValueError("Invalid map review.")
        step, quote = review.get("step"), review.get("quote")
        if (type(step) is not int or type(quote) is not int or step not in ids or quote not in ids
                or quote < step or turns[quote-1]["source"] != "Meeting audio"):
            raise ValueError("Select the customer reply that supports this review.")
        checked.append({"step": step, "label": short(review.get("label"), 180), "quote": quote, "status": review["status"]})
    return {"pack": refs, "map": graph, "reviews": checked}


def reviewed(data):
    call_id = str(UUID(short(data.get("id"), 36)))
    mode = data.get("mode")
    if mode not in ("discovery", "mapping"):
        raise ValueError("Invalid call type.")
    date = datetime.fromisoformat(short(data.get("date"), 40))
    if date.tzinfo is None:
        raise ValueError("Call date needs a timezone.")
    rows = data.get("turns")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ValueError("Expected 1–5000 turns.")
    turns = []
    for i, t in enumerate(rows, 1):
        if not isinstance(t, dict) or type(t.get("id")) is not int or t["id"] != i or t.get("source") not in ("Meeting audio", "Rep microphone"):
            raise ValueError("Invalid transcript turn.")
        turns.append({"id": i, "source": t["source"], "text": short(t.get("text"), 16000)})
    refs = {}
    for field in ("need", "action"):
        ref = data.get(field, 0)
        if type(ref) is not int or not 0 <= ref <= len(rows):
            raise ValueError("Invalid handoff citation.")
        refs[field] = ref
    feedback = data.get("helpful", [])
    if not isinstance(feedback, list) or len(feedback) > 64:
        raise ValueError("Invalid question feedback.")
    signals = []
    for item in feedback:
        if not isinstance(item, dict):
            raise ValueError("Invalid helpful question.")
        signals.append({"question": short(item.get("question"), 500), "topic": short(item.get("topic"), 1600)})
    exposures = data.get("exposures", [])
    if not isinstance(exposures, list) or len(exposures) > 256:
        raise ValueError("Invalid question measurements.")
    measured = {}
    for item in exposures:
        if not isinstance(item, dict) or any(type(item.get(k)) is not bool for k in ("asked","useful","company")):
            raise ValueError("Invalid question measurement.")
        q = short(item.get("question"), 500)
        if q:
            measured[q.casefold()] = dict(question=q,topic=short(item.get("topic",""),1600),
                                          **{k:item[k] for k in ("asked","useful","company")})
    return {"exposures":list(measured.values()), "id": call_id, "date": date.astimezone(timezone.utc).isoformat(), "mode": mode, "stage": short(data.get("stage", ""), 80),
            "turns": turns, **refs, "next": short(data.get("next", ""), 500),
            "helpful": signals, **pack_record(data, turns)}


def lookup(calls, query, mode, stage):
    """Rank customer quotes, count independent calls, and pass scoped rep feedback."""
    keys = words(query)
    latest = max(calls, key=lambda c: (c["date"], c["id"]), default=None)
    summary = None
    if latest:
        summary = {k: latest[k] for k in ("id", "date", "mode", "stage", "next")}
        summary["pack"] = {key: latest["turns"][ref-1] for key, ref in latest.get("pack", {}).items()}
        summary["map"] = latest.get("map")
        summary["reviews"] = [{**item, "text": latest["turns"][item["quote"]-1]["text"]}
                              for item in latest.get("reviews", [])]
        for field in ("need", "action"):
            ref = latest[field]
            summary[field] = latest["turns"][ref-1] if ref else None
    if not keys:
        return {"latest": summary, "evidence": [], "topics": [], "recurring": {}, "helpful": []}
    matches, counts = [], Counter()
    for call in calls:
        topics = set()
        for row in call["turns"]:
            if row["source"] != "Meeting audio" or row["text"].rstrip().endswith("?"):
                continue
            overlap = keys.keys() & words(row["text"]).keys()
            if not overlap:
                continue
            topics.update(overlap)
            hit = {"call": call["id"], "date": call["date"], "mode": call["mode"], "stage": call["stage"],
                   "turn": row["id"], "quote": row["text"][:1500]}
            score = (len(overlap), bool(stage and call["stage"].casefold() == stage.casefold()),
                     mode == call["mode"], row["id"] == call["need"], call["date"])
            matches.append((score, hit, overlap, call["helpful"]))
        counts.update(topics)
    matches.sort(key=lambda item: item[0], reverse=True)
    evidence, helpful, seen = [], [], set()
    for _, hit, overlap, feedback in matches:
        if hit["call"] in seen:
            continue
        seen.add(hit["call"])
        hit["topics"] = [keys[k] for k in keys if k in overlap]
        evidence.append(hit)
        helpful.extend(item["question"] for item in feedback if words(item["topic"]).keys() & overlap)
        if len(evidence) == 3:
            break
    return {"latest": summary, "evidence": evidence, "topics": list(keys.values())[:8],
            "recurring": {keys[k]: n for k,n in counts.most_common(5) if n > 1},
            "helpful": list(dict.fromkeys(helpful))[:3]}


def library_path():
    return Path(os.environ.get("BELFORT_HISTORY_DIR", "~/.belfort/history")).expanduser()


def customer_folder(customer):
    directory = library_path() / ("customer-" + customer_key(customer) + ".calls")
    if directory.is_symlink():
        raise ValueError("Invalid customer folder.")
    return directory


def save(customer, record):
    directory = customer_folder(customer)
    record = reviewed(record)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    destination = directory / (record["id"] + ".json")
    write_atomic(destination, json.dumps(record, ensure_ascii=False))


def write_atomic(destination, content):
    with tempfile.NamedTemporaryFile(mode="w", dir=destination.parent, delete=False, encoding="utf-8") as temp:
        try:
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            os.replace(temp.name, destination)
        finally:
            if os.path.exists(temp.name):
                os.unlink(temp.name)


def saved_calls(directory, exclude=None):
    calls = []
    for path in directory.glob("*.json"):
        if path.stem != exclude and not path.is_symlink():
            with path.open(encoding="utf-8") as file:
                calls.append(json.load(file))
    return calls


def search(customer, query, mode, stage, exclude):
    return lookup(saved_calls(customer_folder(customer), exclude), query, mode, stage)
