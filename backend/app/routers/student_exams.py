from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_student_or_admin
from app.models.user import User
from app.schemas.attempt import (
    AnswerSubmitRequest,
    AttemptCreateRequest,
    AttemptFinishResponse,
    AttemptStartResponse,
    AttemptStateResponse,
    SavedAnswerResponse,
    StudentExamSummary,
)
from app.services import attempt_service


router = APIRouter(tags=["Aluno - Simulados"])


@router.get("/exams", response_model=list[StudentExamSummary])
def list_available_exams(
    _current_user: User = Depends(require_student_or_admin),
    db: Session = Depends(get_db),
) -> list[StudentExamSummary]:
    return attempt_service.list_published_exams(db)


@router.post(
    "/exams/{exam_id}/attempts",
    response_model=AttemptStartResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_exam_attempt(
    exam_id: int,
    payload: AttemptCreateRequest,
    current_user: User = Depends(require_student_or_admin),
    db: Session = Depends(get_db),
) -> AttemptStartResponse:
    return attempt_service.start_attempt(
        db,
        exam_id=exam_id,
        payload=payload,
        current_user=current_user,
    )


@router.get("/attempts/{attempt_id}", response_model=AttemptStateResponse)
def get_exam_attempt(
    attempt_id: int,
    current_user: User = Depends(require_student_or_admin),
    db: Session = Depends(get_db),
) -> AttemptStateResponse:
    return attempt_service.get_attempt_state(
        db,
        attempt_id=attempt_id,
        current_user=current_user,
    )


@router.post("/attempts/{attempt_id}/answers", response_model=SavedAnswerResponse)
def submit_attempt_answer(
    attempt_id: int,
    payload: AnswerSubmitRequest,
    current_user: User = Depends(require_student_or_admin),
    db: Session = Depends(get_db),
) -> SavedAnswerResponse:
    return attempt_service.submit_answer(
        db,
        attempt_id=attempt_id,
        payload=payload,
        current_user=current_user,
    )


@router.post("/attempts/{attempt_id}/finish", response_model=AttemptFinishResponse)
def finish_exam_attempt(
    attempt_id: int,
    current_user: User = Depends(require_student_or_admin),
    db: Session = Depends(get_db),
) -> AttemptFinishResponse:
    return attempt_service.finish_attempt(
        db,
        attempt_id=attempt_id,
        current_user=current_user,
    )
