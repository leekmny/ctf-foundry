"""Catalog, validated binary downloads and controlled rebuilds."""

from fastapi import APIRouter, Response

from .. import service
from ..models import BuildRequest, BuildResult, Collection, Detail, Track

router = APIRouter(prefix="/api", tags=["학습 자료"])


@router.get("/challenges", response_model=Collection)
def list_challenges(track: Track | None = None):
    return {"items": service.challenges(track)}


@router.get("/challenges/{challenge_id}", response_model=Detail)
def challenge(challenge_id: str):
    return service.detail(challenge_id)


@router.get(
    "/challenges/{challenge_id}/artifact",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/zip": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
def artifact(challenge_id: str):
    name, data = service.download(challenge_id)
    return Response(
        content=data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/factory/rebuild", response_model=BuildResult)
def rebuild(request: BuildRequest):
    return service.rebuild(request.seed)
