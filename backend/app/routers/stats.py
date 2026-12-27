"""Portal and sandbox availability, plus the local learning record."""

from fastapi import APIRouter

from .. import service
from ..models import Progress

router = APIRouter(prefix="/api", tags=["학습 현황"])


@router.get("/health")
def health():
    return service.health()


@router.get("/stats/progress", response_model=Progress)
def progress():
    return service.progress()
