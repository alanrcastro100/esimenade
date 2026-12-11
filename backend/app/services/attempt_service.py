from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models.attempt import Attempt, AttemptAnswer, AttemptStatus, CorrectionMode
from app.models.exam import Exam, ExamStatus
from app.models.question import Question
from app.models.user import User
from app.schemas.attempt import (
    AnswerSubmitRequest,
    AttemptCreateRequest,
    AttemptFinishResponse,
    AttemptQuestionDetail,
    AttemptStartResponse,
    AttemptStateResponse,
    EvaluatedAnswerResponse,
    SavedAnswerResponse,
    StudentExamSummary,
    StudentQuestionResponse,
    UnlockedAnswerResponse,
)
from app.schemas.exam import QuestionImageResponse


def _serialize_student_exam(exam: Exam) -> StudentExamSummary:
    return StudentExamSummary(
        id=exam.id,
        title=exam.title,
        year=exam.year,
        question_count=len(exam.questions),
    )


def _serialize_student_question(question: Question) -> StudentQuestionResponse:
    return StudentQuestionResponse(
        id=question.id,
        exam_id=question.exam_id,
        number=question.number,
        statement=question.statement,
        option_a=question.option_a,
        option_b=question.option_b,
        option_c=question.option_c,
        option_d=question.option_d,
        option_e=question.option_e,
        images=[
            QuestionImageResponse(
                id=img.id,
                url=f"/media/{img.file_path}",
                display_order=img.display_order,
            )
            for img in question.images
        ],
    )


def list_published_exams(db: Session) -> list[StudentExamSummary]:
    exams = db.scalars(
        select(Exam)
        .options(selectinload(Exam.questions))
        .where(Exam.status == ExamStatus.PUBLISHED)
        .order_by(Exam.year.desc(), Exam.created_at.desc())
    ).all()
    return [_serialize_student_exam(exam) for exam in exams]


def _get_published_exam_or_404(db: Session, exam_id: int) -> Exam:
    exam = db.scalar(
        select(Exam)
        .options(selectinload(Exam.questions).selectinload(Question.images))
        .where(Exam.id == exam_id, Exam.status == ExamStatus.PUBLISHED)
    )
    if exam is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Prova não encontrada ou não está liberada para simulado.",
        )
    return exam


def _get_owned_attempt_or_error(db: Session, attempt_id: int, current_user: User) -> Attempt:
    attempt = db.scalar(
        select(Attempt)
        .options(
            selectinload(Attempt.answers),
            selectinload(Attempt.exam)
            .selectinload(Exam.questions)
            .selectinload(Question.images),
        )
        .where(Attempt.id == attempt_id)
    )
    if attempt is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tentativa de simulado não encontrada.",
        )
    if attempt.student_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso negado: esta tentativa pertence a outro usuário.",
        )
    return attempt


def _ensure_exam_available(attempt: Attempt) -> None:
    """Fail secure: tentativa aberta não opera (nem revela gabarito) com a prova em revisão."""
    if attempt.status != AttemptStatus.COMPLETED and attempt.exam.status != ExamStatus.PUBLISHED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta prova está em revisão pelo professor. Tente novamente após a liberação.",
        )


def _commit_answer(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta questão já foi respondida. Recarregue o simulado.",
        ) from exc


def start_attempt(
    db: Session,
    *,
    exam_id: int,
    payload: AttemptCreateRequest,
    current_user: User,
) -> AttemptStartResponse:
    exam = _get_published_exam_or_404(db, exam_id)

    attempt = Attempt(
        exam_id=exam.id,
        student_id=current_user.id,
        correction_mode=payload.correction_mode,
        status=AttemptStatus.IN_PROGRESS,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return AttemptStartResponse(
        attempt_id=attempt.id,
        exam=_serialize_student_exam(exam),
        correction_mode=attempt.correction_mode,
        status=attempt.status,
        started_at=attempt.started_at,
        questions=[_serialize_student_question(q) for q in exam.questions],
    )


def get_attempt_state(
    db: Session,
    *,
    attempt_id: int,
    current_user: User,
) -> AttemptStateResponse:
    attempt = _get_owned_attempt_or_error(db, attempt_id, current_user)
    _ensure_exam_available(attempt)
    exam = attempt.exam
    questions_by_id = {q.id: q for q in exam.questions}

    ordered_answers = sorted(
        attempt.answers,
        key=lambda a: questions_by_id[a.question_id].number if a.question_id in questions_by_id else a.question_id,
    )

    serialized_answers: list[SavedAnswerResponse] = []
    for ans in ordered_answers:
        question = questions_by_id.get(ans.question_id)
        if question is None:
            continue

        expose_feedback = (
            attempt.status == AttemptStatus.COMPLETED
            or (attempt.correction_mode == CorrectionMode.IMMEDIATE and ans.is_locked)
        )
        if expose_feedback:
            if question.correct_option not in {"A", "B", "C", "D", "E"}:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="O gabarito desta prova está em revisão. Tente novamente mais tarde.",
                )
            is_correct = ans.selected_option == question.correct_option
            serialized_answers.append(
                EvaluatedAnswerResponse(
                    question_id=ans.question_id,
                    selected_option=ans.selected_option,  # type: ignore[arg-type]
                    is_locked=True,
                    is_correct=is_correct,
                    correct_option=question.correct_option,  # type: ignore[arg-type]
                )
            )
        else:
            serialized_answers.append(
                UnlockedAnswerResponse(
                    question_id=ans.question_id,
                    selected_option=ans.selected_option,  # type: ignore[arg-type]
                    is_locked=False,
                )
            )

    return AttemptStateResponse(
        attempt_id=attempt.id,
        exam=_serialize_student_exam(exam),
        correction_mode=attempt.correction_mode,
        status=attempt.status,
        started_at=attempt.started_at,
        completed_at=attempt.completed_at,
        questions=[_serialize_student_question(q) for q in exam.questions],
        answers=serialized_answers,
    )


def submit_answer(
    db: Session,
    *,
    attempt_id: int,
    payload: AnswerSubmitRequest,
    current_user: User,
) -> SavedAnswerResponse:
    attempt = _get_owned_attempt_or_error(db, attempt_id, current_user)

    if attempt.status == AttemptStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este simulado já foi finalizado e não aceita novas respostas.",
        )

    _ensure_exam_available(attempt)

    question = next((q for q in attempt.exam.questions if q.id == payload.question_id), None)
    if question is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Questão não encontrada nesta prova.",
        )

    existing = next((a for a in attempt.answers if a.question_id == question.id), None)

    if attempt.correction_mode == CorrectionMode.IMMEDIATE:
        if existing is not None and existing.is_locked:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esta questão já foi respondida e travada no modo de correção imediata.",
            )

        if question.correct_option not in {"A", "B", "C", "D", "E"}:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Questão da prova liberada não possui gabarito configurado.",
            )

        is_correct = payload.selected_option == question.correct_option
        now = datetime.now(timezone.utc)

        if existing is not None:
            existing.selected_option = payload.selected_option
            existing.is_correct = is_correct
            existing.is_locked = True
            existing.answered_at = now
        else:
            db.add(
                AttemptAnswer(
                    attempt_id=attempt.id,
                    question_id=question.id,
                    selected_option=payload.selected_option,
                    is_correct=is_correct,
                    is_locked=True,
                    answered_at=now,
                )
            )

        _commit_answer(db)
        return EvaluatedAnswerResponse(
            question_id=question.id,
            selected_option=payload.selected_option,
            is_locked=True,
            is_correct=is_correct,
            correct_option=question.correct_option,  # type: ignore[arg-type]
        )

    # Mode FINAL: upsert unlocked answer without exposing answer key
    if existing is not None and existing.is_locked:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta resposta já está travada e não pode ser alterada.",
        )

    now = datetime.now(timezone.utc)
    if existing is not None:
        existing.selected_option = payload.selected_option
        existing.is_correct = None
        existing.is_locked = False
        existing.answered_at = now
    else:
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                question_id=question.id,
                selected_option=payload.selected_option,
                is_correct=None,
                is_locked=False,
                answered_at=now,
            )
        )

    _commit_answer(db)
    return UnlockedAnswerResponse(
        question_id=question.id,
        selected_option=payload.selected_option,
        is_locked=False,
    )


def finish_attempt(
    db: Session,
    *,
    attempt_id: int,
    current_user: User,
) -> AttemptFinishResponse:
    attempt = _get_owned_attempt_or_error(db, attempt_id, current_user)
    _ensure_exam_available(attempt)
    questions = attempt.exam.questions
    # Validado antes de gravar qualquer coisa: relatório exige gabarito completo.
    if any(q.correct_option not in {"A", "B", "C", "D", "E"} for q in questions):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O gabarito desta prova está em revisão. Tente novamente mais tarde.",
        )
    answers_by_qid = {a.question_id: a for a in attempt.answers}

    if attempt.status != AttemptStatus.COMPLETED:
        for ans in attempt.answers:
            question = next((q for q in questions if q.id == ans.question_id), None)
            if question is not None and question.correct_option in {"A", "B", "C", "D", "E"}:
                ans.is_correct = ans.selected_option == question.correct_option
            else:
                ans.is_correct = False
            ans.is_locked = True

        attempt.status = AttemptStatus.COMPLETED
        attempt.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(attempt)

    total_questions = len(questions)
    answered_count = 0
    correct_count = 0
    details: list[AttemptQuestionDetail] = []

    for q in questions:
        ans = answers_by_qid.get(q.id)
        if ans is not None:
            answered_count += 1
            selected = ans.selected_option
            is_correct = selected == q.correct_option
            if is_correct:
                correct_count += 1
        else:
            selected = None
            is_correct = False

        details.append(
            AttemptQuestionDetail(
                question_id=q.id,
                number=q.number,
                selected_option=selected,  # type: ignore[arg-type]
                correct_option=q.correct_option,  # type: ignore[arg-type]
                is_correct=is_correct,
            )
        )

    wrong_count = answered_count - correct_count
    unanswered_count = total_questions - answered_count
    accuracy_percent = round((correct_count / total_questions) * 100, 2) if total_questions > 0 else 0.0

    return AttemptFinishResponse(
        total_questions=total_questions,
        answered_count=answered_count,
        correct_count=correct_count,
        wrong_count=wrong_count,
        unanswered_count=unanswered_count,
        accuracy_percent=accuracy_percent,
        details=details,
    )
