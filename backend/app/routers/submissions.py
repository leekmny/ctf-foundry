"""Manual tokens and multiple choice share one transaction and rate limiter."""

from fastapi import APIRouter

from .. import service
from ..models import Selection, SubmissionRequest, SubmissionResponse

router = APIRouter(prefix="/api", tags=["제출"])


@router.post("/submissions", response_model=SubmissionResponse)
def submit(request: SubmissionRequest):
    return service.submit(request.challenge_id, request.token.get_secret_value())


@router.post("/challenges/{challenge_id}/select", response_model=SubmissionResponse)
def select_choice(challenge_id: str, request: Selection):
    return service.submit(challenge_id, label=request.label)
