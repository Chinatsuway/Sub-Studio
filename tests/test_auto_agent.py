import asyncio
import json
import os
import socket
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

from agent import Client, schema
from blueprint import DEFAULT_GAME
from installation import BASE

GAME = Path(os.environ.get("BAROTRAUMA_DIR", DEFAULT_GAME))


def stamp(state):
    return dict(session=state["session"], revision=state["revision"])


class GenerationAgentTests(unittest.TestCase):
    def test_generation_requires_current_version_and_boolean_commit(self):
        client = Client(port=65535)
        with patch.object(client, "_ready", side_effect=AssertionError("无效请求不应连接服务")):
            for data in ({}, {"session": "s"}, {"session": "s", "revision": 1, "dryRun": "false"}):
                with self.assertRaises(ValueError):
                    asyncio.run(client.call(dict(action="generate", **data)))

    @unittest.skipUnless(
        (GAME / "Content/Map/StructurePrefabs.xml").is_file(),
        "需要本机游戏。",
    )
    def test_mcp_and_cli_generation(self):
        from server import LocalEditor

        async def exercise():
            with TemporaryDirectory() as folder, socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
                path = Path(folder)
                editor = LocalEditor(GAME, port, path / "Projects", extracted=path / "Save/sub")
                server = editor.create_server()
                service = asyncio.create_task(server.serve(sockets=[listener]))
                try:
                    while not server.started:
                        if service.done():
                            await service
                            self.fail("未能启动独立测试服务。")
                        await asyncio.sleep(0.05)
                    await self._session(path, port)
                finally:
                    server.should_exit = True
                    await service

        asyncio.run(exercise())

    async def _session(self, path, port):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        command = ["cmd.exe", "/d", "/c", str(BASE / "Agent.cmd")]
        env = {"SUBSTUDIO_PORT": str(port)}
        params = StdioServerParameters(command=command[0], args=[*command[1:], "mcp"], env=env, cwd=path)
        async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as mcp:
            await mcp.initialize()
            tools = {tool.name: tool for tool in (await mcp.list_tools()).tools}
            self.assertTrue({"generate", "edit", "snapshot", "document"} <= tools.keys())
            self.assertFalse(tools["generate"].annotations.readOnlyHint)

            async def call(tool, **kwargs):
                reply = await mcp.call_tool(tool, kwargs)
                self.assertFalse(reply.isError, reply.content[-1])
                return reply.structuredContent

            empty = await call("overview", section="status")
            new = await call("document", action="new", name="舱室测试", kind="Player", **stamp(empty))
            walls = [dict(op="add", identifier="shella0deg", rect=[-48, y, 736, 96]) for y in (368, 48)] + [
                dict(op="add", identifier="shella90deg", rect=[x, 368, 96, 416]) for x in (-48, 592)
            ]
            before = await call("edit", operations=walls, dryRun=False, **stamp(new))
            args = stamp(before)
            preview = await mcp.call_tool("generate", args)
            self.assertFalse(preview.isError, preview.content[-1])
            self.assertEqual(preview.content[0].mimeType, "image/png")
            trial = preview.structuredContent
            self.assertEqual(trial["renderedMode"], "rooms")
            self.assertFalse(trial["result"]["committed"])
            generation = trial["result"]["generation"]
            self.assertEqual(generation["hulls"], 1)
            self.assertGreater(generation["waypoints"], 1)
            self.assertGreater(generation["links"], 0)
            self.assertNotIn("addedLinks", generation)
            self.assertNotIn("created", trial["result"])
            self.assertEqual(stamp(await call("overview")), args)
            rect = generation["rooms"][0]["rect"]
            skipped = await call("generate", target="hulls", excludeHulls=[rect], image=False, **args)
            self.assertTrue(skipped["result"]["noChange"])
            example = schema()["generate"]["operations"]
            dry = await call("edit", operations=example, **args)
            self.assertEqual(len(dry["result"]["created"]), trial["result"]["counts"]["created"])

            async def cli(*options):
                version = ["--session", args["session"], "--revision", str(args["revision"])]
                proc = await asyncio.create_subprocess_exec(
                    *command,
                    "generate",
                    *version,
                    *options,
                    cwd=path,
                    env={**os.environ, **env},
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                out, err = await proc.communicate()
                self.assertEqual(proc.returncode, 0, err)
                return json.loads(out)

            excluded = await cli("--target", "hulls", "--exclude-hull", *map(str, rect))
            self.assertEqual(excluded["result"], skipped["result"])
            image = path / "预演.png"
            shot = await cli("--out", str(image))
            self.assertEqual(shot["result"], trial["result"])
            with Image.open(image) as png:
                self.assertEqual(png.size, (trial["width"], trial["height"]))
                png.verify()
            output_folder = path / "文件夹.png"
            output_folder.mkdir()
            saved = await cli("--commit", "--out", str(output_folder))
            self.assertIn("imageError", saved)
            self.assertNotIn("path", saved)
            self.assertTrue(saved["result"]["committed"])
            self.assertEqual(saved["result"]["generation"], generation)
            self.assertTrue((await mcp.call_tool("generate", dict(**args, dryRun=False))).isError)
            after = await call("overview")
            self.assertEqual(after["counts"]["WayPoint"], generation["waypoints"])
            self.assertEqual(after["counts"]["Hull"], 1)
            rebuild = await call(
                "generate", target="waypoints", rebuildPaths=True, spacing=75, **stamp(saved)
            )
            self.assertEqual(rebuild["renderedMode"], "paths")
            self.assertEqual(rebuild["result"]["generation"]["removedPaths"], generation["waypoints"])
            self.assertNotIn("removedWaypoints", rebuild["result"]["generation"])
            repeated = await call("generate", dryRun=False, image=False, **stamp(saved))
            self.assertTrue(repeated["result"]["noChange"])
            self.assertEqual(stamp(repeated), stamp(saved))
            await call("document", action="undo", **stamp(saved))
            self.assertEqual((await call("overview"))["counts"], {"Structure": 4})
