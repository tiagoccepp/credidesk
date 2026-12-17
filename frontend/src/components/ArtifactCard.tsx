import {
  AlertTriangle,
  BadgeCheck,
  Calculator,
  CreditCard,
  Headphones,
  ShieldAlert,
} from "lucide-react";
import type { ChatResponse } from "../types/api";

interface ArtifactCardProps {
  response: ChatResponse;
}

function fmtUYU(val: unknown): string {
  const n = Number(val);
  if (!Number.isFinite(n)) return String(val ?? "-");
  return `$U ${Math.round(n).toLocaleString("es-UY")}`;
}

export function ArtifactCard({ response }: ArtifactCardProps) {
  const art = response.structured_artifact;

  if (response.execution_path === "security_blocked") {
    const cats = response.security.direct_injection_categories;
    return (
      <div className="mt-2.5 rounded-lg border border-[#FECACA] bg-[#FEF2F2]/80 px-3 py-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#991B1B]">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Firewall determinístico activado
          </span>
          <span className="font-mono text-[11px] font-medium text-[#991B1B]">
            $0.0000 · Sin IA
          </span>
        </div>
        {cats.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {cats.map((c) => (
              <span
                key={c}
                className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#B91C1C] ring-1 ring-[#FECACA]"
              >
                {c}
              </span>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (!art) return null;

  // 1. Cash advance deterministic quote
  if (art.quote && typeof art.quote === "object") {
    const q = art.quote as Record<string, unknown>;
    const leadId = typeof art.lead_id === "string" ? art.lead_id : null;
    return (
      <div className="mt-2.5 rounded-lg border border-[#BBF7D0] bg-[#F0FDF4]/70 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#065F46]">
            <Calculator className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Cotización exacta en código (Decimal)
          </span>
          {leadId && (
            <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#065F46] ring-1 ring-[#BBF7D0]">
              {leadId}
            </span>
          )}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-2 border-t border-[#BBF7D0]/70 pt-2">
          <div>
            <div className="text-[10px] text-[#475569]">Cuota mensual</div>
            <div className="font-display text-sm font-bold text-[#0B1220]">
              {fmtUYU(q.monthly_installment_uyu)}
            </div>
          </div>
          <div>
            <div className="text-[10px] text-[#475569]">Capital y plazo</div>
            <div className="font-mono text-xs font-semibold text-[#0B1220]">
              {fmtUYU(q.amount_uyu)} · {String(q.installments ?? "-")}x
            </div>
          </div>
          <div>
            <div className="text-[10px] text-[#475569]">Total estimado</div>
            <div className="font-mono text-xs font-semibold text-[#0B1220]">
              {fmtUYU(q.total_payable_uyu)}
            </div>
          </div>
        </div>
      </div>
    );
  }

  // 2. Authorized account read (balance / statement / transactions)
  if (response.execution_path === "authorized_db_read") {
    const hasBalance = art.available_credit_uyu !== undefined;
    const hasStatement = art.total_statement_uyu !== undefined;
    const txs = Array.isArray(art.transactions)
      ? (art.transactions as Array<Record<string, unknown>>)
      : null;

    return (
      <div className="mt-2.5 rounded-lg border border-[#BBF7D0] bg-[#F0FDF4]/60 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#065F46]">
            <BadgeCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Lectura autorizada por OTP
          </span>
          {art.card_last4 ? (
            <span className="inline-flex items-center gap-1 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#0B1220] ring-1 ring-[#BBF7D0]">
              <CreditCard className="h-3 w-3 text-[#047857]" aria-hidden="true" />
              *{String(art.card_last4)}
            </span>
          ) : null}
        </div>

        {hasBalance && (
          <div className="mt-2 grid grid-cols-3 gap-2 border-t border-[#BBF7D0]/70 pt-2">
            <div>
              <div className="text-[10px] text-[#475569]">Disponible</div>
              <div className="font-display text-sm font-bold text-[#047857]">
                {fmtUYU(art.available_credit_uyu)}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-[#475569]">Límite total</div>
              <div className="font-mono text-xs font-semibold text-[#0B1220]">
                {fmtUYU(art.credit_limit_uyu)}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-[#475569]">Saldo actual</div>
              <div className="font-mono text-xs font-semibold text-[#0B1220]">
                {fmtUYU(art.current_balance_uyu)}
              </div>
            </div>
          </div>
        )}

        {hasStatement && (
          <div className="mt-2 grid grid-cols-3 gap-2 border-t border-[#BBF7D0]/70 pt-2">
            <div>
              <div className="text-[10px] text-[#475569]">Vencimiento</div>
              <div className="font-mono text-xs font-semibold text-[#0B1220]">
                {String(art.statement_due_date ?? "-")}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-[#475569]">Pago mínimo</div>
              <div className="font-mono text-xs font-semibold text-[#0B1220]">
                {fmtUYU(art.minimum_payment_uyu)}
              </div>
            </div>
            <div>
              <div className="text-[10px] text-[#475569]">Total cierre</div>
              <div className="font-display text-sm font-bold text-[#0B1220]">
                {fmtUYU(art.total_statement_uyu)}
              </div>
            </div>
          </div>
        )}

        {txs && txs.length > 0 && (
          <div className="mt-2 space-y-1 border-t border-[#BBF7D0]/70 pt-2">
            {txs.slice(0, 3).map((tx, idx) => (
              <div
                key={String(tx.tx_id ?? idx)}
                className="flex items-center justify-between gap-2 text-xs"
              >
                <span className="truncate text-[#0B1220]">
                  {String(tx.merchant ?? "Comercio")}
                </span>
                <span className="shrink-0 font-mono font-medium text-[#0B1220]">
                  {fmtUYU(tx.amount_uyu)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  // 3. P1 emergency / dispute ticket
  if (
    typeof art.ticket_id === "string" &&
    (art.severity === "P1" || response.execution_path === "deterministic_fast_path")
  ) {
    return (
      <div className="mt-2.5 rounded-lg border border-[#FECACA] bg-[#FEF2F2]/80 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#991B1B]">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Ticket prioritario {String(art.severity ?? "P1")}
          </span>
          <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#991B1B] ring-1 ring-[#FECACA]">
            {art.ticket_id}
          </span>
        </div>
        <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-[#7F1D1D]">
          {art.queue ? <span>Cola: {String(art.queue)}</span> : null}
          {art.sla_hours ? <span>SLA: {String(art.sla_hours)}h</span> : null}
          {art.status ? <span>Estado: {String(art.status)}</span> : null}
        </div>
      </div>
    );
  }

  // 4. Human handoff ticket (P2 / P3)
  if (typeof art.ticket_id === "string" && response.execution_path === "human_escalation") {
    return (
      <div className="mt-2.5 rounded-lg border border-[#FDE68A] bg-[#FFFBEB]/90 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#92400E]">
            <Headphones className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Derivado a operador humano ({String(art.severity ?? "P2")})
          </span>
          <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#92400E] ring-1 ring-[#FDE68A]">
            {art.ticket_id}
          </span>
        </div>
        {art.queue ? (
          <div className="mt-1 font-mono text-[11px] text-[#78350F]">
            Cola asignada: {String(art.queue)}
          </div>
        ) : null}
      </div>
    );
  }

  // 5. Card application lead
  if (typeof art.lead_id === "string") {
    const eligible = art.eligible === true;
    return (
      <div
        className={`mt-2.5 rounded-lg border p-3 ${
          eligible
            ? "border-[#BBF7D0] bg-[#F0FDF4]/70"
            : "border-[#E2E8F0] bg-[#F8FAFC]"
        }`}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={`inline-flex items-center gap-1.5 text-xs font-semibold ${
              eligible ? "text-[#065F46]" : "text-[#334155]"
            }`}
          >
            <CreditCard className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            {eligible ? "Precalificación aprobada" : "Solicitud registrada para revisión"}
          </span>
          <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] font-medium text-[#0B1220] ring-1 ring-[#CBD5E1]">
            {art.lead_id}
          </span>
        </div>
      </div>
    );
  }

  return null;
}
