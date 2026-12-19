"""Process-lifetime HTTP pools. Construction loads TLS roots but makes no requests."""
import asyncio
import logging

import httpx


class Pool:
    def __init__(self, **options):
        self.options = options
        self.client = None
        self.lock = asyncio.Lock()

    async def get(self):
        if self.client is None:
            async with self.lock:
                if self.client is None:
                    self.client = await asyncio.to_thread(httpx.AsyncClient, **self.options)
        return self.client

    async def close(self):
        if self.client is not None:
            await self.client.aclose()
            self.client = None


# Do not send the DeepSeek key on local requests or use system proxies for audio.
cloud = Pool(timeout=60.0)
local = Pool(timeout=600.0, trust_env=False)


async def prepare():
    try:
        await asyncio.gather(cloud.get(), local.get())
    except Exception as exc:
        logging.warning("HTTP pool initialization failed (%s)", type(exc).__name__)


async def close():
    await asyncio.gather(cloud.close(), local.close())
