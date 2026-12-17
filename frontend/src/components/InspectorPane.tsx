import { useState } from "react";
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Database,
  FileSearch,
  Layers,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import type { ChatResponse } from "../types/api";

interface InspectorPaneProps {
  response: ChatResponse | null;
}

function formatDurationSeconds(sec: number): string {
  if (sec <= 0) return "0s";
  const mins = Math.floor(sec / 60);
  const rem = sec % 60;
  if (mins >= 60) {
    const hrs = Math.floor(mins / 60);
    return `${hrs}h ${mins % 60}m`;
  }
  return mins > 0 ? `${mins}m ${rem}s` : `${rem}s`;
}

const ARCHITECTURE_GROUPS = [
  {
    group: "Perímetro de seguridad",
    accent: "text-[#B91C1C] bg-[#FEF2F2] border-[#FECACA]",
    items: [
      [
        "Enmascaramiento PII",
        "C.I., PAN (Luhn), CVV, email y teléfono redactados antes de IA o logs.",
      ],
      [
        "Control de cuota y firewall",
        "Ventana por IP (10m/24h), tope diario USD y reglas anti prompt injection.",
      ],
      [
        "Detector de enojo",
        "Escala a supervisor P2 ante bronca explícita, BCU o 2 fallos seguidos.",
      ],
    ],
  },
  {
    group: "Memoria y ruteo híbrido",
    accent: "text-[#1D4ED8] bg-[#EFF6FF] border-[#BFDBFE]",
    items: [
      [
        "Memoria Dual-TTL y checkpoint",
        "30m inactivo, 120m tarea activa, 10m auth estricta, resumen progresivo y firma HMAC.",
      ],
      [
        "Router de 11 rutas",
        "Reglas determinísticas en < 5 ms; modelo estructurado solo para mensajes ambiguos.",
      ],
    ],
  },
  {
    group: "Ejecución y verificación",
    accent: "text-[#047857] bg-[#ECFDF5] border-[#BBF7D0]",
    items: [
      [
        "Auth OTP, Decimal y HITL",
        "Lecturas acotadas al cliente autenticado; cuotas exactas en código; confirmación humana en bloqueos.",
      ],
      [
        "RAG híbrido y verificador",
        "BM25 + TF-IDF (RRF) con sanitizer; verifica citas [DOC-...] y escala si no hay respaldo.",
      ],
    ],
  },
] as const;

export function InspectorPane({ response }: InspectorPaneProps) {
  const [copied, setCopied] = useState(false);

  const copyJson = async () => {
    if (!response?.structured_artifact) return;
    await navigator.clipboard.writeText(
      JSON.stringify(response.structured_artifact, null, 2),
    );
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  if (!response) {
    return (
      <aside className="cd-scroll flex min-h-0 flex-1 flex-col overflow-y-auto bg-[#F4F6F9] p-4">
        <div className="cd-enter rounded-xl border border-[#DDE3EC] bg-white p-4 shadow-[0_1px_2px_rgba(10,16,29,0.04)]">
          <div className="flex items-center justify-between gap-2">
            <h2 className="font-display text-sm font-bold text-[#0B1220]">
              Radiografía del pipeline en vivo
            </h2>
            <span className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-[#F6F8FB] px-2 py-0.5 font-mono text-[10px] text-[#475569]">
              <Layers className="h-3 w-3" aria-hidden="true" />9 etapas
            </span>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-[#475569]">
            Elegí un escenario a la izquierda para inspeccionar cada capa: tiempo
            por etapa, consumo real, memoria firmada, JSON validado y fuentes RAG.
          </p>

          <div className="mt-4 space-y-3">
            {ARCHITECTURE_GROUPS.map((section) => (
              <div
                key={section.group}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3"
              >
                <span
                  className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${section.accent}`}
                >
                  {section.group}
                </span>
                <div className="mt-2 space-y-2">
                  {section.items.map(([title, desc]) => (
                    <div key={title}>
                      <div className="text-xs font-semibold text-[#0B1220]">
                        {title}
                      </div>
                      <div className="text-xs leading-snug text-[#475569]">
                        {desc}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </aside>
    );
  }

  const tokenPct = Math.min(
    100,
    Math.round(
      (response.memory.context_tokens_used / response.memory.context_token_budget) *
        100,
    ),
  );
  const maxStageMs = Math.max(
    0.1,
    ...response.stages.map((s) => s.duration_ms),
  );
  const pinnedEntries = Object.entries(response.memory.pinned_slots);
  const summaryTokens = response.memory.rolling_summary_tokens ?? 0;

  return (
    <aside
      key={`${response.router.intent}-${response.total_latency_ms}`}
      className="cd-scroll cd-enter flex min-h-0 flex-1 flex-col space-y-3 overflow-y-auto bg-[#F4F6F9] p-4"
    >
      {/* Summary KPI Grid */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="text-[11px] text-[#475569]">Intent clasificado</div>
          <div className="mt-0.5 truncate font-mono text-xs font-semibold text-[#0B1220]">
            {response.router.intent}
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            conf {(response.router.confidence * 100).toFixed(0)}% · {response.router.source}
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="text-[11px] text-[#475569]">Latencia total</div>
          <div className="mt-0.5 font-display text-sm font-bold text-[#0B1220]">
            {response.total_latency_ms.toFixed(1)} ms
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            {response.stages.length} etapas trazadas
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="text-[11px] text-[#475569]">Consulta a IA</div>
          <div
            className={`mt-0.5 font-display text-sm font-bold ${
              response.quota.llm_called ? "text-[#1D4ED8]" : "text-[#047857]"
            }`}
          >
            {response.quota.llm_called ? "Sí" : "No ($0)"}
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            ${response.quota.estimated_cost_usd.toFixed(5)} USD
          </div>
        </div>
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-2.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="text-[11px] text-[#475569]">Estado FSM</div>
          <div className="mt-0.5 truncate font-mono text-xs font-semibold text-[#0B1220]">
            {response.memory.fsm_state}
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            Auth {response.memory.auth_verified ? "Verificada" : "No verificada"}
          </div>
        </div>
      </div>

      {/* Stage Execution Timeline */}
      <section className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
        <div className="flex items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0B1220]">
            <Terminal className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
            <span>Traza de etapas del pipeline</span>
          </h3>
          <span className="font-mono text-[11px] text-[#64748B]">
            {response.execution_path}
          </span>
        </div>
        <div className="mt-3 space-y-2 border-l-2 border-[#E2E8F0] pl-3">
          {response.stages.map((st, i) => {
            const pct = Math.max(4, Math.round((st.duration_ms / maxStageMs) * 100));
            const tone =
              st.status === "blocked"
                ? "bg-[#B91C1C]"
                : st.status === "auth_required" || st.status === "fallback"
                  ? "bg-[#D97706]"
                  : "bg-[#0369A1]";
            return (
              <div key={`${st.stage}-${i}`} className="relative text-xs">
                <span
                  className={`absolute -left-[17px] top-1.5 h-2 w-2 rounded-full ring-2 ring-white ${tone}`}
                  aria-hidden="true"
                />
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-medium text-[#0A101D]">
                    {st.stage}
                  </span>
                  <span className="truncate text-[11px] text-[#475569]">
                    {st.detail}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-[#334155]">
                    {st.duration_ms.toFixed(2)} ms
                  </span>
                </div>
                <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-[#EDF1F6]">
                  <div
                    className={`cd-bar-fill h-full rounded-full ${tone}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Security + Dual-TTL Memory */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <section className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0B1220]">
            {response.security.direct_injection_blocked ? (
              <ShieldAlert className="h-3.5 w-3.5 text-[#B91C1C]" aria-hidden="true" />
            ) : (
              <ShieldCheck className="h-3.5 w-3.5 text-[#047857]" aria-hidden="true" />
            )}
            <span>Guardrails y Seguridad</span>
          </h3>
          <dl className="mt-2.5 space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Inyección directa</dt>
              <dd
                className={`font-mono font-medium ${
                  response.security.direct_injection_blocked
                    ? "text-[#B91C1C]"
                    : "text-[#047857]"
                }`}
              >
                {response.security.direct_injection_blocked
                  ? `Bloqueada (${response.security.direct_injection_categories.join(", ")})`
                  : "Limpio"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Inyección indirecta (RAG)</dt>
              <dd
                className={`font-mono font-medium ${
                  response.security.indirect_injection_neutralized
                    ? "text-[#B45309]"
                    : "text-[#047857]"
                }`}
              >
                {response.security.indirect_injection_neutralized
                  ? "Neutralizada"
                  : "Sin anomalías"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Enojo / inconformidad</dt>
              <dd
                className={`font-mono font-medium ${
                  response.security.frustration_level === "high"
                    ? "text-[#B91C1C]"
                    : response.security.frustration_level === "moderate"
                      ? "text-[#B45309]"
                      : "text-[#047857]"
                }`}
              >
                {response.security.frustration_level === "high"
                  ? "Alto (derivado)"
                  : response.security.frustration_level === "moderate"
                    ? `Moderado (${response.security.frustration_strikes}/2)`
                    : "Bajo"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Verificador de citas</dt>
              <dd className="font-mono font-medium text-[#047857]">
                {response.security.citation_check_passed ? "Verificado" : "Fallback aplicado"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">PII redactado</dt>
              <dd className="font-mono text-[#0B1220]">
                {response.security.pii_detected.length > 0
                  ? response.security.pii_detected.join(", ")
                  : "Ninguno"}
              </dd>
            </div>
          </dl>
          <div className="mt-2.5 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2 font-mono text-[11px] text-[#334155]">
            <div className="text-[10px] text-[#64748B]">Entrada redactada</div>
            <div className="mt-0.5 break-words">{response.security.masked_input}</div>
          </div>
        </section>

        <section className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0B1220]">
            <Clock className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
            <span>Memoria Dual-TTL y Contexto</span>
          </h3>
          <dl className="mt-2.5 space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Política TTL sesión</dt>
              <dd className="font-mono font-medium text-[#0B1220]">
                {response.memory.session_ttl_policy} (
                {formatDurationSeconds(response.memory.session_ttl_remaining_s)})
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">TTL Autorización (10m)</dt>
              <dd className="inline-flex items-center gap-1 font-mono font-medium text-[#0B1220]">
                <Lock className="h-3 w-3 text-[#64748B]" aria-hidden="true" />
                {response.memory.auth_verified
                  ? formatDurationSeconds(response.memory.auth_ttl_remaining_s)
                  : "Inactiva"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Ventana de turnos</dt>
              <dd className="font-mono text-[#0B1220]">
                {response.memory.turns_in_window} activos · {response.memory.turns_dropped} compactados
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Resumen progresivo</dt>
              <dd className="font-mono text-[#0B1220]">
                {summaryTokens > 0 ? `${summaryTokens} tok` : "No requerido"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Continuidad</dt>
              <dd className="font-mono text-[#0B1220]">
                {response.memory.checkpoint_hydrated
                  ? "Restaurada (HMAC)"
                  : response.session_checkpoint
                    ? "Firmada (HMAC)"
                    : "Local"}
              </dd>
            </div>
          </dl>
          <div className="mt-2.5">
            <div className="flex justify-between font-mono text-[11px] text-[#475569]">
              <span>Presupuesto de contexto</span>
              <span>
                {response.memory.context_tokens_used} / {response.memory.context_token_budget} tok
              </span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[#EDF1F6]">
              <div
                className="cd-bar-fill h-full rounded-full bg-[#0A101D]"
                style={{ width: `${tokenPct}%` }}
              />
            </div>
          </div>
          {pinnedEntries.length > 0 && (
            <div className="mt-2.5 flex flex-wrap gap-1.5">
              {pinnedEntries.map(([k, v]) => (
                <span
                  key={k}
                  className="rounded border border-[#E2E8F0] bg-[#F8FAFC] px-1.5 py-0.5 font-mono text-[10px] text-[#334155]"
                >
                  {k}: <strong className="text-[#0B1220]">{String(v)}</strong>
                </span>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Structured Output Artifact */}
      {response.structured_artifact && (
        <section className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0B1220]">
              <Database className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
              <span>Artefacto estructurado (JSON validado)</span>
            </h3>
            <button
              type="button"
              onClick={copyJson}
              className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-1 font-mono text-[11px] text-[#334155] hover:bg-[#F1F5F9]"
            >
              {copied ? (
                <>
                  <Check className="h-3 w-3 text-[#047857]" aria-hidden="true" />
                  <span>Copiado</span>
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  <span>Copiar JSON</span>
                </>
              )}
            </button>
          </div>
          <pre className="mt-2 max-h-56 overflow-auto rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 font-mono text-[11px] leading-relaxed text-[#0B1220]">
            {JSON.stringify(response.structured_artifact, null, 2)}
          </pre>
        </section>
      )}

      {/* Hybrid RAG Chunks */}
      {response.retrieved_chunks.length > 0 && (
        <section className="rounded-xl border border-[#E2E8F0] bg-white p-3.5 shadow-[0_1px_2px_rgba(15,23,42,0.04)]">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0B1220]">
            <FileSearch className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
            <span>Fuentes recuperadas (RAG Híbrido BM25 + Vector)</span>
          </h3>
          <div className="mt-2.5 space-y-2">
            {response.retrieved_chunks.map((chunk) => (
              <div
                key={chunk.doc_id}
                className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span className="rounded border border-[#BFDBFE] bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#1D4ED8]">
                      {chunk.doc_id}
                    </span>
                    <span className="text-xs font-medium text-[#0B1220]">
                      {chunk.title}
                    </span>
                  </div>
                  <span className="font-mono text-[10px] text-[#475569]">
                    BM25 {chunk.bm25_score.toFixed(2)} · Vec {chunk.vector_score.toFixed(2)} · RRF{" "}
                    {chunk.rrf_score.toFixed(4)}
                  </span>
                </div>
                {chunk.sanitized ? (
                  <div className="mt-1.5 inline-flex items-center gap-1 rounded border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 font-mono text-[10px] text-[#B45309]">
                    <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                    Directiva oculta removida: {chunk.neutralized_patterns.join(", ")}
                  </div>
                ) : (
                  <div className="mt-1.5 inline-flex items-center gap-1 font-mono text-[10px] text-[#047857]">
                    <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                    Sanitizer OK
                  </div>
                )}
                <p className="mt-1.5 text-xs leading-relaxed text-[#334155]">
                  {chunk.snippet}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}
    </aside>
  );
}
