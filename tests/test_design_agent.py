import asyncio
import base64
import json
import os
import socket
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from installation import BASE
from tests.test_auto_agent import GAME, stamp

OPS = [
    {"op": "add", "identifier": "button", "x": -200, "y": 160, "as": "button"},
    {"op": "add", "identifier": "lightcomponent", "x": 200, "y": -64, "as": "lamp"},
    {
        "op": "connect",
        "from": ["button", "signal_out"],
        "to": ["lamp", "toggle"],
        "as": "feed",
        "wire": "bluewire",
        "via": {"x": 32},
        "attrs": {"HiddenInGame": True},
        "wireAttrs": {"Width": 0.75, "UseSpriteDepth": True},
    },
    {"op": "add", "identifier": "coilgun", "x": 0, "y": 325, "as": "gun"},
    {"op": "set", "id": "gun", "component": "Turret", "attrs": {"RotationLimits": [315, 405]}},
]


@unittest.skipUnless(
    (GAME / "Content/Submarines/Dugong.sub").is_file(),
    "需要本机游戏。",
)
class DesignAgentTests(unittest.TestCase):
    def test_design_analysis(self):
        asyncio.run(self.exercise())

    async def exercise(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        from server import LocalEditor

        with TemporaryDirectory() as folder, socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            self.path = path = Path(folder)
            self.env = {"SUBSTUDIO_PORT": str(port)}
            self.command = ["cmd.exe", "/d", "/c", str(BASE / "Agent.cmd")]
            params = StdioServerParameters(
                command=self.command[0], args=[*self.command[1:], "mcp"], env=self.env, cwd=path
            )
            editor = LocalEditor(
                GAME, port, path / "Projects", extracted=path / "Save/sub", desktop=path / "Desktop"
            )
            server = editor.create_server()
            service = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                while not server.started:
                    if service.done():
                        await service
                        self.fail("未能启动独立测试服务。")
                    await asyncio.sleep(0.05)
                async with stdio_client(params) as streams, ClientSession(*streams) as client:
                    self.client = client
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools["analyze"].annotations.readOnlyHint)
                    state = await self.stock()
                    await self.preview(state)
            finally:
                server.should_exit = True
                await service

    async def call(self, tool, **options):
        reply = await self.client.call_tool(tool, options)
        self.assertFalse(reply.isError, reply.content[-1])
        data = reply.structuredContent
        if tool in ("analyze", "snapshot"):
            key = options["mode"]
            self.assertIn(key, data)
            images = [item for item in reply.content if item.type == "image"]
            if options.get("image", True):
                self.assertEqual(data["renderedMode"], key)
                self.assertEqual(len(images), 1)
                self.assertEqual(images[0].mimeType, "image/png")
                with Image.open(BytesIO(base64.b64decode(images[0].data))) as png:
                    self.assertEqual(png.size, (data["width"], data["height"]))
                    png.verify()
            else:
                self.assertEqual(images, [])
        return data

    async def cli(self, *args):
        proc = await asyncio.create_subprocess_exec(
            *self.command,
            *args,
            cwd=self.path,
            env={**os.environ, **self.env},
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        out, err = await proc.communicate()
        self.assertEqual(proc.returncode, 0, err)
        result = json.loads(out)
        if "--out" in args:
            file = Path(args[args.index("--out") + 1])
            self.assertEqual(Path(result["path"]), file)
            with Image.open(file) as png:
                self.assertEqual(png.size, (result["width"], result["height"]))
                png.verify()
        return result

    async def stock(self):
        empty = await self.call("overview", section="status")
        self.assertFalse(empty["hasDocument"])
        prefs = await self.call("editor_settings")
        self.assertEqual(prefs["settings"], (await self.cli("settings"))["settings"])
        updated = await self.call(
            "editor_settings",
            changes={"snapping": {"tolerance": 9}, "circuit": {"columnGap": 40}},
            **stamp(empty),
        )
        self.assertEqual(updated["settings"]["snapping"]["tolerance"], 9)
        self.assertEqual(updated["settings"]["circuit"]["columnGap"], 40)
        self.assertEqual(stamp(empty), stamp(updated))
        library = await self.call("search", source="library", origin="vanilla", kind="Player", q="Dugong")
        key = next(s["key"] for s in library["items"] if s["file"] == "Dugong.sub")
        peek = await self.call("analyze", mode="coverage", key=key, image=False)
        self.assertEqual(sorted(t["id"] for t in peek["coverage"]["turrets"]), [4, 6])
        self.assertEqual(stamp(empty), stamp(await self.call("overview")))
        self.assertFalse((await self.call("overview"))["hasDocument"])
        state = await self.call("document", action="open", key=key, **stamp(empty))
        stale = await self.client.call_tool(
            "editor_settings", dict(changes={"circuit": {"rowGap": 0}}, **stamp(empty))
        )
        self.assertTrue(stale.isError)
        assumed = await self.call("analyze", mode="coverage", hypothetical={"2": "coilgun"}, image=False)
        base = peek["coverage"]
        self.assertNotIn("hypothetical", base)
        self.assertEqual([m["id"] for m in base["mounts"]], [2])
        trial = assumed["coverage"]
        self.assertEqual(trial["comparison"]["before"]["blind"], base["blind"])
        self.assertGreater(trial["comparison"]["coveredDelta"], 0)
        self.assertTrue(any(t.get("hypothetical") and t["id"] == 2 for t in trial["turrets"]))
        self.assertEqual(
            (await self.cli("analyze", "coverage", "--mount", "2", "coilgun"))["coverage"], trial
        )
        failed = await self.client.call_tool(
            "analyze", dict(mode="coverage", hypothetical={"2": "railgun"}, image=False)
        )
        self.assertTrue(failed.isError)
        self.assertEqual(stamp(state), stamp(await self.call("overview")))

        for mode, ids in (("coverage", [4, 6]), ("wire", [591]), ("trace", [203])):
            params = dict(mode=mode, ids=ids, **stamp(state))
            raw = await self.call("analyze", **params, image=False)
            photo = await self.call("snapshot", **params, width=960, height=540)
            self.assertEqual(photo[mode], raw[mode])
            cli = await self.cli(
                "analyze", mode, "--ids", *map(str, ids), "--out", str(self.path / f"蓝图-{mode}.png")
            )
            self.assertEqual(cli[mode], raw[mode])
            self.assertEqual(stamp(cli), stamp(state))
            if mode == "coverage":
                self.assertEqual(raw[mode], peek[mode])
            if mode == "trace":
                self.assertIn(267, raw[mode]["sources"])
                self.assertTrue(any(e["wire"] == 591 for e in raw[mode]["edges"]))
            if mode == "wire":
                self.assertEqual(raw[mode]["id"], 591)
                self.assertEqual(
                    {(e["id"], e["pin"]) for e in raw[mode]["ends"]}, {(329, "power"), (203, "power_in")}
                )
        trigger = await self.cli("analyze", "trace", "--ids", "267", "--pin", "shutdown")
        self.assertEqual(trigger["trace"]["sources"], [154])
        self.assertNotIn("path", trigger)
        self.assertEqual(stamp(state), stamp(await self.call("overview")))
        return state

    async def preview(self, state):
        new = await self.call("document", action="new", name="设计测试", kind="Player", **stamp(state))
        before = stamp(new)
        checks = [
            dict(mode="wire", ids=["feed"]),
            dict(mode="coverage", ids=["gun"]),
            dict(mode="trace", ids=["lamp"], pin="toggle"),
        ]
        reports = {}
        for params in checks:
            mode = params["mode"]
            args = dict(**params, operations=OPS, **before)
            trial = await self.call("analyze", **args, image=False)
            self.assertFalse(trial["result"]["committed"])
            picture = await self.call("analyze", **args, width=960, height=540)
            self.assertEqual(picture[mode], trial[mode])
            snapshot = await self.call("snapshot", **args, width=960, height=540)
            self.assertEqual(snapshot[mode], trial[mode])
            reports[mode] = trial[mode]
            self.assertEqual(stamp(trial), before)
        command = dict(action="analyze", **before, operations=OPS, **checks[2])
        request = self.path / "反查.json"
        request.write_text(json.dumps(command, ensure_ascii=False), encoding="utf-8")
        cli = await self.cli("call", "@" + str(request))
        self.assertEqual(cli["trace"], reports["trace"])
        self.assertEqual(stamp(await self.call("overview")), before)
        preview = await self.call("edit", operations=OPS, **before)
        ids = preview["result"]["aliases"]
        self.assertEqual(reports["wire"]["id"], ids["feed"])
        self.assertTrue(reports["wire"]["hidden"])
        self.assertEqual([p[0] for p in reports["wire"]["nodes"][1:-1]], [32, 32])
        self.assertEqual(reports["wire"]["direction"], [ids["button"], ids["lamp"]])
        self.assertEqual(reports["coverage"]["turrets"][0]["limits"], [315, 405])
        self.assertEqual(reports["trace"]["sources"], [ids["button"]])
        self.assertEqual(reports["trace"]["pin"], "toggle")
        self.assertEqual(reports["trace"]["edges"][0]["wire"], ids["feed"])
        saved = await self.call("edit", operations=OPS, dryRun=False, **before)
        self.assertTrue(saved["result"]["committed"])
        self.assertEqual(saved["result"]["aliases"], ids)
        self.assertEqual(saved["revision"], before["revision"] + 1)
        for params in checks:
            old = dict(**params, **before, operations=OPS, image=False)
            self.assertTrue((await self.client.call_tool("analyze", old)).isError)
            current = {**params, "ids": [ids[s] for s in params["ids"]]}
            data = await self.call("analyze", **current, image=False, **stamp(saved))
            self.assertEqual(data[params["mode"]], reports[params["mode"]])
        wire = (await self.call("inspect", ids=[ids["feed"]]))["items"][0]
        attrs = next(c["attrs"] for c in wire["components"] if c["name"].lower() == "wire")
        self.assertEqual(float(attrs["Width"]), 0.75)
        self.assertEqual(attrs["UseSpriteDepth"].lower(), "true")
        restored = await self.call("document", action="undo", **stamp(saved))
        after = await self.call("overview")
        self.assertEqual(stamp(after), stamp(restored))
        self.assertEqual(after["counts"], {})
