export type OptionLetter = "A" | "B" | "C" | "D" | "E";
export type ExamStatus = "draft" | "published";

export interface QuestionImage {
  id: number;
  url: string;
  display_order: number;
}

export interface AdminQuestion {
  id: number;
  exam_id: number;
  number: number;
  statement: string;
  option_a: string;
  option_b: string;
  option_c: string;
  option_d: string;
  option_e: string;
  correct_option: OptionLetter | null;
  has_warnings: boolean;
  warning_message: string | null;
  images: QuestionImage[];
}

export interface AdminExamSummary {
  id: number;
  title: string;
  year: number;
  source_filename: string;
  status: ExamStatus;
  question_count: number;
  answered_key_count: number;
  warnings_count: number;
  created_at: string;
  updated_at: string;
}

export interface AdminExamDetail extends AdminExamSummary {
  questions: AdminQuestion[];
}

export interface ExamUploadResponse {
  exam: AdminExamSummary;
  extraction_time_ms: number;
  page_count: number;
  extracted_images_count: number;
  message: string;
}

export interface AdminQuestionUpdatePayload {
  statement?: string;
  option_a?: string;
  option_b?: string;
  option_c?: string;
  option_d?: string;
  option_e?: string;
  correct_option?: OptionLetter;
  clear_correct_option?: boolean;
}
