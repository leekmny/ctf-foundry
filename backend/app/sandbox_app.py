"""Loopback-only exercises. Independent from portal storage, submissions and seeds."""

import json

from fastapi import FastAPI, HTTPException, Request
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .content import web

MAX_BODY = 1024
ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5106, 8107, 8108)
]
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)


@app.get("/api/health")
def health():
    return {"status": "ok", "modules": len(web.LABS)}


def _known(cid: str):
    if cid not in web.LABS:
        raise HTTPException(404, "등록된 웹 실습을 선택하세요.")


@app.get("/sandbox/{cid}")
def scenario(cid: str):
    _known(cid)
    return web.exercise(cid)


def _choice(pairs):
    if len(pairs) != 1 or pairs[0][0] != "choice_id":
        raise ValueError
    return dict(pairs)


@app.post("/sandbox/{cid}")
async def answer(cid: str, request: Request):
    _known(cid)
    origin = request.headers.get("origin")
    if origin is not None and origin not in ORIGINS:
        raise HTTPException(403, "로컬 포털에서만 실습할 수 있습니다.")
    if (
        request.headers.get("content-type", "").partition(";")[0].strip().lower()
        != "application/json"
    ):
        raise HTTPException(415, "JSON 형식으로 보내세요.")
    try:
        size = int(request.headers.get("content-length", "0"))
        if size < 0:
            raise ValueError
        if size > MAX_BODY:
            raise HTTPException(413, "요청 내용을 줄여 주세요.")
        buf = bytearray()
        async for part in request.stream():
            if len(buf) + len(part) > MAX_BODY:
                raise HTTPException(413, "요청 내용을 줄여 주세요.")
            buf.extend(part)
        data = json.loads(buf.decode("utf-8"), object_pairs_hook=_choice)
        if not isinstance(data, dict) or data.get("choice_id") not in (
            "A",
            "B",
            "C",
            "D",
        ):
            raise ValueError
    except (ValueError, RecursionError):
        raise HTTPException(422, "등록된 선택지 하나만 제출해 주세요.") from None
    return web.observe(cid, data["choice_id"])
