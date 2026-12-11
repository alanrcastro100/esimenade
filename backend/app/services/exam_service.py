from datetime import datetime, timezone
import shutil

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import IMAGES_DIR
from app.models.exam import Exam, ExamStatus
from app.models.question import Question, QuestionImage
from app.models.user import User
from app.schemas.exam import (
    AdminExamDetail,
    AdminExamSummary,
    AdminQuestionResponse,
    AdminQuestionUpdate,
    ExamUploadResponse,
    QuestionImageResponse,
)
from app.services.pdf_extractor import InvalidPDFError, extract_exam_from_pdf


def _serialize_question(question: Question) -> AdminQuestionResponse:
    return AdminQuestionResponse(
        id=question.id,
        exam_id=question.exam_id,
        number=question.number,
        statement=question.statement,
        option_a=question.option_a,
        option_b=question.option_b,
        option_c=question.option_c,
        option_d=question.option_d,
        option_e=question.option_e,
        correct_option=question.correct_option,  # type: ignore[arg-type]
        has_warnings=question.has_warnings,
        warning_message=question.warning_message,
        images=[
            QuestionImageResponse(
                id=img.id,
                url=f"/media/{img.file_path}",
                display_order=img.display_order,
            )
            for img in question.images
        ],
    )


def serialize_exam_summary(exam: Exam) -> AdminExamSummary:
    questions = exam.questions
    answered_key_count = sum(1 for q in questions if q.correct_option in {"A", "B", "C", "D", "E"})
    warnings_count = sum(1 for q in questions if q.has_warnings)
    return AdminExamSummary(
        id=exam.id,
        title=exam.title,
        year=exam.year,
        source_filename=exam.source_filename,
        status=exam.status,
        question_count=len(questions),
        answered_key_count=answered_key_count,
        warnings_count=warnings_count,
        created_at=exam.created_at,
        updated_at=exam.updated_at,
    )


def serialize_exam_detail(exam: Exam) -> AdminExamDetail:
    summary = serialize_exam_summary(exam)
    return AdminExamDetail(
        **summary.model_dump(),
        questions=[_serialize_question(q) for q in exam.questions],
    )


def _evaluate_question_warnings(question: Question) -> tuple[bool, str | None]:
    missing_options = [
        letter
        for letter, val in (
            ("A", question.option_a),
            ("B", question.option_b),
            ("C", question.option_c),
            ("D", question.option_d),
            ("E", question.option_e),
        )
        if not val.strip()
    ]
    issues: list[str] = []
    if not question.statement.strip():
        issues.append("enunciado vazio")
    if missing_options:
        issues.append(f"alternativa(s) {', '.join(missing_options)} vazia(s)")
    if issues:
        return True, f"Revisar extração: {'; '.join(issues)}."
    return False, None


def get_exam_or_404(db: Session, exam_id: int) -> Exam:
    exam = db.scalar(
        select(Exam)
        .options(selectinload(Exam.questions).selectinload(Question.images))
        .where(Exam.id == exam_id)
    )
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Prova não encontrada.")
    return exam


def list_exams(db: Session) -> list[AdminExamSummary]:
    exams = db.scalars(
        select(Exam)
        .options(selectinload(Exam.questions))
        .order_by(Exam.created_at.desc())
    ).all()
    return [serialize_exam_summary(e) for e in exams]


def create_exam_from_upload(
    db: Session,
    *,
    filename: str,
    pdf_bytes: bytes,
    title: str,
    year: int,
    admin_user: User,
) -> ExamUploadResponse:
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Apenas arquivos no formato PDF (.pdf) são aceitos.",
        )

    try:
        extraction = extract_exam_from_pdf(pdf_bytes)
    except InvalidPDFError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    exam = Exam(
        title=title.strip(),
        year=year,
        source_filename=filename,
        status=ExamStatus.DRAFT,
        created_by=admin_user.id,
    )
    db.add(exam)
    db.flush()

    exam_images_dir = IMAGES_DIR / str(exam.id)
    extracted_images_count = 0

    for eq in extraction.questions:
        question = Question(
            exam_id=exam.id,
            number=eq.number,
            statement=eq.statement,
            option_a=eq.option_a,
            option_b=eq.option_b,
            option_c=eq.option_c,
            option_d=eq.option_d,
            option_e=eq.option_e,
            has_warnings=eq.has_warnings,
            warning_message=eq.warning_message,
        )
        db.add(question)
        db.flush()

        if eq.images:
            exam_images_dir.mkdir(parents=True, exist_ok=True)
            for order_idx, img in enumerate(eq.images):
                img_filename = f"q{eq.number}_{question.id}_{order_idx}.{img.ext}"
                disk_path = exam_images_dir / img_filename
                disk_path.write_bytes(img.content)
                rel_path = f"images/{exam.id}/{img_filename}"
                db.add(
                    QuestionImage(
                        question_id=question.id,
                        file_path=rel_path,
                        display_order=order_idx,
                    )
                )
                extracted_images_count += 1

    db.commit()
    reloaded = get_exam_or_404(db, exam.id)
    return ExamUploadResponse(
        exam=serialize_exam_summary(reloaded),
        extraction_time_ms=extraction.extraction_time_ms,
        page_count=extraction.page_count,
        extracted_images_count=extracted_images_count,
        message=(
            f"Arquivo '{filename}' recebido e processado automaticamente: "
            f"{len(reloaded.questions)} questões extraídas em {extraction.extraction_time_ms} ms."
        ),
    )


def update_question(db: Session, question_id: int, payload: AdminQuestionUpdate) -> AdminQuestionResponse:
    question = db.scalar(
        select(Question)
        .options(selectinload(Question.images), selectinload(Question.exam))
        .where(Question.id == question_id)
    )
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Questão não encontrada.")

    if payload.statement is not None:
        question.statement = payload.statement.strip()
    if payload.option_a is not None:
        question.option_a = payload.option_a.strip()
    if payload.option_b is not None:
        question.option_b = payload.option_b.strip()
    if payload.option_c is not None:
        question.option_c = payload.option_c.strip()
    if payload.option_d is not None:
        question.option_d = payload.option_d.strip()
    if payload.option_e is not None:
        question.option_e = payload.option_e.strip()

    if payload.clear_correct_option:
        question.correct_option = None
        if question.exam.status == ExamStatus.PUBLISHED:
            question.exam.status = ExamStatus.DRAFT
    elif payload.correct_option is not None:
        question.correct_option = payload.correct_option

    has_warnings, warning_message = _evaluate_question_warnings(question)
    question.has_warnings = has_warnings
    question.warning_message = warning_message
    if has_warnings and question.exam.status == ExamStatus.PUBLISHED:
        question.exam.status = ExamStatus.DRAFT
    question.updated_at = datetime.now(timezone.utc)
    question.exam.updated_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(question)
    return _serialize_question(question)


def delete_question(db: Session, question_id: int) -> None:
    question = db.scalar(
        select(Question)
        .options(selectinload(Question.images), selectinload(Question.exam).selectinload(Exam.questions))
        .where(Question.id == question_id)
    )
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Questão não encontrada.")

    for img in question.images:
        disk_path = IMAGES_DIR.parent / img.file_path
        if disk_path.exists():
            disk_path.unlink(missing_ok=True)

    exam = question.exam
    remaining = len(exam.questions) - 1
    if remaining == 0 and exam.status == ExamStatus.PUBLISHED:
        exam.status = ExamStatus.DRAFT
    exam.updated_at = datetime.now(timezone.utc)

    db.delete(question)
    db.commit()


def delete_question_image(db: Session, question_id: int, image_id: int) -> None:
    img = db.scalar(
        select(QuestionImage).where(
            QuestionImage.id == image_id,
            QuestionImage.question_id == question_id,
        )
    )
    if img is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Imagem não encontrada.")

    disk_path = IMAGES_DIR.parent / img.file_path
    if disk_path.exists():
        disk_path.unlink(missing_ok=True)

    db.delete(img)
    db.commit()


def publish_exam(db: Session, exam_id: int) -> AdminExamSummary:
    exam = get_exam_or_404(db, exam_id)
    if not exam.questions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Não é possível liberar uma prova sem questões.",
        )

    missing_key = [q.number for q in exam.questions if q.correct_option not in {"A", "B", "C", "D", "E"}]
    if missing_key:
        nums = ", ".join(str(n) for n in missing_key[:10])
        suffix = "..." if len(missing_key) > 10 else ""
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Todas as questões precisam ter gabarito homologado antes da liberação. "
                f"Pendentes ({len(missing_key)}): {nums}{suffix}."
            ),
        )

    incomplete_text = [
        q.number
        for q in exam.questions
        if not (
            q.statement.strip()
            and q.option_a.strip()
            and q.option_b.strip()
            and q.option_c.strip()
            and q.option_d.strip()
            and q.option_e.strip()
        )
    ]
    if incomplete_text:
        nums = ", ".join(str(n) for n in incomplete_text[:10])
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Existem questões com enunciado ou alternativas vazias: {nums}.",
        )

    flagged = [q.number for q in exam.questions if q.has_warnings]
    if flagged:
        nums = ", ".join(str(n) for n in flagged[:10])
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Existem questões com avisos de extração pendentes de revisão: {nums}.",
        )

    exam.status = ExamStatus.PUBLISHED
    exam.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(exam)
    return serialize_exam_summary(exam)


def unpublish_exam(db: Session, exam_id: int) -> AdminExamSummary:
    exam = get_exam_or_404(db, exam_id)
    exam.status = ExamStatus.DRAFT
    exam.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(exam)
    return serialize_exam_summary(exam)


def delete_exam(db: Session, exam_id: int) -> None:
    exam = get_exam_or_404(db, exam_id)
    exam_images_dir = IMAGES_DIR / str(exam.id)
    db.delete(exam)
    db.commit()
    if exam_images_dir.exists():
        shutil.rmtree(exam_images_dir, ignore_errors=True)
