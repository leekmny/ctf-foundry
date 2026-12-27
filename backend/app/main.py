"""Loopback-only learning portal. Sandbox state is deliberately separate."""

import json
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .database import ROOT, init_db
from .routers import challenges, stats, submissions
from .service import FoundryError

ORIGINS = [
    f"http://{host}:{port}"
    for port in (5106, 8107)
    for host in ("localhost", "127.0.0.1")
]
MAX_BODY = 8192


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


def error(status, code, message, headers=None):
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}},
        headers=headers,
    )


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


class LocalRequests:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)

        async def uncached(message):
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        if scope["method"] != "POST":
            return await self.app(scope, receive, uncached)
        request = Request(scope, receive)
        origin = request.headers.get("origin")
        if origin is not None and origin not in ORIGINS:
            return await error(403, "ORIGIN_DENIED", "로컬 학습 포털을 사용하세요.")(
                scope, receive, uncached
            )
        try:
            size = int(request.headers.get("content-length", "0"))
            if size < 0:
                raise ValueError
            if size > MAX_BODY:
                return await error(413, "TOO_LARGE", "요청 크기를 줄이세요.")(
                    scope, receive, uncached
                )
            if (
                request.headers.get("content-type", "").split(";")[0].strip().lower()
                != "application/json"
            ):
                return await error(415, "INVALID_TYPE", "JSON으로 제출하세요.")(
                    scope, receive, uncached
                )
            data = bytearray()
            async for part in request.stream():
                if len(data) + len(part) > MAX_BODY:
                    return await error(413, "TOO_LARGE", "요청 크기를 줄이세요.")(
                        scope, receive, uncached
                    )
                data.extend(part)
            fields = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_fields)
            if not isinstance(fields, dict):
                raise TypeError
            json.dumps(fields, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, RecursionError):
            return await error(
                422, "INVALID_REQUEST", "입력 항목과 형식을 확인하세요."
            )(scope, receive, uncached)

        async def replay():
            return {"type": "http.request", "body": bytes(data), "more_body": False}

        return await self.app(scope, replay, uncached)


app = FastAPI(title="CTF Foundry", lifespan=lifespan)
app.add_middleware(LocalRequests)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
    expose_headers=["Retry-After"],
)


@app.exception_handler(FoundryError)
async def portal_error(request, exc):
    headers = (
        {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
    )
    return error(exc.status, exc.code, exc.message, headers)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error(422, "INVALID_REQUEST", "입력 항목과 형식을 확인하세요.")


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error(exc.status_code, "HTTP_ERROR", "요청 주소와 형식을 확인하세요.")


@app.exception_handler(sqlite3.Error)
@app.exception_handler(OSError)
async def storage_error(request, exc):
    return error(503, "STORAGE_ERROR", "실습 파일과 로컬 저장소를 확인하세요.")


for module in (challenges, submissions, stats):
    app.include_router(module.router)

bundle = ROOT / "frontend" / "dist"
if (bundle / "index.html").is_file():
    app.mount("/", StaticFiles(directory=bundle, html=True), name="portal")
