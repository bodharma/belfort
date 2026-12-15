"""Private semantic search for a reference data lake. Run with python -m archive_service."""

import asyncio
import hmac
import json
import logging
import os
import re
import sqlite3
import sys
from contextlib import closing, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

import sqlite_vec
from aiohttp import web
from fastembed import TextEmbedding

import data_lake
import history

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
VERSION = MODEL + ":2"


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    try:
        db.enable_load_extension(True)
        sqlite_vec.load(db)
        db.enable_load_extension(False)
        db.execute("PRAGMA foreign_keys=ON")
        return db
    except Exception:
        db.close()
        raise


def chunks(passages):
    for passage in passages:
        quote = passage["quote"]
        words = list(re.finditer(r"\S+", quote))
        for start in range(0, len(words), 64):
            end = min(start + 80, len(words))
            yield {
                **passage,
                "quote": quote[words[start].start() : words[end - 1].end()],
            }
            if end == len(words):
                break


class Archive:
    def __init__(self, path, model):
        self.path, self.model = path, model
        self.lock = asyncio.Lock()
        self.last_error = False
        with closing(connect(path)) as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS sources (
                    id TEXT PRIMARY KEY, revision TEXT NOT NULL, customer TEXT NOT NULL, kind TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS scoped_sources ON sources(customer, kind);
                CREATE TABLE IF NOT EXISTS passages (
                    source TEXT REFERENCES sources(id) ON DELETE CASCADE, citation TEXT NOT NULL, vector BLOB NOT NULL);
                CREATE INDEX IF NOT EXISTS source_passages ON passages(source);
                CREATE TABLE IF NOT EXISTS comparisons (
                    a TEXT REFERENCES sources(id) ON DELETE CASCADE,
                    b TEXT REFERENCES sources(id) ON DELETE CASCADE,
                    first_quote TEXT NOT NULL, second_quote TEXT NOT NULL, distance REAL NOT NULL,
                    PRIMARY KEY (a,b));
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)

    def store(self, db, source, revision, record):
        customer = (
            history.customer_key(record["customer"]) if record["customer"] else ""
        )
        kind = record["kind"]
        if (record["source"], record["revision"]) != (source, revision) or kind != (
            "meeting" if customer else "document"
        ):
            raise ValueError("Invalid archive source.")
        db.execute("DELETE FROM sources WHERE id=?", (source,))
        db.execute(
            "INSERT INTO sources VALUES (?,?,?,?)", (source, revision, customer, kind)
        )
        passages = list(chunks(record["passages"]))
        for offset in range(0, len(passages), 32):
            batch = passages[offset : offset + 32]
            vectors = self.model.embed([p["quote"] for p in batch])
            rows = (
                (
                    source,
                    json.dumps(
                        dict(
                            p,
                            document=record["document"],
                            kind=kind,
                            source_id=source,
                            question="",
                        )
                    ),
                    vector.astype("<f4").tobytes(),
                )
                for p, vector in zip(batch, vectors, strict=True)
            )
            db.executemany("INSERT INTO passages VALUES (?,?,?)", rows)

        if kind == "meeting":
            self.compare_meetings(db, source)

    @staticmethod
    def compare_meetings(db, source):
        # Store only the closest qualifying pair per meeting pair, within the sync transaction.
        for (other,) in db.execute(
            "SELECT id FROM sources WHERE kind='meeting' AND id != ?", (source,)
        ):
            a, b = sorted((source, other))
            best = db.execute(
                """
                SELECT p.citation, q.citation, vec_distance_cosine(p.vector,q.vector) AS distance
                FROM passages p JOIN passages q ON q.source=?
                WHERE p.source=? AND distance <= 0.48
                  AND length(json_extract(p.citation,'$.quote')) >= 24
                  AND length(json_extract(q.citation,'$.quote')) >= 24
                ORDER BY distance, p.rowid, q.rowid LIMIT 1
            """,
                (b, a),
            ).fetchone()
            if best:
                db.execute("INSERT INTO comparisons VALUES (?,?,?,?,?)", (a, b, *best))

    def report(self, customer=None):
        with closing(connect(self.path)) as db:
            db.execute("BEGIN")
            meta = dict(db.execute("SELECT key,value FROM metadata"))
            ready = meta.get("version") == VERSION
            status = ("stale" if self.last_error else "ready") if ready else "building"
            findings = []
            if ready:
                rows = db.execute(
                    """
                    SELECT a.customer,b.customer,c.first_quote,c.second_quote FROM comparisons c
                    JOIN sources a ON c.a=a.id JOIN sources b ON c.b=b.id
                    WHERE ? IS NULL OR a.customer=? OR b.customer=?
                    ORDER BY c.distance,c.a,c.b LIMIT 5
                """,
                    (customer, customer, customer),
                )
                for first, second, one, two in rows:
                    evidence = [
                        dict(json.loads(quote), customer=account)
                        for account, quote in ((first, one), (second, two))
                        if customer is None or account == customer
                    ]
                    findings.append({"evidence": evidence, "meetings": 2})
            return {
                "status": status,
                "as_of": meta.get("synced_at"),
                "findings": findings,
            }

    async def sync(self, fetch):
        if self.lock.locked():
            raise web.HTTPConflict(text="Sync already running.")
        async with self.lock:
            try:
                sources = (await fetch("list", {}))["sources"]
                if not isinstance(sources, dict) or not all(
                    isinstance(s, str)
                    and isinstance(v, str)
                    and re.fullmatch(r"[a-f0-9]{64}", v)
                    for s, v in sources.items()
                ):
                    raise ValueError("Invalid archive manifest.")
                with closing(connect(self.path)) as db:
                    # Readers see the previous complete snapshot while changes are embedded.
                    db.execute("BEGIN IMMEDIATE")
                    old = dict(db.execute("SELECT id, revision FROM sources"))
                    version = db.execute(
                        "SELECT value FROM metadata WHERE key='version'"
                    ).fetchone()
                    changed = 0
                    for source, revision in sources.items():
                        if version == (VERSION,) and old.get(source) == revision:
                            continue
                        record = await fetch(
                            "read", {"source": source, "revision": revision}
                        )
                        writer = asyncio.create_task(
                            asyncio.to_thread(self.store, db, source, revision, record)
                        )
                        try:
                            await asyncio.shield(writer)
                        except asyncio.CancelledError:
                            await writer  # Keep the transaction open until the thread releases the connection.
                            raise
                        changed += 1
                    removed = old.keys() - sources.keys()
                    db.executemany(
                        "DELETE FROM sources WHERE id=?", ((s,) for s in removed)
                    )
                    db.executemany(
                        "INSERT OR REPLACE INTO metadata VALUES (?,?)",
                        [
                            ("version", VERSION),
                            ("synced_at", datetime.now(timezone.utc).isoformat()),
                        ],
                    )
                    db.commit()
                self.last_error = False
                return {
                    "sources": len(sources),
                    "changed": changed,
                    "removed": len(removed),
                }
            except Exception:
                self.last_error = True
                raise

    def search(self, query, customer):
        with closing(connect(self.path)) as db:
            db.execute("BEGIN")
            ready = db.execute(
                "SELECT value FROM metadata WHERE key='version'"
            ).fetchone() == (VERSION,)
            if not ready:
                return {
                    "status": "unavailable" if self.last_error else "building",
                    "sources": [],
                }
            hits = []
            if query:
                vector = next(iter(self.model.embed([query]))).astype("<f4").tobytes()
                scopes = [("document", "")]
                if customer:
                    scopes.append(("meeting", customer))
                for kind, account in scopes:
                    hit = db.execute(
                        """
                        SELECT p.citation, vec_distance_cosine(p.vector, ?) AS distance
                        FROM sources s JOIN passages p ON p.source=s.id
                        WHERE s.customer=? AND s.kind=? AND distance <= 0.62
                        ORDER BY distance, s.id, p.rowid LIMIT 1
                    """,
                        (vector, account, kind),
                    ).fetchone()
                    if hit:
                        hits.append(json.loads(hit[0]))
            return {"status": "stale" if self.last_error else "ready", "sources": hits}


def next_run(now):
    due = now.replace(hour=2, minute=0, second=0, microsecond=0)
    return due if due > now else due + timedelta(days=1)


def app(index, token, fetch):
    async def handle(req):
        if not hmac.compare_digest(
            req.headers.get("Authorization", "").encode(), ("Bearer " + token).encode()
        ):
            raise web.HTTPUnauthorized()
        try:
            if req.path.endswith("/sync"):
                result = await index.sync(fetch)
            elif req.path.endswith("/report"):
                data = await req.json()
                if not isinstance(data, dict):
                    raise ValueError()
                scope = (
                    None
                    if "customer" not in data
                    else (
                        history.customer_key(data["customer"])
                        if data["customer"]
                        else ""
                    )
                )
                result = await asyncio.to_thread(index.report, scope)
            else:
                data = await req.json()
                if not isinstance(data, dict):
                    raise ValueError()
                query = history.short(data.get("query"), 1600)
                customer = (
                    history.customer_key(data["customer"])
                    if data.get("customer")
                    else ""
                )
                result = await asyncio.to_thread(index.search, query, customer)
        except (ValueError, TypeError, KeyError, OSError) as exc:
            if req.path.endswith("/sync"):
                raise web.HTTPServiceUnavailable(text="Archive sync failed.") from exc
            raise web.HTTPBadRequest(text="Invalid search.") from exc
        return web.json_response(result, headers={"Cache-Control": "no-store"})

    async def schedule():
        while True:
            try:
                await index.sync(fetch)
                now = datetime.now(timezone.utc)
                delay = (next_run(now) - now).total_seconds()
            except Exception as exc:
                logging.warning(
                    "Archive sync deferred (%s). Retrying in 60 seconds.",
                    type(exc).__name__,
                )
                delay = 60
            await asyncio.sleep(delay)

    async def lifecycle(_):
        task = asyncio.create_task(schedule())
        yield
        # A writer may have an active worker thread. Finish the transaction before shutdown.
        if index.lock.locked():
            async with index.lock:
                pass
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    site = web.Application(client_max_size=16_384)
    site.router.add_post("/v1/search", handle)
    site.router.add_post("/v1/sync", handle)
    site.router.add_post("/v1/report", handle)
    if os.getenv("BELFORT_ARCHIVE_SCHEDULE", "daily") != "cron":
        site.cleanup_ctx.append(lifecycle)
    return site


def main():
    token = os.environ["BELFORT_ARCHIVE_TOKEN"]
    if not token:
        sys.exit("Set BELFORT_ARCHIVE_TOKEN.")
    port = int(os.getenv("BELFORT_ARCHIVE_PORT", "8749"))
    if sys.argv[1:] in (["sync"], ["report"]):
        result = asyncio.run(
            data_lake.post_json(
                f"http://127.0.0.1:{port}",
                token,
                "/v1/" + sys.argv[1],
                {},
                timeout=None,
            )
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    lake = os.environ["BELFORT_LAKE_URL"]

    async def fetch(operation, data):
        return await data_lake.post_json(
            lake, token, "/v1/archive/" + operation, data, timeout=60
        )

    root = Path(os.getenv("BELFORT_ARCHIVE_DIR", "~/.belfort/archive")).expanduser()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    model = TextEmbedding(
        MODEL, cache_dir=str(Path.home() / ".cache/belfort/embeddings"), threads=2
    )
    web.run_app(
        app(Archive(root / "archive.sqlite", model), token, fetch),
        host="127.0.0.1",
        port=port,
        access_log=None,
    )


if __name__ == "__main__":
    main()
