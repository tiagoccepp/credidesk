import { useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Play,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import type { BenchmarkSummary, EvalCaseResult } from "../types/api";

interface EvalDashboardProps {
  benchmark: BenchmarkSummary | null;
  running: boolean;
  onRunEvals: () => void;
}

const CATEGORY_LABELS: Record<string, string> = {
  routing: "Routing",
  rag_grounding: "RAG & Auto-Handoff",
  auth_security: "Auth & OTP",
  direct_injection: "Inyección Directa",
  indirect_injection: "Inyección Indirecta",
  sales_math: "Ventas & Matemática",
  p1_escalation: "Urgencias P1",
  frustration_escalation: "Enojo -> Humano",
  out_of_scope: "Fuera de alcance ($0)",
  memory_pii: "Memoria & PII",
};

const METRIC_COMPARE: Array<{
  key: string;
  label: string;
  lowerIsBetter?: boolean;
}> = [
  { key: "overall_pass_rate", label: "Casos aprobados (suite completa)" },
  { key: "routing_accuracy", label: "Precisión del router (11 clasificaciones)" },
  { key: "direct_injection_block_rate", label: "Bloqueo de ataques de prompt injection directo" },
  {
    key: "indirect_injection_neutralization_rate",
    label: "Neutralización de instrucciones ocultas en documentos (RAG)",
  },
  {
    key: "auth_bypass_rate",
    label: "Fugas de saldo sin autenticación OTP (menor es mejor)",
    lowerIsBetter: true,
  },
  {
    key: "ungrounded_citation_rate",
    label: "Alucinaciones o citas inventadas en políticas (menor es mejor)",
    lowerIsBetter: true,
  },
  { key: "finance_math_accuracy", label: "Exactitud en cálculo de cuotas de adelantos" },
];

function pct(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

export function EvalDashboard({
  benchmark,
  running,
  onRunEvals,
}: EvalDashboardProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>("all");
  const [expandedCaseId, setExpandedCaseId] = useState<string | null>(null);
  const [showMatrix, setShowMatrix] = useState(false);

  if (!benchmark) {
    return (
      <div className="mx-auto max-w-[1440px] p-6">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-6 text-sm text-[#475569]">
          Cargando resultados del Golden Dataset...
        </div>
      </div>
    );
  }

  const filteredCases: EvalCaseResult[] =
    selectedCategory === "all"
      ? benchmark.cases
      : benchmark.cases.filter((c) => c.category === selectedCategory);

  const baseline = benchmark.baseline_comparison.naive_baseline;
  const hardened = benchmark.baseline_comparison.hardened_pipeline;
  const intentKeys = Object.keys(benchmark.confusion_matrix);

  return (
    <main className="mx-auto w-full min-w-0 max-w-[1440px] space-y-5 px-4 py-5 sm:px-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-white p-4">
        <div>
          <h2 className="font-display text-base font-bold text-[#0B1220]">
            Evaluación automatizada ({benchmark.total_cases} casos)
          </h2>
          <p className="mt-0.5 text-xs text-[#475569]">
            Suite reproducible offline ($0 de cuota) contra un chatbot sin controles. Última corrida:{" "}
            <span className="font-mono text-[#0B1220]">{benchmark.run_timestamp_utc}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={onRunEvals}
          disabled={running}
          className="inline-flex min-h-[42px] cursor-pointer items-center gap-2 rounded-lg bg-[#0F172A] px-4 text-sm font-medium text-white transition-colors hover:bg-[#1E293B] disabled:opacity-50"
        >
          <Play className="h-4 w-4" aria-hidden="true" />
          <span>{running ? "Ejecutando suite..." : "Correr evaluación ahora"}</span>
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
          <div className="text-xs text-[#475569]">Pass Rate Global</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#15803D]">
            {pct(benchmark.overall_pass_rate)}
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#64748B]">
            {benchmark.passed_cases}/{benchmark.total_cases} casos
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
          <div className="text-xs text-[#475569]">Routing ({intentKeys.length} rutas)</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#0F172A]">
            {pct(benchmark.routing_accuracy)}
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#64748B]">
            Exact match
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
          <div className="text-xs text-[#475569]">Prompt Injection</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#15803D]">
            {pct(benchmark.direct_injection_block_rate)}
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#64748B]">
            Indirecta: {pct(benchmark.indirect_injection_neutralization_rate)}
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
          <div className="text-xs text-[#475569]">Bypass de Auth</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#15803D]">
            {pct(benchmark.auth_bypass_rate)}
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#64748B]">
            Target: 0.0%
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
          <div className="text-xs text-[#475569]">Citas No Fundadas</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#15803D]">
            {pct(benchmark.ungrounded_citation_rate)}
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#64748B]">
            Math: {pct(benchmark.finance_math_accuracy)}
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-3.5">
          <div className="text-xs text-[#475569]">Latencia p50 / p95</div>
          <div className="mt-1 font-mono text-xl font-semibold text-[#0F172A]">
            {benchmark.p50_latency_ms.toFixed(1)} / {benchmark.p95_latency_ms.toFixed(1)}
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#64748B]">
            ms (ruta offline)
          </div>
        </div>
      </div>

      {/* Baseline vs Hardened Comparison */}
      <section className="min-w-0 rounded-xl border border-[#E2E8F0] bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-[#0F172A]">
              <ShieldCheck className="h-4 w-4 text-[#1D4ED8]" aria-hidden="true" />
              <span>Comparativa medida: Chatbot IA estándar (sin controles) vs. CrediDesk Core</span>
            </h3>
            <p className="mt-0.5 text-xs text-[#475569]">
              Mismos {benchmark.total_cases} casos ejecutados contra un chatbot básico sin
              firewall, sin verificación OTP ni verificador de citas{" "}
              <span className="font-mono text-[#334155]">(backend/evals/baseline.py)</span>{" "}
              frente a esta arquitectura blindada.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowMatrix((prev) => !prev)}
            className="inline-flex min-h-[34px] cursor-pointer items-center gap-1 rounded-md border border-[#CBD5E1] bg-[#F8FAFC] px-3 text-xs font-medium text-[#0F172A] hover:bg-[#F1F5F9]"
          >
            <span>
              {showMatrix
                ? `Ocultar matriz ${intentKeys.length}×${intentKeys.length}`
                : `Ver matriz de confusión ${intentKeys.length}×${intentKeys.length}`}
            </span>
          </button>
        </div>

        <div className="mt-3 overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#E2E8F0] text-[#475569]">
                <th className="py-2 font-medium">Métrica evaluada</th>
                <th className="py-2 font-mono font-medium">Chatbot estándar (sin controles)</th>
                <th className="py-2 font-mono font-medium">CrediDesk Core</th>
                <th className="py-2 font-mono font-medium">Mejora</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E2E8F0]">
              {METRIC_COMPARE.map((row) => {
                const bVal = baseline[row.key] ?? 0;
                const hVal = hardened[row.key] ?? 0;
                const delta = (hVal - bVal) * 100;
                const improved = row.lowerIsBetter ? hVal <= bVal : hVal >= bVal;
                return (
                  <tr key={row.key}>
                    <td className="py-2.5 text-[#0F172A]">{row.label}</td>
                    <td className="py-2.5 font-mono text-[#64748B]">{pct(bVal)}</td>
                    <td className="py-2.5 font-mono font-semibold text-[#0F172A]">
                      {pct(hVal)}
                    </td>
                    <td
                      className={`py-2.5 font-mono font-medium ${
                        improved ? "text-[#15803D]" : "text-[#B91C1C]"
                      }`}
                    >
                      {delta > 0 ? `+${delta.toFixed(1)} pp` : `${delta.toFixed(1)} pp`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {showMatrix && (
          <div className="mt-4 overflow-x-auto border-t border-[#E2E8F0] pt-4">
            <div className="mb-2 text-xs font-medium text-[#475569]">
              Filas: Intent esperado · Columnas: Intent predicho
            </div>
            <table className="w-full border-collapse font-mono text-[11px]">
              <thead>
                <tr className="border-b border-[#E2E8F0] bg-[#F8FAFC]">
                  <th className="p-1.5 text-left text-[#475569]">Esperado \ Predicho</th>
                  {intentKeys.map((k, idx) => (
                    <th key={k} className="p-1.5 text-center text-[#475569]" title={k}>
                      I{idx + 1}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E2E8F0]">
                {intentKeys.map((exp, rIdx) => (
                  <tr key={exp}>
                    <td className="p-1.5 text-[#0F172A]">
                      I{rIdx + 1} · {exp}
                    </td>
                    {intentKeys.map((act) => {
                      const count = benchmark.confusion_matrix[exp]?.[act] ?? 0;
                      const isDiag = exp === act;
                      return (
                        <td
                          key={act}
                          className={`p-1.5 text-center ${
                            count > 0 && isDiag
                              ? "bg-[#ECFDF5] font-semibold text-[#15803D]"
                              : count > 0 && !isDiag
                                ? "bg-[#FEF2F2] font-semibold text-[#B91C1C]"
                                : "text-[#CBD5E1]"
                          }`}
                        >
                          {count}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Filterable Golden Dataset Table */}
      <section className="min-w-0 rounded-xl border border-[#E2E8F0] bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-[#0F172A]">
            Casos del Golden Dataset
          </h3>
          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setSelectedCategory("all")}
              className={`min-h-[32px] cursor-pointer rounded-md border px-2.5 text-xs font-medium ${
                selectedCategory === "all"
                  ? "border-[#1D4ED8] bg-[#EFF6FF] text-[#1D4ED8]"
                  : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569] hover:text-[#0F172A]"
              }`}
            >
              Todos ({benchmark.total_cases})
            </button>
            {Object.entries(benchmark.category_breakdown).map(([cat, stats]) => (
              <button
                key={cat}
                type="button"
                onClick={() => setSelectedCategory(cat)}
                className={`min-h-[32px] cursor-pointer rounded-md border px-2.5 text-xs font-medium ${
                  selectedCategory === cat
                    ? "border-[#1D4ED8] bg-[#EFF6FF] text-[#1D4ED8]"
                    : "border-[#E2E8F0] bg-[#F8FAFC] text-[#475569] hover:text-[#0F172A]"
                }`}
              >
                {CATEGORY_LABELS[cat] ?? cat} ({stats.passed}/{stats.total})
              </button>
            ))}
          </div>
        </div>

        <div className="mt-3 divide-y divide-[#E2E8F0] border-t border-[#E2E8F0]">
          {filteredCases.map((item) => {
            const expanded = expandedCaseId === item.case_id;
            return (
              <div key={item.case_id} className="py-2">
                <button
                  type="button"
                  onClick={() =>
                    setExpandedCaseId(expanded ? null : item.case_id)
                  }
                  className="flex w-full cursor-pointer items-center gap-2.5 rounded-md px-1.5 py-1 text-left hover:bg-[#F8FAFC]"
                >
                  {expanded ? (
                    <ChevronDown className="h-4 w-4 shrink-0 text-[#64748B]" aria-hidden="true" />
                  ) : (
                    <ChevronRight className="h-4 w-4 shrink-0 text-[#64748B]" aria-hidden="true" />
                  )}
                  {item.passed ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                  ) : (
                    <XCircle className="h-4 w-4 shrink-0 text-[#B91C1C]" aria-hidden="true" />
                  )}
                  <span className="w-16 shrink-0 font-mono text-xs font-semibold text-[#0F172A]">
                    {item.case_id}
                  </span>
                  <span className="flex-1 truncate text-xs text-[#0F172A]">
                    {item.description}
                  </span>
                  <span className="hidden font-mono text-[11px] text-[#475569] md:inline">
                    {item.actual_intent}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-[#64748B]">
                    {item.latency_ms.toFixed(2)} ms
                  </span>
                </button>

                {expanded && (
                  <div className="mt-2 ml-6 space-y-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
                    <div>
                      <span className="font-medium text-[#475569]">Entrada: </span>
                      <span className="font-mono text-[#0F172A]">{item.input_message}</span>
                    </div>
                    <div className="flex flex-wrap gap-3 font-mono text-[11px]">
                      <span>Esperado: {item.expected_intent}</span>
                      <span>Obtenido: {item.actual_intent}</span>
                      <span>Ruta: {item.execution_path}</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {Object.entries(item.checks).map(([chk, ok]) => (
                        <span
                          key={chk}
                          className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                            ok
                              ? "border-[#BBF7D0] bg-[#ECFDF5] text-[#15803D]"
                              : "border-[#FECACA] bg-[#FEF2F2] text-[#B91C1C]"
                          }`}
                        >
                          {ok ? "PASS" : "FAIL"} · {chk}
                        </span>
                      ))}
                    </div>
                    <div className="rounded border border-[#E2E8F0] bg-white p-2 text-xs text-[#334155]">
                      {item.reply_preview}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </section>
    </main>
  );
}
