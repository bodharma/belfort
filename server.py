"""Loopback-only browser call demo. Run with python server.py."""
import asyncio
import json
import os
from contextlib import AsyncExitStack
from pathlib import Path

from aiohttp import ClientResponseError, ClientSession, WSMsgType, web

import mapping
import ai_brain
import data_lake
import provider_keys
import work_calendar

PORT = int(os.environ.get("BELFORT_PORT", "8746"))
ROOT = Path(__file__).parent / "web"
PROVIDERS = ("AssemblyAI", "Deepgram")
RATE = 16000
FRAMES = 1600
SOURCES = ("Rep microphone", "Meeting audio")


class ProviderError(Exception):
    pass


async def open_streams(stack, http, provider):
    if provider == "AssemblyAI":
        key = provider_keys.get("AssemblyAI")
        if not key:
            raise ProviderError("API key missing")
        streams = []
        for _ in SOURCES:
            ws = await stack.enter_async_context(http.ws_connect(
                "wss://streaming.assemblyai.com/v3/ws", headers={"Authorization": key},
                params={"sample_rate": RATE, "speech_model": "u3-rt-pro"}))
            if (await ws.receive_json()).get("type") != "Begin":
                raise ProviderError("stream rejected")
            streams.append(ws)
        return streams
    key = provider_keys.get("Deepgram")
    if not key:
        raise ProviderError("API key missing")
    ws = await stack.enter_async_context(http.ws_connect(
        "wss://api.deepgram.com/v1/listen", headers={"Authorization": "Token " + key},
        params={"model": "nova-3", "encoding": "linear16", "sample_rate": RATE,
                "channels": 2, "multichannel": "true", "smart_format": "true",
                "mip_opt_out": "true"}))
    return [ws]


def audio_packets(data, provider):
    if provider == "Deepgram":
        return [data]
    samples = memoryview(data).cast("h")
    return [samples[channel::2].tobytes() for channel in range(2)]


async def read_turns(ws, provider, channel, emit):
    seen = set()
    async for msg in ws:
        if msg.type != WSMsgType.TEXT:
            break
        item = json.loads(msg.data)
        if item.get("type") == "Error":
            raise ProviderError("provider reported a stream error")
        if provider == "AssemblyAI":
            if item.get("type") != "Turn" or not item.get("end_of_turn"):
                continue
            identity = item["turn_order"]
            words = item.get("words") or [{}]
            seconds = words[0].get("start", 0) / 1000
            text = item["transcript"]
        else:
            if item.get("type") != "Results" or not item.get("is_final"):
                continue
            channel = item["channel_index"][0]
            seconds = item["start"]
            identity = (channel, seconds, item["duration"])
            text = item["channel"]["alternatives"][0]["transcript"]
        if text.strip() and identity not in seen:
            seen.add(identity)
            await emit(SOURCES[channel], seconds, text.strip())


async def transcribe(client, http, first, connect=open_streams):
    """Continue consuming browser audio while a provider is reconnecting."""
    received = 0
    active = None
    stopped = asyncio.Event()
    normal_stop = False
    failed = asyncio.Event()

    async def intake():
        nonlocal received, normal_stop
        try:
            async for msg in client:
                if msg.type == WSMsgType.TEXT and msg.data == "stop":
                    normal_stop = True
                    break
                if msg.type != WSMsgType.BINARY or len(msg.data) != FRAMES * 4:
                    break
                received += FRAMES
                current = active
                if current is None or failed.is_set():
                    continue
                provider, streams = current
                try:
                    async with asyncio.timeout(2):
                        for ws, data in zip(streams, audio_packets(msg.data, provider), strict=True):
                            await ws.send_bytes(data)
                except (OSError, RuntimeError, TimeoutError):
                    failed.set()
        finally:
            stopped.set()

    listener = asyncio.create_task(intake())
    stop_task = asyncio.create_task(stopped.wait())
    order = [first, next(p for p in PROVIDERS if p != first)]
    try:
        for index, provider in enumerate(order):
            if stopped.is_set():
                break
            failed.clear()
            jobs = []
            offset = received / RATE
            try:
                async with AsyncExitStack() as stack:
                    async with asyncio.timeout(9):
                        streams = await connect(stack, http, provider)
                    if stopped.is_set():
                        break
                    offset = received / RATE
                    active = (provider, streams)
                    await client.send_json({"type": "live", "provider": provider, "at": offset})

                    async def emit(source, seconds, text):
                        await client.send_json({"type": "turn", "source": source, "at": offset + seconds,
                                                "text": text, "provider": provider})

                    readers = [asyncio.create_task(read_turns(ws, provider, i, emit))
                               for i, ws in enumerate(streams)]
                    jobs = readers + [asyncio.create_task(failed.wait())]
                    try:
                        await asyncio.wait([stop_task, *jobs], return_when=asyncio.FIRST_COMPLETED)
                        active = None
                        if stopped.is_set():
                            if normal_stop:
                                async with asyncio.timeout(4):
                                    for ws in streams:
                                        await ws.send_json({"type": "Terminate" if provider == "AssemblyAI" else "CloseStream"})
                                    await asyncio.gather(*readers)
                            break
                        raise ProviderError("stream interrupted")
                    finally:
                        active = None
                        for task in jobs:
                            task.cancel()
                        await asyncio.gather(*jobs, return_exceptions=True)
            except Exception as exc:
                if not client.closed:
                    why = str(exc) if isinstance(exc, ProviderError) else "connection or finalization failed"
                    await client.send_json({"type": "gap", "at": received / RATE, "text": f"{provider}: {why}. Some speech may be missing."})
                if index == 1 or stopped.is_set():
                    break
    finally:
        active = None
        for task in (listener, stop_task):
            task.cancel()
        await asyncio.gather(listener, stop_task, return_exceptions=True)
        if not client.closed:
            await client.send_json({"type": "end", "text": "Stopped" if normal_stop else "Transcription ended"})
        await client.close()


async def stream(request):
    first = request.query.get("first")
    if first not in PROVIDERS:
        raise web.HTTPBadRequest()
    client = web.WebSocketResponse(max_msg_size=8192, heartbeat=20)
    await client.prepare(request)
    async with ClientSession() as http:
        await transcribe(client, http, first)
    return client


async def read_history(data):
    try:
        return await data_lake.request("calls/lookup", data)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError) as exc:
        raise web.HTTPServiceUnavailable(text="Customer history could not be read.") from exc


async def customer_history(request):
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid history request.")
        if request.path.endswith("/save"):
            await data_lake.request("calls/save", data)
            return web.json_response({"saved": True})
        return web.json_response(await read_history(data))
    except ValueError as exc:
        raise web.HTTPBadRequest(text=str(exc)) from exc
    except OSError as exc:
        raise web.HTTPServiceUnavailable(text="Could not save this call to the local history folder.") from exc


async def model_settings(request):
    return web.json_response({"openrouter_model": ai_brain.openrouter_model(),
                              "configured": {name: bool(provider_keys.get(name)) for name in provider_keys.VARIABLES}})


async def save_provider_key(request):
    provider = request.match_info["provider"]
    if provider not in provider_keys.VARIABLES:
        raise web.HTTPNotFound()
    if request.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        data = await request.json()
        provider_keys.save(provider, data.get("key") if isinstance(data, dict) else None)
    except (ValueError, UnicodeError):
        raise web.HTTPBadRequest(text="Enter a valid key without spaces or line breaks.") from None
    except OSError:
        raise web.HTTPServiceUnavailable(text="Could not save this key on this laptop.") from None
    return web.Response(status=204)


def selected_model_provider(data):
    provider = data.pop("llm_provider", "local")
    if provider not in ("local", "openrouter"):
        raise web.HTTPBadRequest(text="Choose Local or OpenRouter in Settings.")
    if provider == "openrouter" and not provider_keys.get("OpenRouter"):
        raise web.HTTPServiceUnavailable(text="Add your OpenRouter API key in Settings or choose Local model.")
    return provider


async def analyze(request):
    data = await request.json()
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    provider = selected_model_provider(data)
    mode = data.get("mode", "discovery")
    if mode not in ("discovery", "mapping"):
        raise web.HTTPBadRequest()
    is_mapping = mode == "mapping"
    turns = data.get("turns")
    prior = data.get("prior", "")
    if not isinstance(turns, list) or not 1 <= len(turns) <= 64 or not isinstance(prior, str) or len(prior) > 4000:
        raise web.HTTPBadRequest()
    if any(not isinstance(t, dict) or type(t.get("id")) is not int or
           not isinstance(t.get("text"), str) or len(t["text"]) > 1600 or
           t.get("source") not in SOURCES for t in turns):
        raise web.HTTPBadRequest()
    ids = {t["id"] for t in turns}
    if len(ids) != len(turns) or min(ids) < 1:
        raise web.HTTPBadRequest(text="Each transcript turn needs a unique positive ID.")
    if is_mapping:
        turns = [{"id": t["id"], "source": t["source"], "text": t["text"]}
                 for t in sorted(turns, key=lambda t: t["id"])]
    workflow = mapping.workflow_evidence(turns) if is_mapping else turns
    if is_mapping and not workflow:
        return web.json_response({"map": {"nodes": [], "edges": []}, "alternatives": [], "steps": [],
                                  "need": 0, "action": 0, "question": "What actually happens first, and who does it?"})
    memory = {}
    if data.get("customer"):
        try:
            memory = await read_history(data)
        except ValueError as exc:
            raise web.HTTPBadRequest(text=str(exc)) from exc
        except web.HTTPServiceUnavailable:
            pass  # The independent history panel reports storage failures. Keep the live draft available.

    try:
        result = await ai_brain.analyze_turns(turns, workflow=workflow, prior=prior, memory=memory,
                                              is_mapping=is_mapping, include_pack=data.get("include_pack") is True, provider=provider)
        return web.json_response(result)
    except Exception as exc:
        label = "OpenRouter" if provider == "openrouter" else "Local model"
        detail = f"{label} unavailable or returned an unreadable draft."
        if provider == "openrouter" and isinstance(exc, ClientResponseError):
            detail = {401: "OpenRouter rejected the server API key.", 402: "Check the OpenRouter account credit.",
                      403: "OpenRouter denied access to this model.", 429: "OpenRouter rate limit reached. Retry shortly."}.get(exc.status, detail)
        raise web.HTTPServiceUnavailable(text=f"{detail} Transcript evidence is still available.") from None


async def team_context(request):
    if request.path.endswith("/calendar"):
        try:
            return web.json_response(await asyncio.to_thread(work_calendar.schedule))
        except Exception as exc:
            raise web.HTTPServiceUnavailable(text="Calendar unavailable. You can enter the customer manually.") from exc
    try:
        operation = "knowledge/search" if request.path.endswith("/knowledge") else "team/report"
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("Expected an object.")
        provider = selected_model_provider(data) if operation == "knowledge/search" else "local"
        result = await data_lake.request(operation, data)
        if operation == "knowledge/search":
            await ai_brain.company_question(result, data.get("topic", ""), provider)
        return web.json_response(result)
    except ValueError as exc:
        raise web.HTTPBadRequest(text="Invalid topic request.") from exc
    except OSError as exc:
        raise web.HTTPServiceUnavailable(text="Team library unavailable.") from exc


async def static(request):
    name = request.match_info.get("name", "") or "index.html"
    if name not in {"index.html", "model-settings.js", "team.js", "app.js", "pcm.js", "style.css", "map.js", "map.html"}:
        raise web.HTTPNotFound()
    return web.FileResponse(ROOT / name)


@web.middleware
async def local_only(request, handler):
    if request.host != f"127.0.0.1:{PORT}":
        raise web.HTTPForbidden()
    if request.path.startswith("/api/") and request.headers.get("Origin") != f"http://127.0.0.1:{PORT}":
        raise web.HTTPForbidden()
    response = await handler(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    return response


def app():
    site = web.Application(middlewares=[local_only], client_max_size=8_000_000)
    site.router.add_get("/api/live", stream)
    site.router.add_post("/api/model-settings", model_settings)
    site.router.add_put("/api/provider-keys/{provider}", save_provider_key)
    site.router.add_post("/api/analyze", analyze)
    site.router.add_post("/api/history/lookup", customer_history)
    site.router.add_post("/api/history/save", customer_history)
    for path in ("calendar", "knowledge", "report"):
        site.router.add_post("/api/team/"+path, team_context)
    site.router.add_get("/{name:.*}", static)
    return site


if __name__ == "__main__":
    from daily_brief import run_with_server
    site = app()
    if not os.getenv("BELFORT_LAKE_URL"):
        site.cleanup_ctx.append(run_with_server)
    web.run_app(site, host="127.0.0.1", port=PORT, access_log=None)
