from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.user import User
from app.schemas.exam import AdminQuestionResponse, AdminQuestionUpdate
from app.services import exam_service


router = APIRouter(prefix="/admin/questions", tags=["Admin - Questões"])


@router.patch("/{question_id}", response_model=AdminQuestionResponse)
def update_admin_question(
    question_id: int,
    payload: AdminQuestionUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminQuestionResponse:
    return exam_service.update_question(db, question_id, payload)


@router.delete("/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_question(
    question_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    exam_service.delete_question(db, question_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{question_id}/images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_question_image(
    question_id: int,
    image_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    exam_service.delete_question_image(db, question_id, image_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
