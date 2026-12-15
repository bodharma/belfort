"""Local reference data-lake API and the server-side client used by each rep."""

import asyncio
import hmac
import os
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout, web

import archive_sources
import history
import team_knowledge

OPERATIONS = ("calls/lookup", "calls/save", "knowledge/search", "team/report")


def operate(operation, data):
    if not isinstance(data, dict):
        raise ValueError("Expected an object.")
    if operation == "calls/save":
        history.save(data.get("customer"), data)
        return {"saved": True}
    if operation == "team/report":
        return team_knowledge.latest_report()
    topic = history.short(data.get("topic", ""), 1600)
    stage = history.short(data.get("stage", ""), 80)
    mode = history.short(data.get("mode", "discovery"), 32)
    if operation == "calls/lookup":
        return history.search(data.get("customer"), topic, mode, stage, data.get("id"))
    if operation == "knowledge/search":
        return team_knowledge.search(topic, mode, stage)
    raise ValueError("Unknown operation.")


async def request(operation, data):
    base = os.getenv("BELFORT_LAKE_URL", "").rstrip("/")
    if not base:
        result = await asyncio.to_thread(operate, operation, data)
        return await enrich(operation, result, data)
    return await post_json(
        base, os.getenv("BELFORT_LAKE_TOKEN", ""), "/v1/" + operation, data
    )


async def post_json(base, token, path, data, timeout=12):
    parts = urlsplit(base)
    if not (
        parts.scheme == "https"
        or (
            parts.scheme == "http"
            and parts.hostname in ("127.0.0.1", "localhost", "::1")
        )
    ):
        raise OSError("Configure an HTTPS lake URL.")
    if not token:
        raise OSError("Missing data-lake credential.")
    try:
        async with ClientSession(timeout=ClientTimeout(total=timeout)) as http:
            async with http.post(
                base.rstrip("/") + path,
                json=data,
                headers={"Authorization": "Bearer " + token},
                allow_redirects=False,
            ) as response:
                if response.status == 400:
                    raise ValueError("The data lake rejected the request.")
                if response.status != 200:
                    raise OSError("Data lake unavailable.")
                result = await response.json()
                if not isinstance(result, dict):
                    raise OSError("Invalid data-lake response.")
                return result
    except (TimeoutError, ClientError) as exc:
        raise OSError("Data lake unavailable.") from exc


async def enrich(operation, result, data):
    if operation == "knowledge/search":
        return await lookup_archive(result, data)
    if operation == "team/report" and os.getenv("BELFORT_ARCHIVE_URL"):
        customer = (
            history.customer_key(data["customer"]) if data.get("customer") else ""
        )
        try:
            result["comparison"] = await post_json(
                os.environ["BELFORT_ARCHIVE_URL"],
                os.getenv("BELFORT_ARCHIVE_TOKEN", ""),
                "/v1/report",
                {"customer": customer},
                timeout=5,
            )
        except (ValueError, OSError):
            result["comparison"] = {"status": "unavailable", "findings": []}
    return result


async def lookup_archive(result, data):
    base = os.getenv("BELFORT_ARCHIVE_URL")
    if not base:
        return result
    key = history.customer_key(data["customer"]) if data.get("customer") else ""
    try:
        extra = await post_json(
            base,
            os.getenv("BELFORT_ARCHIVE_TOKEN", ""),
            "/v1/search",
            {"query": history.short(data.get("topic", ""), 1600), "customer": key},
            timeout=5,
        )
    except (OSError, ValueError):
        result["archive_status"] = "unavailable"
        return result
    hits = extra.get("sources")
    if not isinstance(hits, list) or extra.get("status") not in {
        "ready",
        "stale",
        "unavailable",
        "building",
    }:
        result["archive_status"] = "unavailable"
        return result
    result["archive_status"] = extra["status"]
    if hits:
        first_has_sources = bool(result["topics"] and result["topics"][0]["sources"])
        if first_has_sources:
            sources = result["topics"][0]["sources"]
            for hit in hits:
                if not any(
                    (
                        s.get("kind", "document"),
                        s["document"],
                        s.get("line"),
                        s.get("turn"),
                    )
                    == (hit["kind"], hit["document"], hit.get("line"), hit.get("turn"))
                    for s in sources
                ):
                    sources.append(hit)
        else:
            result["topics"].insert(
                0,
                {
                    "topic": "Related sources",
                    "sources": hits,
                    "calls": 0,
                    "archive": True,
                },
            )
    return result


def app(token):
    if not token:
        raise ValueError("Set BELFORT_LAKE_TOKEN before starting the shared API.")

    if os.getenv("BELFORT_ARCHIVE_TOKEN") == token:
        raise ValueError("Use separate credentials for reps and archive exports.")

    async def api(req):
        operation = req.path.removeprefix("/v1/")
        credential = (
            os.getenv("BELFORT_ARCHIVE_TOKEN", "")
            if operation.startswith("archive/")
            else token
        )
        if not credential or not hmac.compare_digest(
            req.headers.get("Authorization", "").encode(),
            ("Bearer " + credential).encode(),
        ):
            raise web.HTTPUnauthorized()
        try:
            data = await req.json()
            if not isinstance(data, dict):
                raise ValueError("Expected an object.")
            if operation == "archive/list":
                result = await asyncio.to_thread(archive_sources.manifest)
            elif operation == "archive/read":
                result = await asyncio.to_thread(
                    archive_sources.read, data.get("source"), data.get("revision")
                )
            else:
                result = await asyncio.to_thread(operate, operation, data)
                result = await enrich(operation, result, data)
            return web.json_response(result, headers={"Cache-Control": "no-store"})
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        except OSError as exc:
            raise web.HTTPServiceUnavailable(text="Storage unavailable.") from exc

    site = web.Application(client_max_size=8_000_000)
    for operation in (*OPERATIONS, "archive/list", "archive/read"):
        site.router.add_post("/v1/" + operation, api)
    return site


if __name__ == "__main__":
    from daily_brief import run_with_server

    site = app(os.getenv("BELFORT_LAKE_TOKEN", ""))
    site.cleanup_ctx.append(run_with_server)
    web.run_app(
        site,
        host="127.0.0.1",
        port=int(os.getenv("BELFORT_LAKE_PORT", "8748")),
        access_log=None,
    )
