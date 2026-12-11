import type { OptionLetter, QuestionImage } from "./exam";

export type CorrectionMode = "immediate" | "final";
export type AttemptStatus = "in_progress" | "completed";

export interface StudentExamSummary {
  id: number;
  title: string;
  year: number;
  question_count: number;
}

export interface StudentQuestion {
  id: number;
  exam_id: number;
  number: number;
  statement: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  option_e: string;
  images: QuestionImage[];
}

export interface UnlockedAnswerResponse {
  question_id: number;
  selected_option: OptionLetter;
  is_locked: false;
}

export interface EvaluatedAnswerResponse {
  question_id: number;
  selected_option: OptionLetter;
  is_locked: true;
  is_correct: boolean;
  correct_option: OptionLetter;
}

export type SavedAnswerResponse = UnlockedAnswerResponse | EvaluatedAnswerResponse;

export interface AttemptStartResponse {
  attempt_id: number;
  exam: StudentExamSummary;
  correction_mode: CorrectionMode;
  status: AttemptStatus;
  started_at: string;
  questions: StudentQuestion[];
}

export interface AttemptStateResponse {
  attempt_id: number;
  exam: StudentExamSummary;
  correction_mode: CorrectionMode;
  status: AttemptStatus;
  started_at: string;
  completed_at: string | null;
  questions: StudentQuestion[];
  answers: SavedAnswerResponse[];
}

export interface AttemptQuestionDetail {
  question_id: number;
  number: number;
  selected_option: OptionLetter | null;
  correct_option: OptionLetter;
  is_correct: boolean;
}

export interface AttemptFinishResponse {
  total_questions: number;
  answered_count: number;
  correct_count: number;
  wrong_count: number;
  unanswered_count: number;
  accuracy_percent: number;
  details: AttemptQuestionDetail[];
}
