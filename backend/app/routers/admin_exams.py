from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.models.user import User
from app.schemas.exam import (
    AdminExamDetail,
    AdminExamSummary,
    AdminExamUpdate,
    ExamUploadResponse,
)
from app.services import exam_service


router = APIRouter(prefix="/admin/exams", tags=["Admin - Provas"])


@router.get("", response_model=list[AdminExamSummary])
def list_admin_exams(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AdminExamSummary]:
    return exam_service.list_exams(db)


@router.post("/upload", response_model=ExamUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_exam_pdf(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=2, max_length=200),
    year: int = Form(..., ge=1990, le=2100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ExamUploadResponse:
    pdf_bytes = await file.read()
    return exam_service.create_exam_from_upload(
        db,
        filename=file.filename or "prova.pdf",
        pdf_bytes=pdf_bytes,
        title=title,
        year=year,
        admin_user=admin,
    )


@router.get("/{exam_id}", response_model=AdminExamDetail)
def get_admin_exam(
    exam_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminExamDetail:
    exam = exam_service.get_exam_or_404(db, exam_id)
    return exam_service.serialize_exam_detail(exam)


@router.patch("/{exam_id}", response_model=AdminExamSummary)
def update_admin_exam(
    exam_id: int,
    payload: AdminExamUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminExamSummary:
    exam = exam_service.get_exam_or_404(db, exam_id)
    if payload.title is not None:
        exam.title = payload.title.strip()
    if payload.year is not None:
        exam.year = payload.year
    exam.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(exam)
    return exam_service.serialize_exam_summary(exam)


@router.post("/{exam_id}/publish", response_model=AdminExamSummary)
def publish_admin_exam(
    exam_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminExamSummary:
    return exam_service.publish_exam(db, exam_id)


@router.post("/{exam_id}/unpublish", response_model=AdminExamSummary)
def unpublish_admin_exam(
    exam_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AdminExamSummary:
    return exam_service.unpublish_exam(db, exam_id)


@router.delete("/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_admin_exam(
    exam_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    exam_service.delete_exam(db, exam_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
