"""Sync test facade over the project HTTPX ASGI transport (no sockets)."""

from contextlib import ExitStack
from functools import partial

import httpx
from anyio import run
from anyio.from_thread import start_blocking_portal


class TestClient:
    __test__ = False

    def __init__(self, app, base_url="http://testserver"):
        self.app = app
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=base_url,
            trust_env=False,
            follow_redirects=True,
        )
        self.headers = self.client.headers
        self.cookies = self.client.cookies
        self.portal = None

    def __enter__(self):
        with ExitStack() as stack:
            self.portal = stack.enter_context(start_blocking_portal())
            wrap = self.portal.wrap_async_context_manager
            stack.enter_context(wrap(self.client))
            stack.enter_context(wrap(self.app.router.lifespan_context(self.app)))
            self.stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        return self.stack.__exit__(*exc)

    def request(self, method, url, **kwargs):
        send = partial(self.client.request, method, url, **kwargs)
        return self.portal.call(send) if self.portal else run(send)

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def put(self, url, **kwargs):
        return self.request("PUT", url, **kwargs)

    def delete(self, url, **kwargs):
        return self.request("DELETE", url, **kwargs)
