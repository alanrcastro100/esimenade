import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  EyeOff,
  Pencil,
  Send,
  Trash2,
  X,
} from "lucide-react";

import { adminExamsApi } from "../api/adminExams";
import { ApiError } from "../api/client";
import { MarkdownContent } from "../components/MarkdownContent";
import { TopAppBar } from "../components/TopAppBar";
import type { AdminExamDetail, AdminQuestion, OptionLetter } from "../types/exam";

const OPTION_LETTERS: OptionLetter[] = ["A", "B", "C", "D", "E"];

type FilterMode = "all" | "missing_key" | "warnings";

function getOptionValue(q: AdminQuestion, letter: OptionLetter): string {
  switch (letter) {
    case "A":
      return q.option_a;
    case "B":
      return q.option_b;
    case "C":
      return q.option_c;
    case "D":
      return q.option_d;
    case "E":
      return q.option_e;
  }
}

interface QuestionEditorCardProps {
  question: AdminQuestion;
  onUpdated: (updated: AdminQuestion) => void;
  onDeleted: (questionId: number) => void;
}

function QuestionEditorCard({ question, onUpdated, onDeleted }: QuestionEditorCardProps) {
  const [editing, setEditing] = useState(false);
  const [statement, setStatement] = useState(question.statement);
  const [optionA, setOptionA] = useState(question.option_a);
  const [optionB, setOptionB] = useState(question.option_b);
  const [optionC, setOptionC] = useState(question.option_c);
  const [optionD, setOptionD] = useState(question.option_d);
  const [optionE, setOptionE] = useState(question.option_e);

  const [saving, setSaving] = useState(false);
  const [savedFeedback, setSavedFeedback] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setStatement(question.statement);
    setOptionA(question.option_a);
    setOptionB(question.option_b);
    setOptionC(question.option_c);
    setOptionD(question.option_d);
    setOptionE(question.option_e);
    // Depende só do texto: mudar gabarito/imagem não descarta a edição em andamento
  }, [
    question.statement,
    question.option_a,
    question.option_b,
    question.option_c,
    question.option_d,
    question.option_e,
  ]);

  function startEditing() {
    setStatement(question.statement);
    setOptionA(question.option_a);
    setOptionB(question.option_b);
    setOptionC(question.option_c);
    setOptionD(question.option_d);
    setOptionE(question.option_e);
    setEditing(true);
  }

  function flashSaved() {
    setSavedFeedback(true);
    window.setTimeout(() => setSavedFeedback(false), 1800);
  }

  async function handleClearKey() {
    setError(null);
    setSaving(true);
    try {
      const updated = await adminExamsApi.updateQuestion(question.id, {
        clear_correct_option: true,
      });
      onUpdated(updated);
      flashSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao limpar gabarito.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSelectKey(letter: OptionLetter) {
    if (question.correct_option === letter) {
      await handleClearKey();
      return;
    }
    setError(null);
    setSaving(true);
    try {
      const updated = await adminExamsApi.updateQuestion(question.id, {
        correct_option: letter,
      });
      onUpdated(updated);
      flashSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao salvar gabarito.");
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveText() {
    setError(null);
    setSaving(true);
    try {
      const updated = await adminExamsApi.updateQuestion(question.id, {
        statement,
        option_a: optionA,
        option_b: optionB,
        option_c: optionC,
        option_d: optionD,
        option_e: optionE,
      });
      onUpdated(updated);
      setEditing(false);
      flashSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao salvar alterações.");
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteQuestion() {
    const confirmed = window.confirm(`Remover a Questão ${question.number} desta prova?`);
    if (!confirmed) return;

    setSaving(true);
    try {
      await adminExamsApi.deleteQuestion(question.id);
      onDeleted(question.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao remover questão.");
      setSaving(false);
    }
  }

  async function handleDeleteImage(imageId: number) {
    setSaving(true);
    try {
      await adminExamsApi.deleteQuestionImage(question.id, imageId);
      onUpdated({
        ...question,
        images: question.images.filter((img) => img.id !== imageId),
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao remover imagem.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <article className="rounded-3xl bg-md-surface p-5 sm:p-6 border border-md-outline-variant/40 shadow-xs">
      {/* Header da questão */}
      <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-md-outline-variant/30">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex h-8 items-center rounded-full bg-md-primary-container px-3.5 text-sm font-medium text-md-on-primary-container">
            Questão {String(question.number).padStart(2, "0")}
          </span>

          {question.correct_option ? (
            <div className="inline-flex items-center gap-1.5">
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800 border border-emerald-200">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Gabarito: {question.correct_option}
              </span>
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleClearKey()}
                title="Limpar gabarito desta questão"
                className="inline-flex items-center gap-1 rounded-full border border-md-outline-variant/60 bg-md-surface px-2.5 py-1 text-xs font-medium text-md-on-surface-variant transition hover:bg-md-surface-container disabled:opacity-50 cursor-pointer"
              >
                <X className="h-3 w-3" />
                <span>Limpar gabarito</span>
              </button>
            </div>
          ) : (
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800 border border-amber-200">
              Gabarito pendente
            </span>
          )}

          {question.has_warnings && (
            <span className="inline-flex items-center gap-1 rounded-full bg-md-error-container px-3 py-1 text-xs font-medium text-md-on-error-container">
              <AlertTriangle className="h-3.5 w-3.5 text-md-error" />
              {question.warning_message ?? "Revisar extração"}
            </span>
          )}

          {savedFeedback && (
            <span className="inline-flex items-center gap-1 text-xs font-medium text-md-primary">
              <Check className="h-3.5 w-3.5" />
              Salvo
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {!editing ? (
            <button
              type="button"
              onClick={startEditing}
              className="inline-flex items-center gap-1.5 rounded-full border border-md-outline-variant px-3.5 py-1.5 text-xs font-medium text-md-primary transition hover:bg-md-primary-container/40 cursor-pointer"
            >
              <Pencil className="h-3.5 w-3.5" />
              <span>Editar texto</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="inline-flex items-center gap-1 rounded-full border border-md-outline-variant px-3.5 py-1.5 text-xs font-medium text-md-on-surface-variant transition hover:bg-md-surface-container cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
              <span>Cancelar</span>
            </button>
          )}

          <button
            type="button"
            disabled={saving}
            onClick={() => void handleDeleteQuestion()}
            className="inline-flex items-center gap-1 rounded-full border border-md-outline-variant px-3 py-1.5 text-xs font-medium text-md-error transition hover:bg-md-error-container/60 disabled:opacity-50 cursor-pointer"
          >
            <Trash2 className="h-3.5 w-3.5" />
            <span>Remover</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="mt-4 flex items-center gap-2 rounded-2xl bg-md-error-container px-4 py-2.5 text-xs text-md-on-error-container">
          <AlertCircle className="h-4 w-4 shrink-0 text-md-error" />
          <span>{error}</span>
        </div>
      )}

      {/* Imagens extraídas */}
      {question.images.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-3">
          {question.images.map((img) => (
            <div
              key={img.id}
              className="relative group rounded-2xl border border-md-outline-variant/50 bg-md-surface-container-low p-2"
            >
              <img
                src={img.url}
                alt={`Imagem da questão ${question.number}`}
                className="max-h-56 max-w-full rounded-xl object-contain"
              />
              <button
                type="button"
                disabled={saving}
                onClick={() => void handleDeleteImage(img.id)}
                title="Remover imagem"
                className="mt-2 inline-flex items-center gap-1 rounded-full bg-md-surface px-2.5 py-1 text-xs font-medium text-md-error border border-md-outline-variant/50 hover:bg-md-error-container cursor-pointer"
              >
                <Trash2 className="h-3 w-3" />
                <span>Remover imagem</span>
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Enunciado e Alternativas */}
      {editing ? (
        <div className="mt-4 space-y-4">
          <div>
            <label className="mb-1 block text-xs font-medium text-md-on-surface-variant">
              Enunciado
            </label>
            <textarea
              rows={5}
              value={statement}
              onChange={(e) => setStatement(e.target.value)}
              className="w-full rounded-xl border border-md-outline bg-md-surface p-3 text-sm text-md-on-surface focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
            />
          </div>

          <div className="grid gap-3">
            {(
              [
                ["A", optionA, setOptionA],
                ["B", optionB, setOptionB],
                ["C", optionC, setOptionC],
                ["D", optionD, setOptionD],
                ["E", optionE, setOptionE],
              ] as const
            ).map(([letter, value, setter]) => (
              <div key={letter} className="flex items-start gap-2.5">
                <span className="mt-2.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-md-primary-container text-xs font-bold text-md-on-primary-container">
                  {letter}
                </span>
                <textarea
                  rows={2}
                  value={value}
                  onChange={(e) => setter(e.target.value)}
                  className="w-full rounded-xl border border-md-outline bg-md-surface p-2.5 text-sm text-md-on-surface focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                />
              </div>
            ))}
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setEditing(false)}
              className="rounded-full border border-md-outline-variant px-4 py-2 text-sm font-medium text-md-on-surface-variant hover:bg-md-surface-container cursor-pointer"
            >
              Cancelar
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSaveText()}
              className="rounded-full bg-md-primary px-5 py-2 text-sm font-medium text-md-on-primary hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
            >
              {saving ? "Salvando..." : "Salvar alterações"}
            </button>
          </div>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          <MarkdownContent
            content={question.statement || "(Enunciado vazio — clique em Editar texto)"}
          />

          <div className="space-y-2">
            {OPTION_LETTERS.map((letter) => {
              const isCorrect = question.correct_option === letter;
              const text = getOptionValue(question, letter);
              return (
                <button
                  key={letter}
                  type="button"
                  disabled={saving}
                  onClick={() => void handleSelectKey(letter)}
                  className={`flex w-full items-start gap-3 rounded-2xl border px-4 py-3 text-left text-sm transition cursor-pointer ${
                    isCorrect
                      ? "border-md-primary bg-md-primary-container/50 text-md-on-primary-container"
                      : "border-md-outline-variant/50 bg-md-surface-container-low/60 text-md-on-surface hover:border-md-primary/50 hover:bg-md-primary-container/20"
                  }`}
                >
                  <span
                    className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                      isCorrect
                        ? "bg-md-primary text-md-on-primary"
                        : "bg-md-surface text-md-on-surface-variant border border-md-outline-variant"
                    }`}
                  >
                    {letter}
                  </span>
                  <div className="flex-1 min-w-0">
                    <MarkdownContent content={text || "(Alternativa vazia)"} />
                  </div>
                  {isCorrect && (
                    <span className="shrink-0 rounded-full bg-md-primary px-2.5 py-0.5 text-[11px] font-medium text-md-on-primary">
                      Correta
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      )}
    </article>
  );
}

export function AdminExamReviewPage() {
  const { examId } = useParams();
  const navigate = useNavigate();

  const [exam, setExam] = useState<AdminExamDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterMode>("all");
  const [publishing, setPublishing] = useState(false);

  const [editingMeta, setEditingMeta] = useState(false);
  const [metaTitle, setMetaTitle] = useState("");
  const [metaYear, setMetaYear] = useState("");
  const [savingMeta, setSavingMeta] = useState(false);

  async function loadExam() {
    const id = Number(examId);
    if (!Number.isInteger(id)) {
      setError("Identificador de prova inválido.");
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const data = await adminExamsApi.getExam(id);
      setExam(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Erro ao carregar os detalhes da prova.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadExam();
  }, [examId]);

  const stats = useMemo(() => {
    const questions = exam?.questions ?? [];
    const total = questions.length;
    const keyed = questions.filter((q) => q.correct_option !== null).length;
    const warnings = questions.filter((q) => q.has_warnings).length;
    const canPublish = total > 0 && keyed === total && warnings === 0;
    return { total, keyed, warnings, canPublish };
  }, [exam]);

  const filteredQuestions = useMemo(() => {
    const questions = exam?.questions ?? [];
    if (filter === "missing_key") {
      return questions.filter((q) => q.correct_option === null);
    }
    if (filter === "warnings") {
      return questions.filter((q) => q.has_warnings);
    }
    return questions;
  }, [exam, filter]);

  function applyQuestions(change: (questions: AdminQuestion[]) => AdminQuestion[]) {
    setExam((prev) => {
      if (!prev) return prev;
      const questions = change(prev.questions);
      const answeredKeyCount = questions.filter((q) => q.correct_option !== null).length;
      const warningsCount = questions.filter((q) => q.has_warnings).length;
      const shouldDemote =
        questions.length === 0 || answeredKeyCount < questions.length || warningsCount > 0;
      return {
        ...prev,
        status: shouldDemote ? "draft" : prev.status,
        questions,
        question_count: questions.length,
        answered_key_count: answeredKeyCount,
        warnings_count: warningsCount,
      };
    });
  }

  function handleQuestionUpdated(updated: AdminQuestion) {
    if (exam?.status === "published" && (updated.correct_option === null || updated.has_warnings)) {
      setActionMessage(
        "A prova retornou automaticamente para rascunho até que o gabarito e os avisos sejam regularizados.",
      );
    }
    applyQuestions((questions) => questions.map((q) => (q.id === updated.id ? updated : q)));
  }

  function handleQuestionDeleted(questionId: number) {
    if (exam?.status === "published" && exam.questions.length === 1) {
      setActionMessage(
        "A prova retornou automaticamente para rascunho pois ficou sem questões cadastradas.",
      );
    }
    applyQuestions((questions) => questions.filter((q) => q.id !== questionId));
  }

  function startEditingMetadata() {
    if (!exam) return;
    setMetaTitle(exam.title);
    setMetaYear(String(exam.year));
    setEditingMeta(true);
    setError(null);
  }

  async function handleSaveMetadata() {
    if (!exam) return;
    const trimmedTitle = metaTitle.trim();
    const parsedYear = Number(metaYear);
    if (trimmedTitle.length < 2 || !Number.isInteger(parsedYear) || parsedYear < 1990 || parsedYear > 2100) {
      setError("Informe um título válido (mínimo 2 caracteres) e um ano entre 1990 e 2100.");
      return;
    }

    setError(null);
    setActionMessage(null);
    setSavingMeta(true);
    try {
      const updated = await adminExamsApi.updateExam(exam.id, {
        title: trimmedTitle,
        year: parsedYear,
      });
      setExam((prev) =>
        prev
          ? {
              ...prev,
              title: updated.title,
              year: updated.year,
              updated_at: updated.updated_at,
            }
          : prev,
      );
      setEditingMeta(false);
      setActionMessage("Título e ano da prova atualizados com sucesso.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível atualizar os dados da prova.");
    } finally {
      setSavingMeta(false);
    }
  }

  async function handlePublish() {
    if (!exam) return;
    setError(null);
    setActionMessage(null);
    setPublishing(true);
    try {
      const updated = await adminExamsApi.publishExam(exam.id);
      setExam((prev) => (prev ? { ...prev, status: updated.status } : prev));
      setActionMessage("Prova homologada e liberada para os alunos com sucesso!");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível liberar a prova.");
    } finally {
      setPublishing(false);
    }
  }

  async function handleUnpublish() {
    if (!exam) return;
    setError(null);
    setActionMessage(null);
    setPublishing(true);
    try {
      const updated = await adminExamsApi.unpublishExam(exam.id);
      setExam((prev) => (prev ? { ...prev, status: updated.status } : prev));
      setActionMessage("Prova retornada para rascunho.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Não foi possível despublicar a prova.");
    } finally {
      setPublishing(false);
    }
  }

  return (
    <div className="min-h-screen bg-md-surface-container-low pb-16">
      <TopAppBar />

      {/* Barra fixa de progresso e homologação — PB05 */}
      <div className="sticky top-16 z-10 border-b border-md-outline-variant/40 bg-md-surface/95 backdrop-blur">
        <div className="mx-auto max-w-6xl px-4 py-4 sm:px-6">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
            <div className="min-w-0">
              <button
                type="button"
                onClick={() => navigate("/admin")}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-md-primary hover:underline cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Voltar ao painel de provas</span>
              </button>
              {editingMeta && exam ? (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={metaTitle}
                    onChange={(e) => setMetaTitle(e.target.value)}
                    aria-label="Título da prova"
                    placeholder="Título da prova"
                    className="w-full sm:w-72 rounded-xl border border-md-outline bg-md-surface px-3 py-1.5 text-sm text-md-on-surface focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                  />
                  <input
                    type="number"
                    min={1990}
                    max={2100}
                    value={metaYear}
                    onChange={(e) => setMetaYear(e.target.value)}
                    aria-label="Ano da prova"
                    className="w-24 rounded-xl border border-md-outline bg-md-surface px-3 py-1.5 text-sm text-md-on-surface focus:border-md-primary focus:outline-none focus:ring-2 focus:ring-md-primary/20"
                  />
                  <button
                    type="button"
                    disabled={savingMeta}
                    onClick={() => void handleSaveMetadata()}
                    className="inline-flex items-center gap-1 rounded-full bg-md-primary px-3.5 py-1.5 text-xs font-medium text-md-on-primary transition hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
                  >
                    <Check className="h-3.5 w-3.5" />
                    <span>{savingMeta ? "Salvando..." : "Salvar"}</span>
                  </button>
                  <button
                    type="button"
                    disabled={savingMeta}
                    onClick={() => setEditingMeta(false)}
                    className="inline-flex items-center gap-1 rounded-full border border-md-outline-variant px-3 py-1.5 text-xs font-medium text-md-on-surface-variant transition hover:bg-md-surface-container cursor-pointer"
                  >
                    <X className="h-3.5 w-3.5" />
                    <span>Cancelar</span>
                  </button>
                </div>
              ) : (
                <div className="mt-1 flex flex-wrap items-center gap-2.5">
                  <h1 className="text-lg font-medium text-md-on-surface truncate">
                    {exam ? `${exam.title} (${exam.year})` : "Carregando prova..."}
                  </h1>
                  {exam && (
                    <>
                      <button
                        type="button"
                        onClick={startEditingMetadata}
                        title="Editar título e ano da prova"
                        className="inline-flex items-center gap-1 rounded-full border border-md-outline-variant/70 px-2.5 py-0.5 text-xs font-medium text-md-primary transition hover:bg-md-primary-container/40 cursor-pointer"
                      >
                        <Pencil className="h-3 w-3" />
                        <span>Editar dados</span>
                      </button>
                      <span
                        className={`rounded-full px-3 py-0.5 text-xs font-medium ${
                          exam.status === "published"
                            ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                            : "bg-md-primary-container text-md-on-primary-container"
                        }`}
                      >
                        {exam.status === "published" ? "Liberada" : "Rascunho"}
                      </span>
                    </>
                  )}
                </div>
              )}
            </div>

            {exam && (
              <div className="flex flex-wrap items-center gap-3">
                <div className="text-right text-xs text-md-on-surface-variant">
                  <span className="font-medium text-md-on-surface">
                    {stats.keyed} de {stats.total}
                  </span>{" "}
                  com gabarito
                </div>

                {exam.status === "published" ? (
                  <button
                    type="button"
                    disabled={publishing}
                    onClick={() => void handleUnpublish()}
                    className="inline-flex items-center gap-2 rounded-full border border-md-outline-variant px-5 py-2 text-sm font-medium text-md-on-surface-variant hover:bg-md-surface-container cursor-pointer"
                  >
                    <EyeOff className="h-4 w-4" />
                    <span>Despublicar</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={publishing || !stats.canPublish}
                    onClick={() => void handlePublish()}
                    title={
                      stats.canPublish
                        ? "Homologar e liberar prova para os alunos"
                        : "Cadastre o gabarito de 100% das questões (e resolva avisos) para liberar"
                    }
                    className="inline-flex items-center gap-2 rounded-full bg-md-primary px-5 py-2 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover disabled:opacity-45 cursor-pointer"
                  >
                    <Send className="h-4 w-4" />
                    <span>
                      {publishing ? "Liberando..." : "Homologar e Liberar Prova"}
                    </span>
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Filtros em chips MD3 */}
          {exam && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {(
                [
                  ["all", `Todas (${stats.total})`],
                  ["missing_key", `Sem gabarito (${stats.total - stats.keyed})`],
                  ["warnings", `Com avisos (${stats.warnings})`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setFilter(key)}
                  className={`rounded-full px-3.5 py-1 text-xs font-medium transition cursor-pointer ${
                    filter === key
                      ? "bg-md-primary-container text-md-on-primary-container"
                      : "bg-md-surface-container text-md-on-surface-variant hover:bg-md-surface-container-high"
                  }`}
                >
                  {label}
                </button>
              ))}
              <span className="ml-auto hidden sm:inline text-xs text-md-on-surface-variant">
                Clique em uma alternativa (A–E) para registrar ou clique novamente para limpar
              </span>
            </div>
          )}
        </div>
      </div>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 space-y-5">
        {error && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-md-error" />
            <span>{error}</span>
          </div>
        )}

        {actionMessage && (
          <div className="flex items-center gap-3 rounded-2xl bg-emerald-50 px-4 py-3.5 text-sm text-emerald-900 border border-emerald-200">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-600" />
            <span>{actionMessage}</span>
          </div>
        )}

        {loading ? (
          <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
            Carregando questões extraídas...
          </div>
        ) : !exam ? null : filteredQuestions.length === 0 ? (
          <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
            Nenhuma questão encontrada para o filtro selecionado.
          </div>
        ) : (
          filteredQuestions.map((question) => (
            <QuestionEditorCard
              key={question.id}
              question={question}
              onUpdated={handleQuestionUpdated}
              onDeleted={handleQuestionDeleted}
            />
          ))
        )}
      </main>
    </div>
  );
}
