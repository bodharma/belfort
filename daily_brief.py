"""Write a local Markdown comparison for each customer with reviewed calls on a given day."""
import argparse
import asyncio
import logging
import re
from datetime import date, datetime, timedelta

from history import customer_folder, library_path, lookup, saved_calls, write_atomic


def plain(value):
    # Keep transcript text literal in both GitHub and Obsidian.
    return re.sub(r"([^\w\s])", r"\\\1", " ".join(value.split()))


def citation(call_id, turn):
    return f"[Turn {turn}](../{call_id}.json)"


def write_brief(customer, day):
    directory = customer_folder(customer)
    calls = [call for call in saved_calls(directory)
             if datetime.fromisoformat(call["date"]).astimezone().date() <= day]
    if not calls:
        return None
    latest = lookup(calls, "", "", "")["latest"]
    if datetime.fromisoformat(latest["date"]).astimezone().date() != day:
        return None
    need = latest["need"]
    lines = [f"# {customer} · {day}", "", f"Last reviewed call · {latest['mode']}"]
    if latest["stage"]:
        lines[-1] += " · " + plain(latest["stage"])
    if need:
        lines.extend(["", "## Customer need", "", plain(need["text"]) + " " + citation(latest["id"], need["id"])])
        older = [call for call in calls if call["id"] != latest["id"]]
        comparison = lookup(older, need["text"][:1600], latest["mode"], latest["stage"])
        lines.extend(["", "## Earlier calls on the same topic", ""])
        for hit in comparison["evidence"]:
            lines.append(f"- {hit['date'][:10]} · {hit['mode']} · “{plain(hit['quote'])}” "
                         + citation(hit["call"], hit["turn"]))
        if not comparison["evidence"]:
            lines.append("No matching earlier customer quote.")
    else:
        lines.extend(["", "Customer need is open."])
    for label, field in (("Latest commitment", latest["action"]), ("Next question", latest["next"])):
        if field:
            value = (plain(field["text"]) + " " + citation(latest["id"], field["id"])
                     if isinstance(field, dict) else plain(field))
            lines.extend(["", f"**{label}** — {value}"])
    folder = directory / "briefs"
    if folder.is_symlink():
        raise ValueError("Invalid briefs folder.")
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / f"{day}.md"
    content = "\n".join(lines) + "\n"
    if target.is_symlink():
        raise ValueError("Invalid brief file.")
    if not target.exists() or target.read_text(encoding="utf-8") != content:
        write_atomic(target, content)
    return target


def write_day(day):
    failed = 0
    for folder in library_path().glob("customer-*.calls"):
        if not folder.is_dir() or folder.is_symlink():
            continue
        customer = folder.name[len("customer-"):-len(".calls")]
        try:
            write_brief(customer, day)
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            failed += 1
    if not failed and any(library_path().glob("customer-*.calls")):
        from team_knowledge import write_report
        try:
            write_report(day)
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            failed += 1
    if failed:
        logging.warning("Daily brief failed for %d local customer folders.", failed)
    return failed


async def daily_worker(stop, today=date.today, write=write_day):
    day = today() - timedelta(days=1)
    while not stop.is_set():
        while day < today() and not stop.is_set():
            failures = await asyncio.to_thread(write, day)
            if failures and day == today() - timedelta(days=1):
                break
            day += timedelta(days=1)
        try:
            await asyncio.wait_for(stop.wait(), timeout=900)
        except TimeoutError:
            pass


async def run_with_server(app):
    stop = asyncio.Event()
    task = asyncio.create_task(daily_worker(stop))
    try:
        yield
    finally:
        stop.set()
        await task


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today() - timedelta(days=1),
                        help="local calendar date (default: yesterday)")
    args = parser.parse_args()
    raise SystemExit(bool(write_day(args.date)))
