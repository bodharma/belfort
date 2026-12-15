"""Approved Markdown passages and team-wide discovery patterns."""

import json
import os
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from history import library_path, saved_calls, short, words, write_atomic


def knowledge_dir():
    root = Path(
        os.environ.get("BELFORT_KNOWLEDGE_DIR", library_path() / "knowledge")
    ).expanduser()
    meetings = meetings_dir().resolve()
    docs = root.resolve()
    if (
        docs.is_relative_to(meetings)
        or meetings.is_relative_to(docs)
        or library_path().resolve().is_relative_to(docs)
    ):
        raise OSError("Keep shared documents and account history in separate folders.")
    if any(p.startswith("customer-") and p.endswith(".calls") for p in docs.parts):
        raise OSError("Account call folders cannot be shared documents.")
    return root


def meetings_dir():
    return Path(
        os.environ.get("BELFORT_MEETINGS_DIR", library_path() / "meetings")
    ).expanduser()


def sections(path):
    heading, line, body, fence = path.stem, 1, [], None
    for number, text in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        fence_mark = re.match(r"^\s*(`{3,}|~{3,})", text)
        if fence_mark:
            mark = fence_mark[1][0]
            if fence is None or fence == mark:
                fence = None if fence else mark
            continue
        if fence:
            continue
        header = re.match(r"^#{1,6}\s+(.+)", text)
        if header:
            if body:
                yield heading, line, body
            heading, line, body = header[1].strip(), number, []
        elif text.strip():
            body.append((number, text.strip()))
    if body:
        yield heading, line, body


def tokens(text):
    result = words(text)
    for term in re.findall(r"(?<!\w)[A-Z]{2}(?!\w)", text):
        result.setdefault(term.lower(), term)
    return result


def approved_files():
    root = knowledge_dir()
    if "BELFORT_KNOWLEDGE_DIR" in os.environ and not root.is_dir():
        raise OSError("Knowledge library unavailable")
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if (
            any(part.startswith(".") for part in rel.parts)
            or path.is_symlink()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            continue
        yield path, rel


def search(topic, mode, stage):
    keys = tokens(short(topic, 1600))
    hits = defaultdict(list)
    for path, rel in approved_files() if keys else ():
        for title, _, body in sections(path):
            heading_keys = tokens(title + " " + path.stem)
            question = next(
                (s.removeprefix("- ").strip() for _, s in body if s.endswith("?")), ""
            )
            for number, passage in body:
                if passage.endswith("?"):
                    continue
                passage_keys = tokens(passage)
                matched = keys.keys() & (heading_keys.keys() | passage_keys.keys())
                for term in matched:
                    score = (
                        term in heading_keys,
                        len(keys.keys() & passage_keys.keys()),
                        -number,
                    )
                    hits[term].append(
                        (
                            score,
                            {
                                "document": rel.as_posix(),
                                "section": title,
                                "line": number,
                                "quote": passage[:1600],
                                "question": question[:500],
                            },
                        )
                    )
    report = latest_report()
    trends = {
        (r["topic"], r["mode"], r["stage"].casefold()): r
        for r in report.get("patterns", [])
    }
    ranked = sorted(keys, key=lambda k: (not bool(hits[k]), -len(k)))
    result = []
    for key in ranked[:10]:
        sources, seen = [], set()
        for _, hit in sorted(hits[key], key=lambda entry: entry[0], reverse=True):
            identity = (hit["document"], hit["section"])
            if identity not in seen:
                sources.append(hit)
                seen.add(identity)
            if len(sources) == 3:
                break
        trend = trends.get((key, mode, stage.casefold()))
        if trend and sources:
            # Only reuse questions explicitly published in company knowledge.
            scores = {q["question"]: q for q in trend["questions"]}
            sources.sort(
                key=lambda s: question_score(scores.get(s["question"])), reverse=True
            )
        result.append(
            {
                "topic": keys[key],
                "sources": sources,
                "calls": trend["calls"] if trend else 0,
            }
        )
    result.sort(key=lambda item: (bool(item["sources"]), item["calls"]), reverse=True)
    return {"topics": result}


def question_score(metrics):
    if not metrics:
        return 0.5
    return (metrics["useful"] + 1) / (metrics["shown"] + 2)


def latest_report():
    folder = library_path() / "team-briefs"
    for path in sorted(folder.glob("????-??-??.json"), reverse=True):
        if not path.is_symlink() and path.stem <= date.today().isoformat():
            return json.loads(path.read_text(encoding="utf-8"))
    return {}


def approved_questions():
    allowed = set()
    for path, _ in approved_files():
        for _, _, lines in sections(path):
            allowed.update(
                s.removeprefix("- ").strip()[:500] for _, s in lines if s.endswith("?")
            )
    return allowed


def team_report(day):
    """Two equal seven-day windows. Historical calls without exposure data stay unscored."""
    allowed = approved_questions()
    counts = defaultdict(
        lambda: {"calls": 0, "customers": Counter(), "questions": defaultdict(Counter)}
    )
    periods = [Counter(), Counter()]
    start = day - timedelta(days=13)
    for folder in library_path().glob("customer-*.calls"):
        if folder.is_symlink() or not folder.is_dir():
            continue
        for call in saved_calls(folder):
            when = datetime.fromisoformat(call["date"]).astimezone().date()
            if not start <= when <= day:
                continue
            current = when > day - timedelta(days=7)
            period = periods[int(current)]
            shown = call.get("exposures", [])
            for item in shown:
                period.update(
                    shown=1, asked=int(item["asked"]), useful=int(item["useful"])
                )
            if not current:
                continue
            keys = set()
            for row in call["turns"]:
                if row["source"] == "Meeting audio":
                    keys.update(tokens(row["text"]))
            for key in keys:
                group = counts[key, call["mode"], call["stage"].casefold()]
                group["calls"] += 1
                group["customers"][folder.name[len("customer-") : -len(".calls")]] += 1
                for item in shown:
                    if (
                        key in tokens(item["topic"])
                        and item["company"]
                        and item["question"] in allowed
                    ):
                        group["questions"][item["question"]].update(
                            shown=1, useful=int(item["useful"])
                        )
    patterns = []
    for (topic, mode, stage), group in sorted(counts.items()):
        if group["calls"] < 2:
            continue
        patterns.append(
            dict(
                topic=topic,
                mode=mode,
                stage=stage,
                calls=group["calls"],
                customers=len(group["customers"]),
                by_customer=dict(group["customers"]),
                questions=[
                    dict(question=q, **metrics)
                    for q, metrics in group["questions"].items()
                ],
            )
        )
    patterns.sort(key=lambda r: (-r["customers"], -r["calls"], r["topic"]))
    return {
        "through": day.isoformat(),
        "previous": dict(periods[0]),
        "current": dict(periods[1]),
        "patterns": patterns,
    }


def write_report(day):
    report = team_report(day)
    dest = library_path() / "team-briefs"
    dest.mkdir(parents=True, exist_ok=True, mode=0o700)
    write_atomic(
        dest / (day.isoformat() + ".json"), json.dumps(report, ensure_ascii=False)
    )
