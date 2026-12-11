from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.models.attempt import AttemptStatus, CorrectionMode
from app.schemas.exam import OptionLetter, QuestionImageResponse


class StudentExamSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    year: int
    question_count: int


class StudentQuestionResponse(BaseModel):
    """Question representation for students — strictly omits correct_option."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    exam_id: int
    number: int
    statement: str
    option_a: str
    option_b: str
    option_c: str
    option_d: str
    option_e: str
    images: list[QuestionImageResponse]


class AttemptCreateRequest(BaseModel):
    correction_mode: CorrectionMode


class AnswerSubmitRequest(BaseModel):
    question_id: int
    selected_option: OptionLetter


class UnlockedAnswerResponse(BaseModel):
    """Saved answer in final mode before completion — strictly omits is_correct and correct_option."""

    question_id: int
    selected_option: OptionLetter
    is_locked: Literal[False] = False


class EvaluatedAnswerResponse(BaseModel):
    """Evaluated & locked answer (immediate mode or completed attempt)."""

    question_id: int
    selected_option: OptionLetter
    is_locked: Literal[True] = True
    is_correct: bool
    correct_option: OptionLetter


SavedAnswerResponse = EvaluatedAnswerResponse | UnlockedAnswerResponse


class AttemptStartResponse(BaseModel):
    attempt_id: int
    exam: StudentExamSummary
    correction_mode: CorrectionMode
    status: AttemptStatus
    started_at: datetime
    questions: list[StudentQuestionResponse]


class AttemptStateResponse(BaseModel):
    attempt_id: int
    exam: StudentExamSummary
    correction_mode: CorrectionMode
    status: AttemptStatus
    started_at: datetime
    completed_at: datetime | None
    questions: list[StudentQuestionResponse]
    answers: list[SavedAnswerResponse]


class AttemptQuestionDetail(BaseModel):
    question_id: int
    number: int
    selected_option: OptionLetter | None
    correct_option: OptionLetter
    is_correct: bool


class AttemptFinishResponse(BaseModel):
    total_questions: int
    answered_count: int
    correct_count: int
    wrong_count: int
    unanswered_count: int
    accuracy_percent: float
    details: list[AttemptQuestionDetail]
