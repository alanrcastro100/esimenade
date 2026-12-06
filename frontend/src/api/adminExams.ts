import { request } from "./client";
import type {
  AdminExamDetail,
  AdminExamSummary,
  AdminQuestion,
  AdminQuestionUpdatePayload,
  ExamUploadResponse,
} from "../types/exam";

export const adminExamsApi = {
  listExams(): Promise<AdminExamSummary[]> {
    return request<AdminExamSummary[]>("/admin/exams");
  },

  uploadExam(file: File, title: string, year: number): Promise<ExamUploadResponse> {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("title", title);
    formData.append("year", String(year));
    return request<ExamUploadResponse>("/admin/exams/upload", {
      method: "POST",
      body: formData,
    });
  },

  getExam(examId: number): Promise<AdminExamDetail> {
    return request<AdminExamDetail>(`/admin/exams/${examId}`);
  },

  updateExam(examId: number, payload: { title?: string; year?: number }): Promise<AdminExamSummary> {
    return request<AdminExamSummary>(`/admin/exams/${examId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  publishExam(examId: number): Promise<AdminExamSummary> {
    return request<AdminExamSummary>(`/admin/exams/${examId}/publish`, {
      method: "POST",
    });
  },

  unpublishExam(examId: number): Promise<AdminExamSummary> {
    return request<AdminExamSummary>(`/admin/exams/${examId}/unpublish`, {
      method: "POST",
    });
  },

  deleteExam(examId: number): Promise<void> {
    return request<void>(`/admin/exams/${examId}`, {
      method: "DELETE",
    });
  },

  updateQuestion(questionId: number, payload: AdminQuestionUpdatePayload): Promise<AdminQuestion> {
    return request<AdminQuestion>(`/admin/questions/${questionId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  deleteQuestion(questionId: number): Promise<void> {
    return request<void>(`/admin/questions/${questionId}`, {
      method: "DELETE",
    });
  },

  deleteQuestionImage(questionId: number, imageId: number): Promise<void> {
    return request<void>(`/admin/questions/${questionId}/images/${imageId}`, {
      method: "DELETE",
    });
  },
};
