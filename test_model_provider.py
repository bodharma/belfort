import json
import os
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import ai_brain
import mapping
import server


PROVIDER = web.AppKey("provider", str)


class ModelRouting(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.turns = [{"id": 1, "source": "Meeting audio", "text": "First Finance reviews the invoice."}]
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
        self.assertEqual(await response.json(), {"openrouter_model": "test/cloud"})
        with patch.dict(os.environ, OPENROUTER_API_KEY=""):
            self.assertEqual((await self.post("analyze", turns=self.turns, llm_provider="openrouter")).status, 503)
            self.assertEqual(await (await self.post("model-settings")).json(), {"openrouter_model": ""})
        self.assertEqual((await self.post("analyze", turns=self.turns, llm_provider="other")).status, 400)
        self.assertEqual(self.requests, [])
        self.failure = 401
        response = await self.post("analyze", turns=self.turns, llm_provider="openrouter")
        self.assertEqual(response.status, 503)
        self.assertIn("OpenRouter rejected the server API key", await response.text())
        self.assertEqual([p for p, _ in self.requests], ["openrouter"])
