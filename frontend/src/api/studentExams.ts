import { request } from "./client";
import type {
  AttemptFinishResponse,
  AttemptStartResponse,
  AttemptStateResponse,
  CorrectionMode,
  SavedAnswerResponse,
  StudentExamSummary,
} from "../types/attempt";
import type { OptionLetter } from "../types/exam";

export const studentExamsApi = {
  listExams(): Promise<StudentExamSummary[]> {
    return request<StudentExamSummary[]>("/exams");
  },

  startAttempt(examId: number, correctionMode: CorrectionMode): Promise<AttemptStartResponse> {
    return request<AttemptStartResponse>(`/exams/${examId}/attempts`, {
      method: "POST",
      body: JSON.stringify({ correction_mode: correctionMode }),
    });
  },

  getAttempt(attemptId: number): Promise<AttemptStateResponse> {
    return request<AttemptStateResponse>(`/attempts/${attemptId}`);
  },

  submitAnswer(
    attemptId: number,
    questionId: number,
    selectedOption: OptionLetter,
  ): Promise<SavedAnswerResponse> {
    return request<SavedAnswerResponse>(`/attempts/${attemptId}/answers`, {
      method: "POST",
      body: JSON.stringify({
        question_id: questionId,
        selected_option: selectedOption,
      }),
    });
  },

  finishAttempt(attemptId: number): Promise<AttemptFinishResponse> {
    return request<AttemptFinishResponse>(`/attempts/${attemptId}/finish`, {
      method: "POST",
    });
  },
};
