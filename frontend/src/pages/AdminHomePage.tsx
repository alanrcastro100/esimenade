import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  EyeOff,
  FileText,
  FileUp,
  ListChecks,
  Pencil,
  Play,
  Trash2,
  X,
} from "lucide-react";

import { adminExamsApi } from "../api/adminExams";
import { ApiError } from "../api/client";
import { TopAppBar } from "../components/TopAppBar";
import type { AdminExamSummary, ExamUploadResponse } from "../types/exam";

function inferMetadataFromFilename(filename: string): { title: string; year: string } {
  const base = filename.replace(/\.pdf$/i, "");
  const yearMatch = base.match(/(19|20)\d{2}/);
  const year = yearMatch ? yearMatch[0] : String(new Date().getFullYear());
  const cleaned = base
    .replace(/(19|20)\d{2}/g, "")
    .replace(/\bPV\b/gi, "")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  const title = cleaned
    ? `ENADE ${year} — ${cleaned
        .split(" ")
        .map((w) => (w.length > 2 ? w[0].toUpperCase() + w.slice(1).toLowerCase() : w.toLowerCase()))
        .join(" ")}`
    : `ENADE ${year}`;

  return { title, year };
}

export function AdminHomePage() {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [exams, setExams] = useState<AdminExamSummary[]>([]);
  const [loadingExams, setLoadingExams] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadResult, setUploadResult] = useState<ExamUploadResponse | null>(null);
  const [busyExamId, setBusyExamId] = useState<number | null>(null);

  const [editingExamId, setEditingExamId] = useState<number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editYear, setEditYear] = useState("");

  async function loadExams() {
    setLoadingExams(true);
    setListError(null);
    try {
      const data = await adminExamsApi.listExams();
      setExams(data);
    } catch (err) {
      setListError(err instanceof ApiError ? err.message : "Erro ao carregar a lista de provas.");
    } finally {
      setLoadingExams(false);
    }
  }

  useEffect(() => {
    void loadExams();
  }, []);

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    setUploadError(null);
    setUploadResult(null);
    setSelectedFile(file);
    if (file) {
      const inferred = inferMetadataFromFilename(file.name);
      setTitle(inferred.title);
      setYear(inferred.year);
    }
  }

  async function handleUpload(event: FormEvent) {
    event.preventDefault();
    setUploadError(null);
    setUploadResult(null);

    if (!selectedFile) {
      setUploadError("Selecione um arquivo PDF antes de enviar.");
      return;
    }
    const parsedYear = Number(year);
    if (!title.trim() || !Number.isInteger(parsedYear) || parsedYear < 1990 || parsedYear > 2100) {
      setUploadError("Informe um título válido e um ano entre 1990 e 2100.");
      return;
    }

    setUploading(true);
    try {
      const response = await adminExamsApi.uploadExam(selectedFile, title.trim(), parsedYear);
      setUploadResult(response);
      setSelectedFile(null);
      setTitle("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      await loadExams();
    } catch (err) {
      if (err instanceof ApiError) {
        setUploadError(err.message);
      } else {
        setUploadError("Falha ao enviar o PDF. Verifique se o servidor está em execução.");
      }
    } finally {
      setUploading(false);
    }
  }

  async function handleUnpublish(exam: AdminExamSummary) {
    setBusyExamId(exam.id);
    try {
      await adminExamsApi.unpublishExam(exam.id);
      await loadExams();
    } catch (err) {
      setListError(err instanceof ApiError ? err.message : "Erro ao despublicar prova.");
    } finally {
      setBusyExamId(null);
    }
  }

  async function handleDelete(exam: AdminExamSummary) {
    const confirmed = window.confirm(
      `Deseja realmente excluir a prova "${exam.title}" e todas as suas questões?`,
    );
    if (!confirmed) return;

    setBusyExamId(exam.id);
    try {
      await adminExamsApi.deleteExam(exam.id);
      setExams((prev) => prev.filter((item) => item.id !== exam.id));
    } catch (err) {
      setListError(err instanceof ApiError ? err.message : "Erro ao excluir prova.");
    } finally {
      setBusyExamId(null);
    }
  }

  function startEditExam(exam: AdminExamSummary) {
    setEditingExamId(exam.id);
    setEditTitle(exam.title);
    setEditYear(String(exam.year));
    setListError(null);
  }

  async function handleSaveExamMetadata(examId: number) {
    const trimmedTitle = editTitle.trim();
    const parsedYear = Number(editYear);
    if (trimmedTitle.length < 2 || !Number.isInteger(parsedYear) || parsedYear < 1990 || parsedYear > 2100) {
      setListError("Informe um título válido (mínimo 2 caracteres) e um ano entre 1990 e 2100.");
      return;
    }

    setBusyExamId(examId);
    setListError(null);
    try {
      const updated = await adminExamsApi.updateExam(examId, {
        title: trimmedTitle,
        year: parsedYear,
      });
      setExams((prev) => prev.map((item) => (item.id === examId ? updated : item)));
      setEditingExamId(null);
    } catch (err) {
      setListError(err instanceof ApiError ? err.message : "Erro ao atualizar metadados da prova.");
    } finally {
      setBusyExamId(null);
    }
  }

  return (
    <div className="min-h-screen bg-md-surface-container-low">
      <TopAppBar />

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 space-y-8">
        {/* Card de Upload de Prova PDF — PB03 / PB04 */}
        <section className="rounded-[28px] bg-md-surface p-6 sm:p-8 border border-md-outline-variant/40 shadow-[0_2px_10px_rgba(11,87,208,0.06)]">
          <div className="flex items-start gap-4 mb-6">
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-md-primary-container text-md-primary">
              <FileUp className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-xl font-medium text-md-on-surface">
                Carregar Prova do ENADE (PDF)
              </h1>
              <p className="mt-1 text-sm text-md-on-surface-variant">
                Envie um PDF com camada de texto selecionável. O sistema valida o arquivo e extrai
                automaticamente enunciados, alternativas (A–E) e imagens para revisão.
              </p>
            </div>
          </div>

          {uploadError && (
            <div
              role="alert"
              className="mb-5 flex items-start gap-3 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container"
            >
              <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-md-error" />
              <span>{uploadError}</span>
            </div>
          )}

          {uploadResult && (
            <div className="mb-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 rounded-2xl bg-md-primary-container/60 px-5 py-4 border border-md-primary/20">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-md-primary" />
                <div className="text-sm text-md-on-primary-container">
                  <p className="font-medium">{uploadResult.message}</p>
                  <p className="mt-0.5 text-xs opacity-85">
                    {uploadResult.page_count} páginas analisadas •{" "}
                    {uploadResult.extracted_images_count} imagem(ns) extraída(s)
                    {uploadResult.exam.warnings_count > 0
                      ? ` • ${uploadResult.exam.warnings_count} questão(ões) marcada(s) para revisão`
                      : " • Sem avisos de extração"}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => navigate(`/admin/exams/${uploadResult.exam.id}/review`)}
                className="inline-flex shrink-0 items-center gap-2 rounded-full bg-md-primary px-5 py-2.5 text-sm font-medium text-md-on-primary transition hover:bg-md-primary-hover cursor-pointer"
              >
                <span>Revisar e Gabaritar</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          )}

          <form onSubmit={handleUpload} className="space-y-4">
            <div className="grid gap-4 md:grid-cols-12">
              <div className="md:col-span-5">
                <label
                  htmlFor="pdf-file"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-md-on-surface-variant"
                >
                  Arquivo PDF da prova
                </label>
                <label
                  htmlFor="pdf-file"
                  className="flex items-center gap-3 rounded-xl border border-dashed border-md-outline bg-md-surface-container-low px-4 py-2.5 text-sm text-md-on-surface transition hover:border-md-primary hover:bg-md-primary-container/20 cursor-pointer"
                >
                  <FileText className="h-5 w-5 shrink-0 text-md-primary" />
                  <span className="truncate">
                    {selectedFile ? selectedFile.name : "Selecionar arquivo .pdf"}
                  </span>
                  <input
                    ref={fileInputRef}
                    id="pdf-file"
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={handleFileChange}
                    className="sr-only"
                  />
                </label>
              </div>

              <div className="md:col-span-5">
                <label
                  htmlFor="exam-title"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-md-on-surface-variant"
                >
                  Título / Edição da prova
                </label>
                <input
                  id="exam-title"
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Ex.: ENADE 2023 — Engenharia de Computação"
                  className="w-full rounded-xl border border-md-outline bg-md-surface px-3.5 py-2.5 text-sm text-md-on-surface placeholder:text-md-on-surface-variant/60 transition focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                />
              </div>

              <div className="md:col-span-2">
                <label
                  htmlFor="exam-year"
                  className="mb-1.5 block text-xs font-medium tracking-wide text-md-on-surface-variant"
                >
                  Ano
                </label>
                <input
                  id="exam-year"
                  type="number"
                  min={1990}
                  max={2100}
                  required
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  className="w-full rounded-xl border border-md-outline bg-md-surface px-3.5 py-2.5 text-sm text-md-on-surface transition focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                />
              </div>
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="submit"
                disabled={uploading || !selectedFile}
                className="inline-flex items-center gap-2 rounded-full bg-md-primary px-6 py-2.5 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
              >
                {uploading ? (
                  <>
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                    <span>Validando e extraindo questões...</span>
                  </>
                ) : (
                  <>
                    <FileUp className="h-4 w-4" />
                    <span>Enviar e Extrair Questões</span>
                  </>
                )}
              </button>
            </div>
          </form>
        </section>

        {/* Lista de Provas Cadastradas */}
        <section>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-medium text-md-on-surface">
              Provas Cadastradas ({exams.length})
            </h2>
            <button
              type="button"
              onClick={() => navigate("/exams")}
              className="inline-flex items-center gap-1.5 rounded-full border border-md-outline-variant bg-md-surface px-4 py-1.5 text-xs font-medium text-md-primary transition hover:bg-md-primary-container/40 cursor-pointer"
            >
              <Play className="h-3.5 w-3.5" />
              <span>Visualizar área de simulados (/exams)</span>
            </button>
          </div>

          {listError && (
            <div className="mb-4 flex items-center gap-2 rounded-2xl bg-md-error-container px-4 py-3 text-sm text-md-on-error-container">
              <AlertCircle className="h-4 w-4 shrink-0 text-md-error" />
              <span>{listError}</span>
            </div>
          )}

          {loadingExams ? (
            <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
              Carregando provas...
            </div>
          ) : listError && exams.length === 0 ? null : exams.length === 0 ? (
            <div className="rounded-3xl bg-md-surface p-10 text-center border border-md-outline-variant/40">
              <ListChecks className="mx-auto h-10 w-10 text-md-primary/60" />
              <p className="mt-3 text-base font-medium text-md-on-surface">
                Nenhuma prova enviada ainda
              </p>
              <p className="mt-1 text-sm text-md-on-surface-variant">
                Faça upload de um arquivo PDF do ENADE acima para extrair as questões e cadastrar o
                gabarito.
              </p>
            </div>
          ) : (
            <div className="grid gap-4">
              {exams.map((exam) => {
                const pct =
                  exam.question_count > 0
                    ? Math.round((exam.answered_key_count / exam.question_count) * 100)
                    : 0;
                const isPublished = exam.status === "published";
                const isBusy = busyExamId === exam.id;

                return (
                  <article
                    key={exam.id}
                    className="rounded-3xl bg-md-surface p-5 sm:p-6 border border-md-outline-variant/40 shadow-xs transition hover:border-md-primary/30"
                  >
                    <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-3 py-0.5 text-xs font-medium ${
                              isPublished
                                ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                                : "bg-md-primary-container text-md-on-primary-container"
                            }`}
                          >
                            {isPublished ? "Liberada aos alunos" : "Rascunho"}
                          </span>
                          <span className="rounded-full bg-md-surface-container px-2.5 py-0.5 text-xs font-medium text-md-on-surface-variant">
                            Ano {exam.year}
                          </span>
                          {exam.warnings_count > 0 && (
                            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 border border-amber-200">
                              <AlertTriangle className="h-3.5 w-3.5" />
                              {exam.warnings_count} aviso(s)
                            </span>
                          )}
                        </div>

                        {editingExamId === exam.id ? (
                          <div className="mt-2.5 flex flex-wrap items-center gap-2">
                            <input
                              type="text"
                              value={editTitle}
                              onChange={(e) => setEditTitle(e.target.value)}
                              aria-label="Editar título da prova"
                              className="w-full sm:w-80 rounded-xl border border-md-outline bg-md-surface px-3 py-1.5 text-sm text-md-on-surface focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                            />
                            <input
                              type="number"
                              min={1990}
                              max={2100}
                              value={editYear}
                              onChange={(e) => setEditYear(e.target.value)}
                              aria-label="Editar ano da prova"
                              className="w-24 rounded-xl border border-md-outline bg-md-surface px-3 py-1.5 text-sm text-md-on-surface focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                            />
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void handleSaveExamMetadata(exam.id)}
                              className="inline-flex items-center gap-1 rounded-full bg-md-primary px-3.5 py-1.5 text-xs font-medium text-md-on-primary transition hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
                            >
                              <Check className="h-3.5 w-3.5" />
                              <span>Salvar</span>
                            </button>
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => setEditingExamId(null)}
                              className="inline-flex items-center gap-1 rounded-full border border-md-outline-variant px-3 py-1.5 text-xs font-medium text-md-on-surface-variant transition hover:bg-md-surface-container cursor-pointer"
                            >
                              <X className="h-3.5 w-3.5" />
                              <span>Cancelar</span>
                            </button>
                          </div>
                        ) : (
                          <div className="mt-2 flex items-center gap-2">
                            <h3 className="text-lg font-medium text-md-on-surface truncate">
                              {exam.title}
                            </h3>
                            <button
                              type="button"
                              onClick={() => startEditExam(exam)}
                              title="Editar título e ano"
                              className="inline-flex shrink-0 items-center gap-1 rounded-full border border-md-outline-variant/60 px-2.5 py-0.5 text-xs font-medium text-md-primary transition hover:bg-md-primary-container/40 cursor-pointer"
                            >
                              <Pencil className="h-3 w-3" />
                              <span>Editar</span>
                            </button>
                          </div>
                        )}
                        <p className="mt-0.5 text-xs text-md-on-surface-variant truncate">
                          Arquivo original: {exam.source_filename}
                        </p>

                        {/* Progresso do gabarito */}
                        <div className="mt-3 max-w-md">
                          <div className="flex items-center justify-between text-xs text-md-on-surface-variant mb-1">
                            <span>
                              Gabarito homologado: {exam.answered_key_count}/{exam.question_count}{" "}
                              questões
                            </span>
                            <span className="font-medium text-md-primary">{pct}%</span>
                          </div>
                          <div className="h-2 w-full overflow-hidden rounded-full bg-md-surface-container-high">
                            <div
                              className="h-full rounded-full bg-md-primary transition-all"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2.5">
                        <button
                          type="button"
                          onClick={() => navigate(`/admin/exams/${exam.id}/review`)}
                          className="inline-flex items-center gap-2 rounded-full bg-md-primary px-5 py-2 text-sm font-medium text-md-on-primary transition hover:bg-md-primary-hover cursor-pointer"
                        >
                          <ListChecks className="h-4 w-4" />
                          <span>Revisar e Gabaritar</span>
                        </button>

                        {isPublished && (
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => void handleUnpublish(exam)}
                            className="inline-flex items-center gap-1.5 rounded-full border border-md-outline-variant px-4 py-2 text-sm font-medium text-md-on-surface-variant transition hover:bg-md-surface-container disabled:opacity-50 cursor-pointer"
                          >
                            <EyeOff className="h-4 w-4" />
                            <span>Despublicar</span>
                          </button>
                        )}

                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => void handleDelete(exam)}
                          className="inline-flex items-center gap-1.5 rounded-full border border-md-outline-variant px-4 py-2 text-sm font-medium text-md-error transition hover:bg-md-error-container/60 disabled:opacity-50 cursor-pointer"
                        >
                          <Trash2 className="h-4 w-4" />
                          <span>Excluir</span>
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
