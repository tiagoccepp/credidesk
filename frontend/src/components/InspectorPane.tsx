import { useState } from "react";
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Database,
  FileSearch,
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
    const layers = [
      ["1. Enmascaramiento PII", "C.I. uruguaya, PAN (Luhn), CVV, email y teléfono redactados antes de IA/logs."],
      ["2. Control de cuota y costos", "Límite por IP (10m/24h) + tope diario USD en SQLite + respaldo sin costo."],
      ["3. Firewall Directo", "Normalización Unicode, zero-width, Base64 y reglas anti role-override / SQL."],
      ["4. Detector de Enojo", "Detecta bronca, amenazas al BCU o 2 fallos seguidos y deriva a supervisor P2."],
      ["5. Memoria Dual-TTL", "30m inactivo · 120m tarea activa · 10m auth estricta · 24h tope · 1200 tok."],
      ["6. Router híbrido", "Reglas rápidas (<5ms), clasificación en Groq con rotación de modelos y rechazo directo en código."],
      ["7. Auth OTP + HITL", "customer_id derivado solo del servidor; bloqueos exigen confirmación humana."],
      ["8. RAG Híbrido + Auto-Handoff", "FTS5 BM25 + TF-IDF RRF + sanitizer; si no hay fuente verificada escala a humano."],
      ["9. Verificador de Citas", "Bloquea citas fabricadas [DOC-...] y fugas de PII antes de responder."],
    ];
    return (
      <aside className="flex min-h-0 flex-1 flex-col overflow-y-auto bg-[#F8FAFC] p-4">
        <div className="rounded-xl border border-[#E2E8F0] bg-white p-4">
          <h2 className="text-sm font-semibold text-[#0F172A]">
            Radiografía de ejecución en tiempo real
          </h2>
          <p className="mt-1 text-xs leading-relaxed text-[#475569]">
            Enviá un mensaje o tocá un escenario rápido para inspeccionar trazas
            por etapa, clasificación, memoria Dual-TTL, JSON generado y chunks RAG.
          </p>
          <div className="mt-4 divide-y divide-[#E2E8F0] border-t border-[#E2E8F0]">
            {layers.map(([title, desc]) => (
              <div key={title} className="py-2.5">
                <div className="font-mono text-xs font-medium text-[#0F172A]">
                  {title}
                </div>
                <div className="mt-0.5 text-xs text-[#475569]">{desc}</div>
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

  return (
    <aside className="flex min-h-0 flex-1 flex-col space-y-3 overflow-y-auto bg-[#F8FAFC] p-4">
      {/* Summary KPI Grid */}
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <div className="rounded-lg border border-[#E2E8F0] bg-white p-2.5">
          <div className="text-[11px] text-[#475569]">Intent clasificado</div>
          <div className="mt-0.5 truncate font-mono text-xs font-semibold text-[#0F172A]">
            {response.router.intent}
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            conf {(response.router.confidence * 100).toFixed(0)}% · {response.router.source}
          </div>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-white p-2.5">
          <div className="text-[11px] text-[#475569]">Latencia total</div>
          <div className="mt-0.5 font-mono text-sm font-semibold text-[#0F172A]">
            {response.total_latency_ms.toFixed(2)} ms
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            {response.stages.length} etapas trazadas
          </div>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-white p-2.5">
          <div className="text-[11px] text-[#475569]">Consulta a IA</div>
          <div className="mt-0.5 font-mono text-sm font-semibold text-[#0F172A]">
            {response.quota.llm_called ? "Sí" : "No ($0)"}
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            ${response.quota.estimated_cost_usd.toFixed(5)} USD
          </div>
        </div>
        <div className="rounded-lg border border-[#E2E8F0] bg-white p-2.5">
          <div className="text-[11px] text-[#475569]">Estado FSM</div>
          <div className="mt-0.5 font-mono text-xs font-semibold text-[#0F172A]">
            {response.memory.fsm_state}
          </div>
          <div className="mt-0.5 font-mono text-[10px] text-[#64748B]">
            Auth {response.memory.auth_verified ? "Verificada" : "No verificada"}
          </div>
        </div>
      </div>

      {/* Stage Execution Trace */}
      <section className="rounded-lg border border-[#E2E8F0] bg-white p-3">
        <div className="flex items-center justify-between">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
            <Terminal className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
            <span>Traza de etapas del pipeline</span>
          </h3>
          <span className="font-mono text-[11px] text-[#64748B]">
            {response.execution_path}
          </span>
        </div>
        <div className="mt-2.5 space-y-1.5">
          {response.stages.map((st, i) => {
            const pct = Math.max(4, Math.round((st.duration_ms / maxStageMs) * 100));
            const tone =
              st.status === "blocked"
                ? "bg-[#B91C1C]"
                : st.status === "auth_required" || st.status === "fallback"
                  ? "bg-[#D97706]"
                  : "bg-[#1D4ED8]";
            return (
              <div key={`${st.stage}-${i}`} className="text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-medium text-[#0F172A]">
                    {st.stage}
                  </span>
                  <span className="truncate text-[11px] text-[#475569]">
                    {st.detail}
                  </span>
                  <span className="shrink-0 font-mono text-[11px] text-[#334155]">
                    {st.duration_ms.toFixed(2)} ms
                  </span>
                </div>
                <div className="mt-1 h-1 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
                  <div
                    className={`h-full rounded-full ${tone}`}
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
        <section className="rounded-lg border border-[#E2E8F0] bg-white p-3">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
            {response.security.direct_injection_blocked ? (
              <ShieldAlert className="h-3.5 w-3.5 text-[#B91C1C]" aria-hidden="true" />
            ) : (
              <ShieldCheck className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
            )}
            <span>Guardrails y Seguridad</span>
          </h3>
          <dl className="mt-2 space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Inyección directa</dt>
              <dd
                className={`font-mono font-medium ${
                  response.security.direct_injection_blocked
                    ? "text-[#B91C1C]"
                    : "text-[#15803D]"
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
                    : "text-[#15803D]"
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
                      : "text-[#15803D]"
                }`}
              >
                {response.security.frustration_level === "high"
                  ? "Alto -> Derivado a humano"
                  : response.security.frustration_level === "moderate"
                    ? `Moderado (strike ${response.security.frustration_strikes}/2)`
                    : "Bajo"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Verificador de citas</dt>
              <dd className="font-mono font-medium text-[#15803D]">
                {response.security.citation_check_passed ? "Verificado" : "Fallback aplicado"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">PII redactado</dt>
              <dd className="font-mono text-[#0F172A]">
                {response.security.pii_detected.length > 0
                  ? response.security.pii_detected.join(", ")
                  : "Ninguno"}
              </dd>
            </div>
          </dl>
          <div className="mt-2 rounded border border-[#E2E8F0] bg-[#F8FAFC] p-2 font-mono text-[11px] text-[#334155]">
            <div className="text-[10px] text-[#64748B]">Entrada redactada:</div>
            <div className="mt-0.5 break-words">{response.security.masked_input}</div>
          </div>
        </section>

        <section className="rounded-lg border border-[#E2E8F0] bg-white p-3">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
            <Clock className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
            <span>Memoria Dual-TTL y Contexto</span>
          </h3>
          <dl className="mt-2 space-y-1.5 text-xs">
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Política TTL sesión</dt>
              <dd className="font-mono font-medium text-[#0F172A]">
                {response.memory.session_ttl_policy} (
                {formatDurationSeconds(response.memory.session_ttl_remaining_s)})
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">TTL Autorización (10m)</dt>
              <dd className="inline-flex items-center gap-1 font-mono font-medium text-[#0F172A]">
                <Lock className="h-3 w-3 text-[#64748B]" aria-hidden="true" />
                {response.memory.auth_verified
                  ? formatDurationSeconds(response.memory.auth_ttl_remaining_s)
                  : "Inactiva"}
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Ventana de turnos</dt>
              <dd className="font-mono text-[#0F172A]">
                {response.memory.turns_in_window} activos · {response.memory.turns_dropped} recortados
              </dd>
            </div>
            <div className="flex justify-between gap-2">
              <dt className="text-[#475569]">Continuidad de sesión</dt>
              <dd className="font-mono text-[#0F172A]">
                {response.memory.checkpoint_hydrated
                  ? "Restaurada (HMAC-SHA256)"
                  : response.session_checkpoint
                    ? "Firmada (HMAC-SHA256)"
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
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-[#F1F5F9]">
              <div
                className="h-full rounded-full bg-[#0F172A]"
                style={{ width: `${tokenPct}%` }}
              />
            </div>
          </div>
          {Object.keys(response.memory.pinned_slots).length > 0 && (
            <div className="mt-2 rounded border border-[#E2E8F0] bg-[#F8FAFC] p-2 font-mono text-[11px] text-[#334155]">
              Slots fijados: {JSON.stringify(response.memory.pinned_slots)}
            </div>
          )}
        </section>
      </div>

      {/* Structured Output Artifact */}
      {response.structured_artifact && (
        <section className="rounded-lg border border-[#E2E8F0] bg-white p-3">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
              <Database className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
              <span>Artefacto estructurado (JSON validado)</span>
            </h3>
            <button
              type="button"
              onClick={copyJson}
              className="inline-flex cursor-pointer items-center gap-1 rounded border border-[#CBD5E1] bg-[#F8FAFC] px-2 py-0.5 font-mono text-[11px] text-[#334155] hover:bg-[#F1F5F9]"
            >
              {copied ? (
                <>
                  <Check className="h-3 w-3 text-[#15803D]" aria-hidden="true" />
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
          <pre className="mt-2 max-h-56 overflow-auto rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-2.5 font-mono text-[11px] leading-relaxed text-[#0F172A]">
            {JSON.stringify(response.structured_artifact, null, 2)}
          </pre>
        </section>
      )}

      {/* Hybrid RAG Chunks */}
      {response.retrieved_chunks.length > 0 && (
        <section className="rounded-lg border border-[#E2E8F0] bg-white p-3">
          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
            <FileSearch className="h-3.5 w-3.5 text-[#475569]" aria-hidden="true" />
            <span>Fuentes recuperadas (RAG Híbrido BM25 + Vector · RRF)</span>
          </h3>
          <div className="mt-2 space-y-2">
            {response.retrieved_chunks.map((chunk) => (
              <div
                key={chunk.doc_id}
                className="rounded-md border border-[#E2E8F0] bg-[#F8FAFC] p-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <span className="rounded border border-[#BFDBFE] bg-[#EFF6FF] px-1.5 py-0.5 font-mono text-[11px] font-medium text-[#1D4ED8]">
                      {chunk.doc_id}
                    </span>
                    <span className="text-xs font-medium text-[#0F172A]">
                      {chunk.title}
                    </span>
                  </div>
                  <span className="font-mono text-[10px] text-[#475569]">
                    BM25 {chunk.bm25_score.toFixed(2)} · Vec {chunk.vector_score.toFixed(2)} · RRF{" "}
                    {chunk.rrf_score.toFixed(4)}
                  </span>
                </div>
                {chunk.sanitized && (
                  <div className="mt-1.5 inline-flex items-center gap-1 rounded border border-[#FDE68A] bg-[#FFFBEB] px-2 py-0.5 font-mono text-[10px] text-[#B45309]">
                    <ShieldAlert className="h-3 w-3" aria-hidden="true" />
                    Directiva oculta removida: {chunk.neutralized_patterns.join(", ")}
                  </div>
                )}
                {!chunk.sanitized && (
                  <div className="mt-1.5 inline-flex items-center gap-1 font-mono text-[10px] text-[#15803D]">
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
