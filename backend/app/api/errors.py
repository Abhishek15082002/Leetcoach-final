"""Turn expected problems into clear messages instead of "Internal Server Error".

Our own bugs still show up as 500s; these are the problems that aren't bugs:
LeetCode is down, or Docker (Postgres/Redis) isn't running.
"""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError

from app.connectors.leetcode import LeetCodeError
from app.core.crypto import CryptoNotConfiguredError

DOCKER_DOWN = "The database isn't running. Open Docker Desktop, wait a moment and try again."


def _answer(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def install(app: FastAPI) -> None:
    @app.exception_handler(LeetCodeError)
    def leetcode_problem(_: Request, error: LeetCodeError) -> JSONResponse:
        return _answer(502, str(error))

    @app.exception_handler(OperationalError)
    @app.exception_handler(RedisConnectionError)
    def docker_problem(_: Request, error: Exception) -> JSONResponse:
        return _answer(503, DOCKER_DOWN)

    @app.exception_handler(CryptoNotConfiguredError)
    def no_key(_: Request, error: CryptoNotConfiguredError) -> JSONResponse:
        return _answer(503, str(error))

    @app.exception_handler(RequestValidationError)
    def bad_input(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI normally repeats the input in its answer. Ours may be a login cookie: drop it.
        details = [{k: e[k] for k in ("type", "loc", "msg")} for e in error.errors()]
        return JSONResponse({"detail": jsonable_encoder(details)}, status_code=422)

    @app.middleware("http")
    async def refuse_null_characters(request: Request, call_next):
        # No real username or slug contains one, and Postgres can't store them.
        if "\x00" in request.url.path or "%00" in request.url.query:
            return _answer(400, "That address contains a character that isn't allowed.")
        return await call_next(request)
