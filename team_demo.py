"""Run two rep workspaces against one local lake and a synthetic Google Calendar API."""

import asyncio
import os
import secrets
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from aiohttp import web

import daily_brief
import data_lake
import history

QUESTION = "Which temperature reading determines whether dispatch can release the load?"
RULE = (
    "Dispatch checks the recorded trailer temperature before releasing a chilled load."
)


def seed(now):
    root = history.library_path() / "knowledge"
    root.mkdir(parents=True)
    (root / "Dispatch guide.md").write_text(
        "# Cold chain\n" + RULE + "\n" + QUESTION + "\n", encoding="utf-8"
    )
    (root / "Transport policy.md").write_text(
        "# Perishable freight\nKeep perishable freight refrigerated throughout shipment.\n"
    )
    for account, quote in [
        (
            "freight.example",
            "We use a chilled truck to prevent fresh produce from rotting on the journey.",
        ),
        (
            "warehouse.example",
            "Our confidential refrigerated freight goes in a different truck.",
        ),
    ]:
        meetings = history.library_path() / "meetings" / account
        meetings.mkdir(parents=True)
        (meetings / "Previous dispatch review.md").write_text(
            "# Prior meeting\n" + quote + "\n"
        )
        bottleneck = (
            "Invoices sit unpaid while we wait for a manager to approve them."
            if account == "freight.example"
            else "Supplier bills are overdue because the supervisor takes days to sign off."
        )
        (meetings / "Payment delays.md").write_text(
            "# Accounts payable\n" + bottleneck + "\n"
        )
    for offset, customer, topic, useful in [
        (10, "warehouse.example", "Chilled loads wait for release.", False),
        (3, "warehouse.example", "Chilled loads wait for a temperature reading.", True),
        (1, "freight.example", "Our chilled loads wait at dispatch.", True),
    ]:
        history.save(
            customer,
            dict(
                id=str(uuid4()),
                date=(now - timedelta(days=offset)).isoformat(),
                mode="discovery",
                stage="Pilot",
                turns=[dict(id=1, source="Meeting audio", text=topic)],
                need=1,
                next="What changed since the last dispatch review?",
                exposures=[
                    dict(
                        question=QUESTION,
                        topic="chilled temperature",
                        asked=True,
                        useful=useful,
                        company=True,
                    )
                ],
            ),
        )
    daily_brief.write_day(now.astimezone().date() - timedelta(days=1))


def calendar_fixture():
    def event(key, rep, domain):
        now = datetime.now(timezone.utc)
        return {
            "id": key,
            "summary": "Dispatch follow-up · synthetic meeting",
            "start": {"dateTime": (now - timedelta(minutes=2)).isoformat()},
            "end": {"dateTime": (now + timedelta(hours=1)).isoformat()},
            "attendees": [
                {"email": rep + "@sales.example"},
                {"email": "planner@" + domain},
            ],
            "extendedProperties": {
                "shared": {"belfortType": "discovery", "belfortStage": "Pilot"}
            },
        }

    async def events(request):
        return web.json_response(
            {
                "items": [
                    event("rep-one", "rep1", "freight.example"),
                    event("rep-two", "rep2", "freight.example"),
                    event("other", "rep3", "warehouse.example"),
                ]
            }
        )

    app = web.Application()
    app.router.add_get("/calendar/v3/calendars/shared/events", events)
    return app


async def run():
    from contextlib import AsyncExitStack

    base = int(os.getenv("BELFORT_DEMO_BASE_PORT", "8761"))
    now = datetime.now(timezone.utc)
    with tempfile.TemporaryDirectory(prefix="belfort-team-demo-") as folder:
        # Never seed or forward a configured company library or real calendar.
        for key in list(os.environ):
            if key.startswith("BELFORT_") and key != "BELFORT_OPENROUTER_MODEL":
                del os.environ[key]
        os.environ.update(
            BELFORT_HISTORY_DIR=folder,
            BELFORT_LAKE_TOKEN=secrets.token_urlsafe(32),
            BELFORT_ARCHIVE_TOKEN=secrets.token_urlsafe(32),
            BELFORT_ARCHIVE_DIR=folder + "/index",
            BELFORT_ARCHIVE_PORT=str(base + 4),
            BELFORT_ARCHIVE_URL=f"http://127.0.0.1:{base+4}",
            BELFORT_LAKE_URL=f"http://127.0.0.1:{base+2}",
            BELFORT_DEMO_CALENDAR_URL=f"http://127.0.0.1:{base+3}/calendar/v3",
        )
        seed(now)
        stop = asyncio.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(sig, stop.set)
        async with AsyncExitStack() as stack:
            lake = data_lake.app(os.environ["BELFORT_LAKE_TOKEN"])
            lake.cleanup_ctx.append(daily_brief.run_with_server)
            for app, port in (
                (lake, base + 2),
                (calendar_fixture(), base + 3),
            ):
                runner = web.AppRunner(app, access_log=None)
                await runner.setup()
                stack.push_async_callback(runner.cleanup)
                await web.TCPSite(runner, "127.0.0.1", port).start()
            processes = []
            try:
                root = Path(__file__).resolve().parent
                python = root / "archive_service/.venv/bin/python"
                runtime = (
                    [str(python)]
                    if python.is_file()
                    else [
                        "uv",
                        "run",
                        "--no-project",
                        "--python",
                        "3.11",
                        "--with-requirements",
                        "archive_service/requirements.txt",
                        "python",
                    ]
                )
                processes.append(
                    subprocess.Popen([*runtime, "-m", "archive_service"], cwd=root)
                )
                for rep, port in (("rep1", base), ("rep2", base + 1)):
                    env = {
                        **os.environ,
                        "BELFORT_PORT": str(port),
                        "BELFORT_REP_EMAIL": rep + "@sales.example",
                        "BELFORT_INTERNAL_DOMAINS": "sales.example",
                        "BELFORT_ARCHIVE_TOKEN": "",
                    }
                    processes.append(
                        subprocess.Popen([sys.executable, __file__, "rep"], env=env)
                    )
                print(
                    f"Synthetic team workspaces: http://127.0.0.1:{base}/ and http://127.0.0.1:{base+1}/",
                    flush=True,
                )
                while not stop.is_set() and all(p.poll() is None for p in processes):
                    try:
                        await asyncio.wait_for(stop.wait(), 1)
                    except TimeoutError:
                        pass
                if not stop.is_set():
                    raise RuntimeError("A demo workspace exited.")
            finally:
                for p in processes:
                    if p.poll() is None:
                        p.terminate()
                for p in processes:
                    p.wait(timeout=10)


if __name__ == "__main__":
    if sys.argv[1:] == ["rep"]:
        import requests
        import server
        import work_calendar

        def demo_schedule():
            with requests.Session() as session:
                return work_calendar.read_events(
                    session, os.environ["BELFORT_DEMO_CALENDAR_URL"], "shared"
                )

        work_calendar.schedule = demo_schedule
        web.run_app(server.app(), host="127.0.0.1", port=server.PORT, access_log=None)
    else:
        asyncio.run(run())
