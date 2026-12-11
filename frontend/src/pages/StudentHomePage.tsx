import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertCircle,
  BookOpenCheck,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  GraduationCap,
  Play,
  RefreshCw,
  X,
  Zap,
} from "lucide-react";

import { ApiError } from "../api/client";
import { studentExamsApi } from "../api/studentExams";
import { TopAppBar } from "../components/TopAppBar";
import { useAuth } from "../contexts/AuthContext";
import type { CorrectionMode, StudentExamSummary } from "../types/attempt";

export function StudentHomePage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [exams, setExams] = useState<StudentExamSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [modalExam, setModalExam] = useState<StudentExamSummary | null>(null);
  const [selectedMode, setSelectedMode] = useState<CorrectionMode>("immediate");
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);

  async function loadPublishedExams() {
    setLoading(true);
    setError(null);
    try {
      const data = await studentExamsApi.listExams();
      setExams(data);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível carregar os simulados disponíveis.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadPublishedExams();
  }, []);

  function openStartModal(exam: StudentExamSummary) {
    setModalExam(exam);
    setSelectedMode("immediate");
    setStartError(null);
  }

  function closeStartModal() {
    if (starting) return;
    setModalExam(null);
    setStartError(null);
  }

  async function handleConfirmStart() {
    if (!modalExam) return;
    setStarting(true);
    setStartError(null);
    try {
      const created = await studentExamsApi.startAttempt(modalExam.id, selectedMode);
      navigate(`/exams/${created.exam.id}/attempt/${created.attempt_id}`);
    } catch (err) {
      setStartError(
        err instanceof ApiError
          ? err.message
          : "Não foi possível iniciar o simulado. Tente novamente.",
      );
      setStarting(false);
    }
  }

  return (
    <div className="min-h-screen bg-md-surface-container-low">
      <TopAppBar />

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 space-y-8">
        {/* Banner de boas-vindas — MD3 Primary Tonal Card */}
        <section className="rounded-3xl bg-md-primary-container/60 p-6 sm:p-8 border border-md-primary/15">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <div className="inline-flex items-center gap-1.5 rounded-full bg-md-surface px-3 py-1 text-xs font-medium text-md-primary shadow-xs">
                <GraduationCap className="h-3.5 w-3.5" />
                <span>Área de Simulados ENADE</span>
              </div>
              <h1 className="mt-3 text-2xl font-medium text-md-on-primary-container">
                Olá, {user?.name ?? "Aluno"}
              </h1>
              <p className="mt-1 text-sm text-md-on-primary-container/80">
                Escolha uma prova oficial liberada e selecione o modo de correção antes de iniciar.
              </p>
            </div>

            <button
              type="button"
              disabled={loading}
              onClick={() => void loadPublishedExams()}
              className="inline-flex items-center gap-2 self-start rounded-full bg-md-surface px-4 py-2 text-xs font-medium text-md-primary border border-md-outline-variant/50 transition hover:bg-md-surface-container disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Atualizar lista</span>
            </button>
          </div>
        </section>

        {/* Lista de Provas Liberadas — PB06 */}
        <section>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-medium text-md-on-surface">
              Simulados Disponíveis ({exams.length})
            </h2>
          </div>

          {error && (
            <div
              role="alert"
              className="mb-4 flex items-center gap-2.5 rounded-2xl bg-md-error-container px-4 py-3.5 text-sm text-md-on-error-container"
            >
              <AlertCircle className="h-5 w-5 shrink-0 text-md-error" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <div className="rounded-3xl bg-md-surface p-10 text-center text-sm text-md-on-surface-variant border border-md-outline-variant/40">
              Carregando provas liberadas...
            </div>
          ) : error && exams.length === 0 ? null : exams.length === 0 ? (
            <div className="rounded-3xl bg-md-surface p-10 text-center border border-md-outline-variant/40">
              <BookOpenCheck className="mx-auto h-10 w-10 text-md-primary/60" />
              <p className="mt-3 text-base font-medium text-md-on-surface">
                Nenhum simulado liberado no momento
              </p>
              <p className="mt-1 text-sm text-md-on-surface-variant">
                Assim que o professor homologar e liberar uma prova do ENADE, ela aparecerá aqui.
              </p>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              {exams.map((exam) => (
                <article
                  key={exam.id}
                  className="flex flex-col justify-between rounded-3xl bg-md-surface p-6 border border-md-outline-variant/40 shadow-xs transition hover:border-md-primary/35"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full bg-md-primary-container px-3 py-0.5 text-xs font-medium text-md-on-primary-container">
                        Edição {exam.year}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-full bg-md-surface-container px-3 py-0.5 text-xs font-medium text-md-on-surface-variant">
                        <FileText className="h-3.5 w-3.5" />
                        {exam.question_count} questões objetivas
                      </span>
                    </div>

                    <h3 className="mt-3 text-lg font-medium text-md-on-surface">
                      {exam.title}
                    </h3>
                    <p className="mt-1 text-xs text-md-on-surface-variant">
                      Navegação sequencial ou em bloco • Correção imediata ou ao final
                    </p>
                  </div>

                  <div className="mt-6 flex items-center justify-end">
                    <button
                      type="button"
                      onClick={() => openStartModal(exam)}
                      className="inline-flex items-center gap-2 rounded-full bg-md-primary px-5 py-2.5 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover cursor-pointer"
                    >
                      <Play className="h-4 w-4" />
                      <span>Iniciar Simulado</span>
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </main>

      {/* Modal de escolha do modo de correção — PB08 / PB09 */}
      {modalExam && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="start-modal-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-[1px]"
        >
          <div className="w-full max-w-lg rounded-[28px] bg-md-surface p-6 sm:p-8 shadow-xl border border-md-outline-variant/40">
            <div className="flex items-start justify-between gap-4">
              <div>
                <span className="inline-flex items-center rounded-full bg-md-primary-container px-3 py-0.5 text-xs font-medium text-md-on-primary-container">
                  Ano {modalExam.year} • {modalExam.question_count} questões
                </span>
                <h2
                  id="start-modal-title"
                  className="mt-2 text-xl font-medium text-md-on-surface"
                >
                  Escolha o modo de correção
                </h2>
                <p className="mt-1 text-sm text-md-on-surface-variant">
                  {modalExam.title}
                </p>
              </div>
              <button
                type="button"
                disabled={starting}
                onClick={closeStartModal}
                aria-label="Fechar modal"
                className="rounded-full p-2 text-md-on-surface-variant transition hover:bg-md-surface-container cursor-pointer"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            {startError && (
              <div
                role="alert"
                className="mt-4 flex items-start gap-2.5 rounded-2xl bg-md-error-container px-4 py-3 text-sm text-md-on-error-container"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-md-error" />
                <span>{startError}</span>
              </div>
            )}

            <div className="mt-5 space-y-3">
              {/* Opção 1: Correção Imediata (PB08) */}
              <button
                type="button"
                onClick={() => setSelectedMode("immediate")}
                className={`flex w-full items-start gap-3.5 rounded-2xl border p-4 text-left transition cursor-pointer ${
                  selectedMode === "immediate"
                    ? "border-md-primary bg-md-primary-container/45"
                    : "border-md-outline-variant/60 bg-md-surface-container-low hover:border-md-primary/40"
                }`}
              >
                <div
                  className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl ${
                    selectedMode === "immediate"
                      ? "bg-md-primary text-md-on-primary"
                      : "bg-md-primary-container text-md-primary"
                  }`}
                >
                  <Zap className="h-5 w-5" />
                </div>
                <div className="flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-md-on-surface">
                      Correção Imediata
                    </span>
                    {selectedMode === "immediate" && (
                      <CheckCircle2 className="h-4 w-4 text-md-primary" />
                    )}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-md-on-surface-variant">
                    Ao confirmar uma questão, a resposta é salva e <strong>travada</strong>,
                    exibindo na hora se você acertou e qual é o gabarito oficial.
                  </p>
                </div>
              </button>

              {/* Opção 2: Correção ao Final (PB09) */}
              <button
                type="button"
                onClick={() => setSelectedMode("final")}
                className={`flex w-full items-start gap-3.5 rounded-2xl border p-4 text-left transition cursor-pointer ${
                  selectedMode === "final"
                    ? "border-md-primary bg-md-primary-container/45"
                    : "border-md-outline-variant/60 bg-md-surface-container-low hover:border-md-primary/40"
                }`}
              >
                <div
                  className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl ${
                    selectedMode === "final"
                      ? "bg-md-primary text-md-on-primary"
                      : "bg-md-primary-container text-md-primary"
                  }`}
                >
                  <ClipboardCheck className="h-5 w-5" />
                </div>
                <div className="flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-md-on-surface">
                      Correção ao Final
                    </span>
                    {selectedMode === "final" && (
                      <CheckCircle2 className="h-4 w-4 text-md-primary" />
                    )}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-md-on-surface-variant">
                    Cada escolha é salva automaticamente e pode ser alterada livremente até você
                    finalizar a prova e gerar o relatório consolidado.
                  </p>
                </div>
              </button>
            </div>

            <div className="mt-6 flex items-center justify-end gap-2.5">
              <button
                type="button"
                disabled={starting}
                onClick={closeStartModal}
                className="rounded-full border border-md-outline-variant px-5 py-2.5 text-sm font-medium text-md-on-surface-variant transition hover:bg-md-surface-container disabled:opacity-50 cursor-pointer"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={starting}
                onClick={() => void handleConfirmStart()}
                className="inline-flex items-center gap-2 rounded-full bg-md-primary px-6 py-2.5 text-sm font-medium text-md-on-primary shadow-xs transition hover:bg-md-primary-hover disabled:opacity-60 cursor-pointer"
              >
                {starting ? (
                  <>
                    <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                    <span>Iniciando...</span>
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4" />
                    <span>Começar Prova</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
