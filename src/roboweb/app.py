import asyncio
import inspect
import logging
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from roboweb.errors import HTTPError
from roboweb.response import JSONResponse
from roboweb.router import Router

logger = logging.getLogger(__name__)


class App:
    def __init__(self, workers=4):
        self.router = Router()
        self.middlewares = []
        self.executor = ThreadPoolExecutor(max_workers=workers)
        self.startup_callbacks = []
        self.shutdown_callbacks = []


    def route(self, method, path):
        def decorator(handler):
            self.router.add(method, path, handler)
            return handler

        return decorator

    def get(self, path):
        return self.route("GET", path)

    def post(self, path):
        return self.route("POST", path)

    def delete(self, path):
        return self.route("DELETE", path)


    def middleware(self, func):
        self.middlewares.append(func)
        return func


    async def dispatch(self, request):
        async def endpoint(request):
            handler, kwargs = self.router.resolve(
                request.method, request.path
            )

            if inspect.iscoroutinefunction(handler):
                return await handler(request, **kwargs)

            loop = asyncio.get_running_loop()

            return await loop.run_in_executor(
                self.executor,
                partial(handler, request, **kwargs),
            )

        call_next = endpoint

        for middleware in reversed(self.middlewares):
            call_next = partial(middleware, call_next=call_next)

        try:
            return await call_next(request)
        except HTTPError as exc:
            return JSONResponse(
                {"error": exc.message},
                status=exc.status,
            )
        except Exception:
            logger.exception("Request handler failed")
            return JSONResponse(
                {"error": "Internal Server Error"},
                status=500,
            )


    def on_startup(self, callback):
        self.startup_callbacks.append(callback)
        return callback


    def on_shutdown(self, callback):
        self.shutdown_callbacks.append(callback)
        return callback


    def run(self, host="127.0.0.1", port=8080):
        from roboweb.server import serve

        try:
            asyncio.run(serve(self, host, port))
        except KeyboardInterrupt:
            pass
