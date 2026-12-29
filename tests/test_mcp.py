"""Exercise a real optional SDK client and a separate stdio server."""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

from boardguard.project import open_project
from boardguard.review import inspect

ROOT = Path(__file__).resolve().parents[1] / "examples" / "s3"


@unittest.skipUnless(importlib.util.find_spec("mcp"), "optional MCP SDK is absent")
class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "boardguard.mcp_server", "--root", str(ROOT)],
            env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")},
        )
        async with (
            stdio_client(params) as (reader, writer),
            ClientSession(reader, writer) as session,
        ):
            await session.initialize()
            tools = (await session.list_tools()).tools
            self.assertEqual({t.name for t in tools}, {"boardguard_review", "boardguard_compare", "boardguard_plan_usb"})
            self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
            ctx = json.loads((ROOT / "field.json").read_text())
            result = await session.call_tool(
                "boardguard_review", {"project": "S3-Service.eprj3", "context": ctx}
            )
            self.assertFalse(result.isError)
            self.assertEqual(result.structuredContent["route"]["status"], "risk")
            self.assertEqual(
                result.structuredContent, inspect(open_project(ROOT / "S3-Service.eprj3"), ctx)
            )
            result = await session.call_tool(
                "boardguard_compare",
                {
                    "before": "fault.enet",
                    "after": "regression.enet",
                    "context": json.loads((ROOT / "service.json").read_text()),
                },
            )
            self.assertFalse(result.isError)
            self.assertFalse(result.structuredContent["diff"]["clean"])
            result = await session.call_tool(
                "boardguard_review", {"project": "../s3/repaired.enet"}
            )
            self.assertFalse(result.isError)
            result = await session.call_tool("boardguard_review", {"project": "../other.enet"})
            self.assertTrue(result.isError)
            self.assertIn("授权目录", result.content[0].text)

    async def test_repair_preview_is_read_only(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from boardguard.repair import snapshot

        source = ROOT.parent / "usb-repair"
        original = snapshot(source / "S3-Service.eprj3")
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "boardguard.mcp_server", "--root", str(source)],
            env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")},
        )
        async with (stdio_client(params) as (reader, writer),
                    ClientSession(reader, writer) as session):
            await session.initialize()
            result = await session.call_tool(
                "boardguard_plan_usb",
                {"project": "S3-Service.eprj3", "connector": "J1",
                 "context": json.loads((ROOT / "service.json").read_text())},
            )
            self.assertFalse(result.isError)
            self.assertFalse(result.structuredContent["written"])
            self.assertEqual({e["pin"] for e in result.structuredContent["plan"]["edits"]}, {"B6", "B7"})
            self.assertEqual(snapshot(source / "S3-Service.eprj3"), original)
