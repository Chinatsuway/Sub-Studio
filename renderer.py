from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from contextlib import AsyncExitStack, contextmanager
from functools import cache

from installation import BASE, PORTABLE


@cache
def prepare_chromium():
    if PORTABLE:
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(BASE / "runtime/browsers")
        return
    result = subprocess.run(
        [sys.executable, "-B", "-m", "playwright", "install", "--only-shell", "--no-remove", "chromium"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        reason = (result.stderr or result.stdout).decode("utf-8", "replace").strip()
        raise ValueError(f"安装 Playwright Chromium 失败。{reason}")


@contextmanager
def browser_session():
    from playwright.sync_api import sync_playwright

    prepare_chromium()
    with sync_playwright() as api:
        with api.chromium.launch(headless=True) as browser:
            yield browser


class Renderer:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}/render.html"
        self.lock = asyncio.Lock()
        self.stack = AsyncExitStack()
        self.page = None
        self.last_draw = 0.0

    async def _start(self):
        from playwright.async_api import async_playwright

        await asyncio.to_thread(prepare_chromium)
        api = await self.stack.enter_async_context(async_playwright())
        browser = await self.stack.enter_async_context(await api.chromium.launch(headless=True))
        context = await self.stack.enter_async_context(await browser.new_context())
        self.page = await context.new_page()
        await self.page.goto(self.url)

    async def _release(self):
        self.page = None
        await self.stack.aclose()

    async def close(self):
        async with self.lock:
            await self._release()

    async def release_idle(self):
        if self.lock.locked():
            return
        async with self.lock:
            if self.page and time.monotonic() - self.last_draw > 120:
                await self._release()

    async def render(self, options):
        from playwright.async_api import Error

        async with self.lock:
            try:
                if self.page is None or self.page.is_closed():
                    await self._release()
                    await self._start()
                result = await self.page.evaluate("opts => window.renderBlueprint(opts)", options)
                self.last_draw = time.monotonic()
                return result
            except BaseException as exc:
                await self._release()
                if isinstance(exc, Error):
                    raise ValueError(f"蓝图渲染失败 · {str(exc).splitlines()[0]}") from exc
                raise
