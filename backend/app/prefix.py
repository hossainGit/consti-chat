"""Serve the API under a path prefix, for hosts that pass on the full public path."""


class PathPrefix:
    """With prefix "/api", a request for /api/chat reaches the /chat route.

    ``root_path`` is ASGI's name for "the part of the path in front of this app".
    """

    def __init__(self, app, prefix: str):
        self.app = app
        self.prefix = prefix

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            scope = {**scope, "root_path": self.prefix}
        await self.app(scope, receive, send)
