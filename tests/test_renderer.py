import asyncio
import time
import unittest
from unittest.mock import patch

from agent import Client
from renderer import Renderer, browser_session


class BrowserTests(unittest.TestCase):
    def test_failure_closes_browser(self):
        with self.assertRaisesRegex(RuntimeError, "test failure"):
            with browser_session() as browser:
                page = browser.new_page()
                self.assertTrue(page.evaluate("!!document.createElement('canvas').getContext('webgl2')"))
                self.assertTrue(page.screenshot().startswith(b"\x89PNG"))
                raise RuntimeError("test failure")
        self.assertTrue(page.is_closed())
        self.assertFalse(browser.is_connected())

    def test_other_service_is_rejected(self):
        client = Client()
        for health in ({"service": "SubStudio"}, {"service": "SubStudio", "installation": "other"}):
            with patch.object(client, "_send", return_value=health):
                with self.assertRaisesRegex(RuntimeError, "其他版本或目录"):
                    client._request()


class RendererTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.renderer = Renderer(0)
        self.renderer.url = "data:text/html,<script>window.renderBlueprint = opts => opts.value</script>"
        self.addAsyncCleanup(self.renderer.close)

    async def test_error_recovery_and_idle(self):
        renderer = self.renderer
        self.assertEqual(await renderer.render({"value": 1}), 1)
        page = renderer.page
        await page.evaluate("delete window.renderBlueprint")
        with self.assertRaises(ValueError):
            await renderer.render({})
        self.assertTrue(page.is_closed())
        self.assertIsNone(renderer.page)
        self.assertEqual(await renderer.render({"value": 2}), 2)
        page = renderer.page
        renderer.last_draw = time.monotonic() - 130
        await renderer.release_idle()
        self.assertTrue(page.is_closed())

    async def test_failed_navigation_closes_browser(self):
        self.renderer.url = "http://127.0.0.1:1/"
        with self.assertRaises(ValueError):
            await self.renderer.render({})
        self.assertIsNone(self.renderer.page)

    async def test_cancel_render(self):
        renderer = self.renderer
        await renderer.render({})
        page = renderer.page
        await page.evaluate("() => {window.renderBlueprint = () => new Promise(() => {window.started = true})}")
        task = asyncio.create_task(renderer.render({}))
        await page.wait_for_function("window.started")
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(page.is_closed())
        self.assertIsNone(renderer.page)
