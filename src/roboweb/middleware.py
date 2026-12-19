import asyncio
import logging
from time import monotonic

from roboweb.errors import HTTPError
from roboweb.response import JSONResponse
from roboweb.server import validate_request

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT = 5.0


async def errors(request, call_next):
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


async def access_log(request, call_next):
    start = monotonic()
    response = await call_next(request)

    logger.info(
        "%s %s %s %.2f ms",
        request.method,
        request.path,
        response.status,
        (monotonic() - start) * 1000,
    )

    return response


async def timeout(request, call_next):
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            return await call_next(request)
    except TimeoutError as exc:
        raise HTTPError(503, "Request timeout") from exc


async def local_only(request, call_next):
    validate_request(request)
    return await call_next(request)
