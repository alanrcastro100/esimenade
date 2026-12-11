from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.exam import ExamStatus


OptionLetter = Literal["A", "B", "C", "D", "E"]
ExamTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]


class QuestionImageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    display_order: int


class AdminQuestionResponse(BaseModel):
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
    correct_option: OptionLetter | None
    has_warnings: bool
    warning_message: str | None
    images: list[QuestionImageResponse]


class AdminQuestionUpdate(BaseModel):
    statement: str | None = None
    option_a: str | None = None
    option_b: str | None = None
    option_c: str | None = None
    option_d: str | None = None
    option_e: str | None = None
    correct_option: OptionLetter | None = Field(default=None)
    clear_correct_option: bool = False


class AdminExamSummary(BaseModel):
    id: int
    title: str
    year: int
    source_filename: str
    status: ExamStatus
    question_count: int
    answered_key_count: int
    warnings_count: int
    created_at: datetime
    updated_at: datetime


class AdminExamDetail(AdminExamSummary):
    questions: list[AdminQuestionResponse]


class AdminExamUpdate(BaseModel):
    title: ExamTitle | None = None
    year: int | None = Field(default=None, ge=1990, le=2100)


class ExamUploadResponse(BaseModel):
    exam: AdminExamSummary
    extraction_time_ms: int
    page_count: int
    extracted_images_count: int
    message: str
