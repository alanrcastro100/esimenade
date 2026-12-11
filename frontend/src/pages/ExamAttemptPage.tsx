import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Flag,
  LayoutList,
  Lock,
  Rows3,
  XCircle,
  Zap,
} from "lucide-react";

import { ApiError } from "../api/client";
import { studentExamsApi } from "../api/studentExams";
import { MarkdownContent } from "../components/MarkdownContent";
import { TopAppBar } from "../components/TopAppBar";
import type {
  AttemptStateResponse,
  SavedAnswerResponse,
  StudentQuestion,
} from "../types/attempt";
import type { OptionLetter } from "../types/exam";

const OPTION_LETTERS: OptionLetter[] = ["A", "B", "C", "D", "E"];

type ViewMode = "sequential" | "block";

function getOptionText(question: StudentQuestion, letter: OptionLetter): string {
  switch (letter) {
    case "A":
      return question.option_a;
    case "B":
      return question.option_b;
    case "C":
      return question.option_c;
    case "D":
      return question.option_d;
    case "E":
      return question.option_e;
  }
}

export function ExamAttemptPage() {
  const { examId, attemptId } = useParams();
  const navigate = useNavigate();

  const [attempt, setAttempt] = useState<AttemptStateResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [viewMode, setViewMode] = useState<ViewMode>("sequential");
  const [currentIndex, setCurrentIndex] = useState(0);

  const [answersMap, setAnswersMap] = useState<Record<number, SavedAnswerResponse>>({});
  const [draftMap, setDraftMap] = useState<Record<number, OptionLetter>>({});
  const [savingMap, setSavingMap] = useState<Record<number, boolean>>({});
  const [justSavedMap, setJustSavedMap] = useState<Record<number, boolean>>({});
  const [questionErrorMap, setQuestionErrorMap] = useState<Record<number, string | null>>({});

  const [finishing, setFinishing] = useState(false);

  useEffect(() => {
    const parsedAttemptId = Number(attemptId);
    if (!Number.isInteger(parsedAttemptId)) {
      setLoadError("Identificador de tentativa inválido.");
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setLoadError(null);

    studentExamsApi
      .getAttempt(parsedAttemptId)
      .then((data) => {
        if (cancelled) return;
        if (data.status === "completed") {
          navigate(`/attempts/${data.attempt_id}/result`, { replace: true });
          return;
        }
        if (examId && Number(examId) !== data.exam.id) {
          navigate(`/exams/${data.exam.id}/attempt/${data.attempt_id}`, { replace: true });
        }

        const initialAnswers: Record<number, SavedAnswerResponse> = {};
        const initialDrafts: Record<number, OptionLetter> = {};
        for (const ans of data.answers) {
          initialAnswers[ans.question_id] = ans;
          initialDrafts[ans.question_id] = ans.selected_option;
        }

        setAttempt(data);
        setAnswersMap(initialAnswers);
        setDraftMap(initialDrafts);
        setCurrentIndex(0);
      })
      .catch((err) => {
        if (cancelled) return;
        setLoadError(
          err instanceof ApiError
            ? err.message
            : "Não foi possível carregar o simulado.",
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [attemptId, examId, navigate]);

  const questions = attempt?.questions ?? [];
  const isImmediate = attempt?.correction_mode === "immediate";

  const stats = useMemo(() => {
    const total = questions.length;
    let answered = 0;
    let correct = 0;
    let wrong = 0;
    for (const q of questions) {
      const saved = answersMap[q.id];
      if (saved) {
        answered += 1;
        if (saved.is_locked) {
          if (saved.is_correct) correct += 1;
          else wrong += 1;
        }
      }
    }
    return {
      total,
      answered,
      unanswered: Math.max(0, total - answered),
      correct,
      wrong,
    };
  }, [questions, answersMap]);

  function flashQuestionSaved(questionId: number) {
    setJustSavedMap((prev) => ({ ...prev, [questionId]: true }));
    window.setTimeout(() => {
      setJustSavedMap((prev) => ({ ...prev, [questionId]: false }));
    }, 1600);
  }

  function handleNavigateToQuestion(index: number, questionId: number) {
    setCurrentIndex(index);
    if (viewMode === "block") {
      const el = document.getElementById(`question-card-${questionId}`);
      el?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  async function handleOptionClick(question: StudentQuestion, letter: OptionLetter) {
    if (!attempt) return;
    const saved = answersMap[question.id];
    if (saved?.is_locked) return;

    setQuestionErrorMap((prev) => ({ ...prev, [question.id]: null }));
    setDraftMap((prev) => ({ ...prev, [question.id]: letter }));

    // In immediate mode, clicking only selects locally until "Confirmar Resposta" is pressed
    if (attempt.correction_mode === "immediate") {
      return;
    }

    // In final mode, auto-save immediately via upsert while keeping unlocked
    const previousSaved = saved;
    setSavingMap((prev) => ({ ...prev, [question.id]: true }));
    try {
      const res = await studentExamsApi.submitAnswer(attempt.attempt_id, question.id, letter);
      setAnswersMap((prev) => ({ ...prev, [question.id]: res }));
      flashQuestionSaved(question.id);
    } catch (err) {
      // Não deixa marcada na tela uma alternativa que o servidor não gravou
      setDraftMap((prev) => {
        const next = { ...prev };
        if (previousSaved) next[question.id] = previousSaved.selected_option;
        else delete next[question.id];
        return next;
      });
      setQuestionErrorMap((prev) => ({
        ...prev,
        [question.id]:
          err instanceof ApiError ? err.message : "Falha ao salvar resposta automaticamente.",
      }));
    } finally {
      setSavingMap((prev) => ({ ...prev, [question.id]: false }));
    }
  }

  async function handleConfirmImmediateAnswer(question: StudentQuestion) {
    if (!attempt || attempt.correction_mode !== "immediate") return;
    const saved = answersMap[question.id];
    if (saved?.is_locked) return;

    const selected = draftMap[question.id];
    if (!selected) return;

    setQuestionErrorMap((prev) => ({ ...prev, [question.id]: null }));
    setSavingMap((prev) => ({ ...prev, [question.id]: true }));
    try {
      const res = await studentExamsApi.submitAnswer(attempt.attempt_id, question.id, selected);
      setAnswersMap((prev) => ({ ...prev, [question.id]: res }));
    } catch (err) {
      setQuestionErrorMap((prev) => ({
        ...prev,
        [question.id]:
          err instanceof ApiError ? err.message : "Não foi possível confirmar a resposta.",
      }));
    } finally {
      setSavingMap((prev) => ({ ...prev, [question.id]: false }));
    }
  }

  async function handleFinishAttempt() {
    if (!attempt) return;
    setActionError(null);

    const anySaving = Object.values(savingMap).some(Boolean);
    if (anySaving) {
      setActionError("Aguarde o salvamento da resposta em andamento antes de finalizar.");
      return;
    }

    if (stats.unanswered > 0) {
      const message = isImmediate
        ? `Você ainda possui ${stats.unanswered} questão(ões) não confirmada(s)/em branco. Deseja finalizar o simulado mesmo assim?`
        : `Você ainda possui ${stats.unanswered} questão(ões) em branco. Deseja finalizar e corrigir a prova mesmo assim?`;
      if (!window.confirm(message)) return;
    } else {
      const confirmed = window.confirm(
        "Deseja encerrar o simulado e visualizar o relatório consolidado?",
      );
      if (!confirmed) return;
    }

    setFinishing(true);
    try {
      await studentExamsApi.finishAttempt(attempt.attempt_id);
      navigate(`/attempts/${attempt.attempt_id}/result`, { replace: true });
    } catch (err) {
      setActionError(
        err instanceof ApiError ? err.message : "Não foi possível finalizar o simulado.",
      );
      setFinishing(false);
    }
  }

  function renderQuestionCard(question: StudentQuestion, index: number) {
    const saved = answersMap[question.id];
    const isLocked = Boolean(saved?.is_locked);
    const selectedDraft = draftMap[question.id];
    const isSaving = Boolean(savingMap[question.id]);
    const justSaved = Boolean(justSavedMap[question.id]);
    const qError = questionErrorMap[question.id];

    return (
      <article
        key={question.id}
        id={`question-card-${question.id}`}
        className="scroll-mt-44 rounded-3xl bg-md-surface p-5 sm:p-7 border border-md-outline-variant/40 shadow-xs"
      >
        {/* Cabeçalho da questão */}
        <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-md-outline-variant/30">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="inline-flex h-8 items-center rounded-full bg-md-primary-container px-3.5 text-sm font-medium text-md-on-primary-container">
              Questão {String(question.number).padStart(2, "0")}
            </span>

            {isImmediate ? (
              saved?.is_locked ? (
                saved.is_correct ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800 border border-emerald-200">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Correta • Travada
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 rounded-full bg-md-error-container px-3 py-1 text-xs font-medium text-md-on-error-container">
                    <XCircle className="h-3.5 w-3.5 text-md-error" />
                    Incorreta • Gabarito {saved.correct_option}
                  </span>
                )
              ) : selectedDraft ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800 border border-amber-200">
                  Alternativa {selectedDraft} marcada (confirme para gravar)
                </span>
              ) : (
                <span className="inline-flex items-center rounded-full bg-md-surface-container px-3 py-1 text-xs font-medium text-md-on-surface-variant">
                  Não respondida
                </span>
              )
            ) : saved ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-md-primary-container/70 px-3 py-1 text-xs font-medium text-md-on-primary-container">
                <Check className="h-3.5 w-3.5" />
                Alternativa {saved.selected_option} salva
              </span>
            ) : (
              <span className="inline-flex items-center rounded-full bg-md-surface-container px-3 py-1 text-xs font-medium text-md-on-surface-variant">
                Em branco
              </span>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs">
            {isSaving && (
              <span className="inline-flex items-center gap-1.5 text-md-on-surface-variant">
                <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-md-primary border-t-transparent" />
                Salvando...
              </span>
            )}
            {!isSaving && justSaved && (
              <span className="inline-flex items-center gap-1 font-medium text-md-primary">
                <Check className="h-3.5 w-3.5" />
                Resposta salva
              </span>
            )}
            {isLocked && (
              <span className="inline-flex items-center gap-1 text-md-on-surface-variant">
                <Lock className="h-3.5 w-3.5" />
                Resposta bloqueada
              </span>
            )}
          </div>
        </div>

        {qError && (
          <div
            role="alert"
            className="mt-4 flex items-center gap-2 rounded-2xl bg-md-error-container px-4 py-2.5 text-xs text-md-on-error-container"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-md-error" />
            <span>{qError}</span>
          </div>
        )}

        {/* Imagens extraídas */}
        {question.images.length > 0 && (
          <div className="mt-5 flex flex-wrap gap-3">
            {question.images.map((img) => (
              <div
                key={img.id}
                className="rounded-2xl border border-md-outline-variant/50 bg-md-surface-container-low p-2.5"
              >
                <img
                  src={img.url}
                  alt={`Figura da questão ${question.number}`}
                  className="max-h-72 max-w-full rounded-xl object-contain"
                />
              </div>
            ))}
          </div>
        )}

        {/* Enunciado */}
        <div className="mt-5">
          <MarkdownContent content={question.statement} />
        </div>

        {/* Alternativas A–E */}
        <div className="mt-5 space-y-2.5">
          {OPTION_LETTERS.map((letter) => {
            const optionText = getOptionText(question, letter);
            const isSelected = (saved?.selected_option ?? selectedDraft) === letter;

            let cardStyle =
              "border-md-outline-variant/60 bg-md-surface-container-low/60 text-md-on-surface hover:border-md-primary/50 hover:bg-md-primary-container/20";
            let badgeStyle =
              "bg-md-surface text-md-on-surface-variant border border-md-outline-variant";
            let pillTag: { text: string; className: string } | null = null;

            if (saved?.is_locked) {
              const isOfficialKey = saved.correct_option === letter;
              const isChosen = saved.selected_option === letter;

              if (isOfficialKey) {
                cardStyle = "border-emerald-500 bg-emerald-50/80 text-emerald-950";
                badgeStyle = "bg-emerald-600 text-white";
                pillTag = {
                  text: isChosen ? "Sua resposta • Correta" : "Gabarito oficial",
                  className: "bg-emerald-600 text-white",
                };
              } else if (isChosen) {
                cardStyle = "border-md-error bg-md-error-container/60 text-md-on-error-container";
                badgeStyle = "bg-md-error text-white";
                pillTag = {
                  text: "Sua resposta",
                  className: "bg-md-error text-white",
                };
              } else {
                cardStyle =
                  "border-md-outline-variant/40 bg-md-surface-container-low/40 text-md-on-surface-variant opacity-80";
              }
            } else if (isSelected) {
              cardStyle =
                "border-md-primary bg-md-primary-container/50 text-md-on-primary-container";
              badgeStyle = "bg-md-primary text-md-on-primary";
            }

            return (
              <button
                key={letter}
                type="button"
                disabled={isLocked || isSaving}
                onClick={() => void handleOptionClick(question, letter)}
                className={`flex w-full items-start gap-3 rounded-2xl border px-4 py-3.5 text-left text-sm transition ${
                  isLocked ? "cursor-default" : "cursor-pointer"
                } ${cardStyle}`}
              >
                <span
                  className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${badgeStyle}`}
                >
                  {letter}
                </span>
                <div className="flex-1 min-w-0">
                  <MarkdownContent content={optionText} />
                </div>
                {pillTag && (
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${pillTag.className}`}
                  >
                    {pillTag.text}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Ação / Feedback do Modo Imediato (PB08) */}
        {isImmediate && (
          <div className="mt-5">
            {saved?.is_locked ? (
              saved.is_correct ? (
                <div
                  role="status"
                  className="flex items-start gap-3 rounded-2xl bg-emerald-50 px-4 py-3.5 text-sm text-emerald-900 border border-emerald-200"
                >
                  <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                  <div>
                    <p className="font-medium">
                      Resposta correta! Alternativa {saved.selected_option} confirmada.
                    </p>
                    <p className="mt-0.5 text-xs text-emerald-800">
                      Esta questão já foi gravada e não pode mais ser alterada.
                    </p>
                  </div>
                </div>
              ) : (
                <div
                  role="status"
                  className="flex items-start gap-3 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container border border-md-error/20"
                >
                  <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-md-error" />
                  <div>
                    <p className="font-medium">
                      Resposta incorreta. Você marcou {saved.selected_option} • Gabarito oficial:{" "}
                      {saved.correct_option}.
                    </p>
                    <p className="mt-0.5 text-xs opacity-90">
                      Esta questão já foi gravada e não pode mais ser alterada.
                    </p>
                  </div>
                </div>
              )
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <span className="text-xs text-md-on-surface-variant">
                  No modo imediato, a resposta será travada assim que você confirmar.
                </span>
                <button
                  type="button"
                  disabled={!selectedDraft || isSaving}
                  onClick={() => void handleConfirmImmediateAnswer(question)}
                  className="inline-flex items-center gap-2 rounded-full bg-md-primary px-5 py-2.5 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover disabled:opacity-45 cursor-pointer"
                >
                  {isSaving ? (
                    <>
                      <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                      <span>Confirmando...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-4 w-4" />
                      <span>Confirmar Resposta</span>
                    </>
                  )}
                </button>
              </div>
            )}
          </div>
        )}

        {/* Rodapé de navegação no modo Sequencial (PB07) */}
        {viewMode === "sequential" && questions.length > 1 && (
          <div className="mt-6 flex items-center justify-between gap-3 pt-4 border-t border-md-outline-variant/30">
            <button
              type="button"
              disabled={index === 0}
              onClick={() => handleNavigateToQuestion(index - 1, questions[index - 1].id)}
              className="inline-flex items-center gap-1.5 rounded-full border border-md-outline-variant px-4 py-2 text-sm font-medium text-md-on-surface-variant transition hover:bg-md-surface-container disabled:opacity-40 cursor-pointer"
            >
              <ArrowLeft className="h-4 w-4" />
              <span>Anterior</span>
            </button>

            <span className="text-xs font-medium text-md-on-surface-variant">
              {index + 1} de {questions.length}
            </span>

            {index < questions.length - 1 ? (
              <button
                type="button"
                onClick={() => handleNavigateToQuestion(index + 1, questions[index + 1].id)}
                className="inline-flex items-center gap-1.5 rounded-full bg-md-primary-container px-4 py-2 text-sm font-medium text-md-on-primary-container transition hover:bg-md-primary-container/80 cursor-pointer"
              >
                <span>Próxima</span>
                <ArrowRight className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="button"
                disabled={finishing}
                onClick={() => void handleFinishAttempt()}
                className="inline-flex items-center gap-1.5 rounded-full bg-md-primary px-5 py-2 text-sm font-medium text-md-on-primary transition hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
              >
                <Flag className="h-4 w-4" />
                <span>{isImmediate ? "Finalizar Simulado" : "Finalizar e Corrigir"}</span>
              </button>
            )}
          </div>
        )}
      </article>
    );
  }

  return (
    <div className="min-h-screen bg-md-surface-container-low pb-16">
      <TopAppBar />

      {/* Barra fixa do simulado: modo, alternador Sequencial/Bloco (PB07) e finalização */}
      <div className="sticky top-16 z-10 border-b border-md-outline-variant/40 bg-md-surface/95 backdrop-blur">
        <div className="mx-auto max-w-6xl px-4 py-3.5 sm:px-6">
          <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
            <div className="min-w-0">
              <button
                type="button"
                onClick={() => navigate("/exams")}
                className="inline-flex items-center gap-1.5 text-xs font-medium text-md-primary hover:underline cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                <span>Voltar aos simulados</span>
              </button>

              <div className="mt-1 flex flex-wrap items-center gap-2">
                <h1 className="text-base sm:text-lg font-medium text-md-on-surface truncate">
                  {attempt ? `${attempt.exam.title} (${attempt.exam.year})` : "Carregando simulado..."}
                </h1>
                {attempt && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-md-primary-container px-3 py-0.5 text-xs font-medium text-md-on-primary-container">
                    {isImmediate ? (
                      <>
                        <Zap className="h-3.5 w-3.5" />
                        <span>Correção Imediata</span>
                      </>
                    ) : (
                      <>
                        <ClipboardCheck className="h-3.5 w-3.5" />
                        <span>Correção ao Final</span>
                      </>
                    )}
                  </span>
                )}
              </div>
            </div>

            {attempt && (
              <div className="flex flex-wrap items-center gap-2.5">
                {/* Alternador de visualização: Sequencial vs. Em Bloco (PB07) */}
                <div
                  role="group"
                  aria-label="Modo de navegação das questões"
                  className="inline-flex rounded-full bg-md-surface-container p-1 border border-md-outline-variant/40"
                >
                  <button
                    type="button"
                    onClick={() => setViewMode("sequential")}
                    className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                      viewMode === "sequential"
                        ? "bg-md-primary text-md-on-primary shadow-xs"
                        : "text-md-on-surface-variant hover:text-md-on-surface"
                    }`}
                  >
                    <Rows3 className="h-3.5 w-3.5" />
                    <span>Sequencial (1 por vez)</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setViewMode("block")}
                    className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                      viewMode === "block"
                        ? "bg-md-primary text-md-on-primary shadow-xs"
                        : "text-md-on-surface-variant hover:text-md-on-surface"
                    }`}
                  >
                    <LayoutList className="h-3.5 w-3.5" />
                    <span>Em Bloco (todas na tela)</span>
                  </button>
                </div>

                <button
                  type="button"
                  disabled={finishing}
                  onClick={() => void handleFinishAttempt()}
                  className="inline-flex items-center gap-2 rounded-full bg-md-primary px-5 py-2 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
                >
                  <Flag className="h-4 w-4" />
                  <span>
                    {finishing
                      ? "Finalizando..."
                      : isImmediate
                        ? "Finalizar e Ver Resultado"
                        : "Finalizar e Corrigir Prova"}
                  </span>
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 space-y-5">
        {loadError && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-md-error" />
            <span>{loadError}</span>
          </div>
        )}

        {actionError && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-md-error" />
            <span>{actionError}</span>
          </div>
        )}

        {loading ? (
          <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
            Carregando questões do simulado...
          </div>
        ) : attempt && questions.length > 0 ? (
          <>
            {/* Mapa numerado de navegação 1..N */}
            <section
              aria-label="Mapa de questões"
              className="rounded-3xl bg-md-surface p-4 sm:p-5 border border-md-outline-variant/40 shadow-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <span className="text-xs font-medium text-md-on-surface-variant">
                  Progresso:{" "}
                  <strong className="text-md-on-surface">
                    {stats.answered} de {stats.total}
                  </strong>{" "}
                  {isImmediate ? "confirmadas" : "respondidas"}
                </span>

                <div className="flex flex-wrap items-center gap-3 text-[11px] text-md-on-surface-variant">
                  {isImmediate ? (
                    <>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
                        Acerto ({stats.correct})
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-full bg-md-error" />
                        Erro ({stats.wrong})
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-full bg-md-surface-container-high" />
                        Pendente ({stats.unanswered})
                      </span>
                    </>
                  ) : (
                    <>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-full bg-md-primary" />
                        Respondida ({stats.answered})
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <span className="h-2.5 w-2.5 rounded-full bg-md-surface-container-high" />
                        Em branco ({stats.unanswered})
                      </span>
                    </>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {questions.map((q, idx) => {
                  const saved = answersMap[q.id];
                  const hasDraft = Boolean(draftMap[q.id]);
                  const isCurrent = viewMode === "sequential" && idx === currentIndex;

                  let pillClass =
                    "bg-md-surface-container text-md-on-surface-variant border-transparent hover:bg-md-surface-container-high";

                  if (isImmediate) {
                    if (saved?.is_locked) {
                      pillClass = saved.is_correct
                        ? "bg-emerald-100 text-emerald-900 border-emerald-300"
                        : "bg-md-error-container text-md-on-error-container border-md-error/40";
                    } else if (hasDraft) {
                      pillClass =
                        "bg-md-primary-container/35 text-md-primary border-md-primary/50";
                    }
                  } else if (saved) {
                    pillClass =
                      "bg-md-primary-container text-md-on-primary-container border-md-primary/30";
                  }

                  return (
                    <button
                      key={q.id}
                      type="button"
                      onClick={() => handleNavigateToQuestion(idx, q.id)}
                      aria-label={`Ir para questão ${q.number}`}
                      aria-current={isCurrent ? "step" : undefined}
                      className={`flex h-9 w-9 items-center justify-center rounded-xl border text-xs font-medium transition cursor-pointer ${pillClass} ${
                        isCurrent ? "ring-2 ring-md-primary ring-offset-1" : ""
                      }`}
                    >
                      {String(q.number).padStart(2, "0")}
                    </button>
                  );
                })}
              </div>
            </section>

            {/* Renderização Sequencial (1 questão) ou Em Bloco (todas na tela) */}
            {viewMode === "sequential" ? (
              renderQuestionCard(questions[currentIndex], currentIndex)
            ) : (
              <div className="space-y-5">
                {questions.map((q, idx) => renderQuestionCard(q, idx))}

                <div className="flex justify-end pt-2">
                  <button
                    type="button"
                    disabled={finishing}
                    onClick={() => void handleFinishAttempt()}
                    className="inline-flex items-center gap-2 rounded-full bg-md-primary px-6 py-3 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover disabled:opacity-50 cursor-pointer"
                  >
                    <Flag className="h-4 w-4" />
                    <span>
                      {finishing
                        ? "Finalizando..."
                        : isImmediate
                          ? "Finalizar e Ver Resultado"
                          : "Finalizar e Corrigir Prova"}
                    </span>
                  </button>
                </div>
              </div>
            )}
          </>
        ) : null}
      </main>
    </div>
  );
}
