import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Award,
  CheckCircle2,
  ClipboardCheck,
  MinusCircle,
  RotateCcw,
  XCircle,
  Zap,
} from "lucide-react";

import { ApiError } from "../api/client";
import { studentExamsApi } from "../api/studentExams";
import { MarkdownContent } from "../components/MarkdownContent";
import { TopAppBar } from "../components/TopAppBar";
import type {
  AttemptFinishResponse,
  AttemptQuestionDetail,
  AttemptStateResponse,
  StudentQuestion,
} from "../types/attempt";
import type { OptionLetter } from "../types/exam";

const OPTION_LETTERS: OptionLetter[] = ["A", "B", "C", "D", "E"];

type ResultFilter = "all" | "correct" | "wrong" | "unanswered";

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

export function AttemptResultPage() {
  const { attemptId } = useParams();
  const navigate = useNavigate();

  const [attempt, setAttempt] = useState<AttemptStateResponse | null>(null);
  const [report, setReport] = useState<AttemptFinishResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<ResultFilter>("all");

  useEffect(() => {
    const parsedAttemptId = Number(attemptId);
    if (!Number.isInteger(parsedAttemptId)) {
      setError("Identificador de tentativa inválido.");
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    // Abrir o relatório nunca encerra um simulado em andamento: apenas redireciona para ele.
    studentExamsApi
      .getAttempt(parsedAttemptId)
      .then(async (state) => {
        if (cancelled) return;
        if (state.status !== "completed") {
          navigate(`/exams/${state.exam.id}/attempt/${state.attempt_id}`, { replace: true });
          return;
        }
        // finish é idempotente em tentativa concluída e devolve o relatório consolidado
        const finishReport = await studentExamsApi.finishAttempt(parsedAttemptId);
        if (cancelled) return;
        setReport(finishReport);
        setAttempt(state);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError
            ? err.message
            : "Não foi possível carregar o relatório do simulado.",
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [attemptId, navigate]);

  const reviewItems = useMemo(() => {
    if (!attempt || !report) return [];
    const questionsById = new Map<number, StudentQuestion>(
      attempt.questions.map((q) => [q.id, q]),
    );

    return report.details
      .map((detail: AttemptQuestionDetail) => {
        const question = questionsById.get(detail.question_id);
        return question ? { detail, question } : null;
      })
      .filter((item): item is { detail: AttemptQuestionDetail; question: StudentQuestion } =>
        Boolean(item),
      );
  }, [attempt, report]);

  const filteredItems = useMemo(() => {
    if (filter === "correct") {
      return reviewItems.filter((item) => item.detail.is_correct);
    }
    if (filter === "wrong") {
      return reviewItems.filter(
        (item) => item.detail.selected_option !== null && !item.detail.is_correct,
      );
    }
    if (filter === "unanswered") {
      return reviewItems.filter((item) => item.detail.selected_option === null);
    }
    return reviewItems;
  }, [reviewItems, filter]);

  const formattedAccuracy = report
    ? report.accuracy_percent.toLocaleString("pt-BR", {
        minimumFractionDigits: Number.isInteger(report.accuracy_percent) ? 0 : 1,
        maximumFractionDigits: 2,
      })
    : "0";

  return (
    <div className="min-h-screen bg-md-surface-container-low pb-16">
      <TopAppBar />

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 space-y-6">
        {/* Cabeçalho do Relatório Consolidado — PB09 */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <button
              type="button"
              onClick={() => navigate("/exams")}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-md-primary hover:underline cursor-pointer"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Voltar para a lista de simulados</span>
            </button>

            <div className="mt-1.5 flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl font-medium text-md-on-surface">
                Relatório de Desempenho
              </h1>
              {attempt && (
                <span className="inline-flex items-center gap-1 rounded-full bg-md-primary-container px-3 py-0.5 text-xs font-medium text-md-on-primary-container">
                  {attempt.correction_mode === "immediate" ? (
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

            {attempt && (
              <p className="mt-1 text-sm text-md-on-surface-variant">
                {attempt.exam.title} • Edição {attempt.exam.year}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={() => navigate("/exams")}
            className="inline-flex items-center gap-2 self-start rounded-full bg-md-primary px-5 py-2.5 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover cursor-pointer"
          >
            <RotateCcw className="h-4 w-4" />
            <span>Realizar Novo Simulado</span>
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="flex items-start gap-3 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container"
          >
            <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-md-error" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
            Consolidando resultado do simulado...
          </div>
        ) : report && attempt ? (
          <>
            {/* Cards de Resumo: Acertos, Erros, Em branco e % de Acerto */}
            <section
              aria-label="Resumo do desempenho"
              className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
            >
              {/* Acertos */}
              <div className="rounded-3xl bg-md-surface p-5 border border-emerald-200 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-md-on-surface-variant">
                    Acertos
                  </span>
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-700">
                    <CheckCircle2 className="h-5 w-5" />
                  </div>
                </div>
                <p className="mt-3 text-3xl font-bold text-emerald-700">
                  {report.correct_count}
                </p>
                <p className="mt-1 text-xs text-md-on-surface-variant">
                  de {report.total_questions} questões da prova
                </p>
              </div>

              {/* Erros */}
              <div className="rounded-3xl bg-md-surface p-5 border border-md-error/25 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-md-on-surface-variant">
                    Erros
                  </span>
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-md-error-container text-md-error">
                    <XCircle className="h-5 w-5" />
                  </div>
                </div>
                <p className="mt-3 text-3xl font-bold text-md-error">
                  {report.wrong_count}
                </p>
                <p className="mt-1 text-xs text-md-on-surface-variant">
                  respostas divergentes do gabarito
                </p>
              </div>

              {/* Em branco */}
              <div className="rounded-3xl bg-md-surface p-5 border border-md-outline-variant/50 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-md-on-surface-variant">
                    Em branco
                  </span>
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-md-surface-container text-md-on-surface-variant">
                    <MinusCircle className="h-5 w-5" />
                  </div>
                </div>
                <p className="mt-3 text-3xl font-bold text-md-on-surface">
                  {report.unanswered_count}
                </p>
                <p className="mt-1 text-xs text-md-on-surface-variant">
                  questões não respondidas
                </p>
              </div>

              {/* % de Acerto */}
              <div className="rounded-3xl bg-md-primary-container/60 p-5 border border-md-primary/20 shadow-xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-md-on-primary-container">
                    % de Acerto
                  </span>
                  <div className="flex h-9 w-9 items-center justify-center rounded-2xl bg-md-surface text-md-primary">
                    <Award className="h-5 w-5" />
                  </div>
                </div>
                <p className="mt-3 text-3xl font-bold text-md-primary">
                  {formattedAccuracy}%
                </p>
                <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-md-surface/80">
                  <div
                    className="h-full rounded-full bg-md-primary transition-all"
                    style={{ width: `${Math.min(100, Math.max(0, report.accuracy_percent))}%` }}
                  />
                </div>
              </div>
            </section>

            {/* Filtros da revisão questão a questão */}
            <section className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-lg font-medium text-md-on-surface">
                  Revisão Questão a Questão
                </h2>

                <div className="flex flex-wrap items-center gap-2">
                  {(
                    [
                      ["all", `Todas (${report.total_questions})`],
                      ["correct", `Acertos (${report.correct_count})`],
                      ["wrong", `Erros (${report.wrong_count})`],
                      ["unanswered", `Em branco (${report.unanswered_count})`],
                    ] as const
                  ).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setFilter(key)}
                      className={`rounded-full px-3.5 py-1.5 text-xs font-medium transition cursor-pointer ${
                        filter === key
                          ? "bg-md-primary text-md-on-primary"
                          : "bg-md-surface text-md-on-surface-variant border border-md-outline-variant/50 hover:bg-md-surface-container"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {filteredItems.length === 0 ? (
                <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
                  Nenhuma questão encontrada para o filtro selecionado.
                </div>
              ) : (
                <div className="space-y-5">
                  {filteredItems.map(({ detail, question }) => {
                    const isBlank = detail.selected_option === null;

                    return (
                      <article
                        key={question.id}
                        className="rounded-3xl bg-md-surface p-5 sm:p-7 border border-md-outline-variant/40 shadow-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-md-outline-variant/30">
                          <div className="flex flex-wrap items-center gap-2.5">
                            <span className="inline-flex h-8 items-center rounded-full bg-md-primary-container px-3.5 text-sm font-medium text-md-on-primary-container">
                              Questão {String(question.number).padStart(2, "0")}
                            </span>

                            {detail.is_correct ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-800 border border-emerald-200">
                                <CheckCircle2 className="h-3.5 w-3.5" />
                                Acertou
                              </span>
                            ) : isBlank ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800 border border-amber-200">
                                <MinusCircle className="h-3.5 w-3.5" />
                                Em branco
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 rounded-full bg-md-error-container px-3 py-1 text-xs font-medium text-md-on-error-container">
                                <XCircle className="h-3.5 w-3.5 text-md-error" />
                                Errou
                              </span>
                            )}
                          </div>

                          <div className="text-xs font-medium text-md-on-surface-variant">
                            Sua resposta:{" "}
                            <strong className="text-md-on-surface">
                              {detail.selected_option ?? "Em branco"}
                            </strong>{" "}
                            • Gabarito oficial:{" "}
                            <strong className="text-emerald-700">
                              {detail.correct_option}
                            </strong>
                          </div>
                        </div>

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

                        <div className="mt-5">
                          <MarkdownContent content={question.statement} />
                        </div>

                        <div className="mt-5 space-y-2.5">
                          {OPTION_LETTERS.map((letter) => {
                            const optionText = getOptionText(question, letter);
                            const isOfficialKey = detail.correct_option === letter;
                            const isSelected = detail.selected_option === letter;

                            let cardStyle =
                              "border-md-outline-variant/45 bg-md-surface-container-low/50 text-md-on-surface";
                            let badgeStyle =
                              "bg-md-surface text-md-on-surface-variant border border-md-outline-variant";
                            let tag: { label: string; className: string } | null = null;

                            if (isOfficialKey) {
                              cardStyle = "border-emerald-500 bg-emerald-50/80 text-emerald-950";
                              badgeStyle = "bg-emerald-600 text-white";
                              tag = {
                                label: isSelected ? "Sua resposta • Correta" : "Gabarito oficial",
                                className: "bg-emerald-600 text-white",
                              };
                            } else if (isSelected) {
                              cardStyle =
                                "border-md-error bg-md-error-container/60 text-md-on-error-container";
                              badgeStyle = "bg-md-error text-white";
                              tag = {
                                label: "Sua resposta",
                                className: "bg-md-error text-white",
                              };
                            }

                            return (
                              <div
                                key={letter}
                                className={`flex w-full items-start gap-3 rounded-2xl border px-4 py-3.5 text-left text-sm ${cardStyle}`}
                              >
                                <span
                                  className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${badgeStyle}`}
                                >
                                  {letter}
                                </span>
                                <div className="flex-1 min-w-0">
                                  <MarkdownContent content={optionText} />
                                </div>
                                {tag && (
                                  <span
                                    className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-medium ${tag.className}`}
                                  >
                                    {tag.label}
                                  </span>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          </>
        ) : null}
      </main>
    </div>
  );
}
