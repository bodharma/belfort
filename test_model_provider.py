import json
import os
import tempfile
from contextlib import AsyncExitStack
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import ai_brain
import mapping
import provider_keys
import server


PROVIDER = web.AppKey("provider", str)


class ModelRouting(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.turns = [{"id": 1, "source": "Meeting audio", "text": "First Finance reviews the invoice."}]
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(Path, "home", return_value=Path(folder)))
        self.requests = []
        self.failure = None
        self.enterContext(patch.dict(os.environ, OPENROUTER_API_KEY="test-key", BELFORT_OPENROUTER_MODEL="test/cloud"))
        for provider in ("local", "openrouter"):
            upstream = web.Application()
            upstream[PROVIDER] = provider
            if provider == "local":
                upstream.router.add_get("/models", self.models)
            upstream.router.add_post("/chat/completions", self.complete)
            endpoint = TestServer(upstream)
            await endpoint.start_server()
            self.addAsyncCleanup(endpoint.close)
            self.enterContext(patch.object(ai_brain, provider.upper() + "_BASE", str(endpoint.make_url("")).rstrip("/")))
        self.client = TestClient(TestServer(server.app()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        self.enterContext(patch.object(server, "PORT", self.client.port))

    async def models(self, request):
        self.assertNotIn("Authorization", request.headers)
        return web.json_response({"data": [{"id": "test/local"}]})

    async def complete(self, request):
        body = await request.json()
        provider = request.app[PROVIDER]
        self.requests.append((provider, body))
        self.assertEqual(request.headers.get("Authorization"), "Bearer test-key" if provider == "openrouter" else None)
        self.assertEqual(body["model"], "test/cloud" if provider == "openrouter" else "test/local")
        if self.failure:
            return web.Response(status=self.failure)
        prompt = body["messages"][0]["content"]
        if prompt == mapping.PROMPT:
            result = {"nodes": [{"id": 1, "turn": 1, "label": "Review invoice"}]}
        elif prompt == ai_brain.PACK_PROMPT:
            result = {"need": 1}
        else:
            result = {"question": "Who reviews the invoice?", "steps": [1]}
        return web.json_response({"choices": [{"message": {"content": json.dumps(result)}}]})

    async def post(self, path, **data):
        return await self.client.post("/api/" + path, json=data, headers={"Origin": str(self.client.make_url("")).rstrip("/")})

    async def test_no_choice_uses_local_even_with_cloud_configured(self):
        response = await self.post("analyze", turns=self.turns)
        self.assertEqual(response.status, 200)
        self.assertEqual([p for p, _ in self.requests], ["local"])

    async def test_openrouter_handles_discovery_history_pack_mapping_and_company_question(self):
        memory = {"evidence": [{"quote": "Finance checks invoices.", "topics": ["finance"], "call": "past", "turn": 2}],
                  "helpful": [], "recurring": {}}
        with patch.object(server, "read_history", AsyncMock(return_value=memory)):
            response = await self.post("analyze", turns=self.turns, customer="example", llm_provider="openrouter", include_pack=True)
        self.assertEqual(response.status, 200)
        result = await response.json()
        self.assertIn("pack", result)
        self.assertEqual(result["history_source"], ["past", 2])
        response = await self.post("analyze", turns=self.turns, llm_provider="openrouter", mode="mapping")
        self.assertEqual((await response.json())["map"]["nodes"][0]["label"], "Review invoice")
        sources = [{"question": "", "quote": "Finance checks invoices."}]
        with patch.object(server.data_lake, "request", AsyncMock(return_value={"topics": [{"sources": sources}]})) as lake:
            response = await self.post("team/knowledge", llm_provider="openrouter", topic="Finance")
            lake.assert_awaited_once_with("knowledge/search", {"topic": "Finance"})
        self.assertEqual((await response.json())["topics"][0]["sources"][0]["question"], "Who reviews the invoice?")
        self.assertEqual([p for p, _ in self.requests], ["openrouter"] * 5)

    async def test_invalid_missing_and_refused_cloud_do_not_reroute(self):
        response = await self.post("model-settings")
        self.assertTrue((await response.json())["configured"]["OpenRouter"])
        with patch.dict(os.environ, OPENROUTER_API_KEY=""):
            self.assertEqual((await self.post("analyze", turns=self.turns, llm_provider="openrouter")).status, 503)
            self.assertFalse((await (await self.post("model-settings")).json())["configured"]["OpenRouter"])
        self.assertEqual((await self.post("analyze", turns=self.turns, llm_provider="other")).status, 400)
        self.assertEqual(self.requests, [])
        self.failure = 401
        response = await self.post("analyze", turns=self.turns, llm_provider="openrouter")
        self.assertEqual(response.status, 503)
        self.assertIn("OpenRouter rejected the server API key", await response.text())
        self.assertEqual([p for p, _ in self.requests], ["openrouter"])

    async def test_saved_keys_are_private_independent_and_used_by_each_provider(self):
        origin = str(self.client.make_url("")).rstrip("/")
        async def save(name, value, source=origin):
            return await self.client.put("/api/provider-keys/" + name, json={"key": value}, headers={"Origin": source})
        for name in provider_keys.VARIABLES:
            value = "fixture-" + name
            self.assertEqual((await save(name, value)).status, 204)
            self.assertEqual(provider_keys.get(name), value)
            self.assertEqual(provider_keys.key_file(name).stat().st_mode & 0o777, 0o600)
        self.assertEqual((await save("OpenRouter", "replacement", "https://example.org")).status, 403)
        self.assertEqual((await save("Unknown", "abc")).status, 404)
        for invalid in ("", "key with spaces", 12):
            self.assertEqual((await save("Deepgram", invalid)).status, 400)
        self.assertEqual((await save("AssemblyAI", "replacement")).status, 204)
        with patch.dict(os.environ, BELFORT_OPENROUTER_MODEL=""):
            settings = await (await self.post("model-settings")).json()
        self.assertEqual(settings, {"openrouter_model": "anthropic/claude-sonnet-5.5",
                                    "configured": dict.fromkeys(provider_keys.VARIABLES, True)})
        async with ai_brain.model_session("openrouter", 3) as (http, _, _):
            self.assertEqual(http.headers["Authorization"], "Bearer fixture-OpenRouter")
        for provider, expected in (("AssemblyAI", "replacement"), ("Deepgram", "Token fixture-Deepgram")):
            http = MagicMock()
            http.ws_connect.return_value.__aenter__.return_value.receive_json = AsyncMock(return_value={"type": "Begin"})
            async with AsyncExitStack() as stack:
                await server.open_streams(stack, http, provider)
            self.assertEqual(http.ws_connect.call_args.kwargs["headers"]["Authorization"], expected)
