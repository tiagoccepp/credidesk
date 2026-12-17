import { useEffect, useRef, useState } from "react";
import {
  Activity,
  Code2,
  FlaskConical,
  History,
  MessageSquarePlus,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import type { HealthPayload, QuotaTrace } from "../types/api";

export interface ConversationSummary {
  id: string;
  title: string;
  turnCount: number;
  updatedAt: number;
}

interface TopBarProps {
  activeTab: "live" | "evals";
  onTabChange: (tab: "live" | "evals") => void;
  health: HealthPayload | null;
  latestQuota: QuotaTrace | null;
  evalTotal: number | null;
  conversations: ConversationSummary[];
  activeConversationId: string;
  onNewConversation: () => void;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  busy: boolean;
}

export function TopBar({
  activeTab,
  onTabChange,
  health,
  latestQuota,
  evalTotal,
  conversations,
  activeConversationId,
  onNewConversation,
  onSelectConversation,
  onDeleteConversation,
  busy,
}: TopBarProps) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const ipUsed = latestQuota?.ip_requests_10m ?? health?.quota.ip_requests_10m ?? 0;
  const ipLimit = latestQuota?.ip_limit_10m ?? health?.quota.ip_limit_10m ?? 12;
  const usdSpent = latestQuota?.daily_usd_spent ?? health?.quota.daily_usd_spent ?? 0;
  const usdLimit = latestQuota?.daily_usd_limit ?? health?.quota.daily_usd_limit ?? 0.5;

  useEffect(() => {
    const onOutsideClick = (ev: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(ev.target as Node)) {
        setHistoryOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutsideClick);
    return () => document.removeEventListener("mousedown", onOutsideClick);
  }, []);

  const nonEmptyCount = conversations.filter((c) => c.turnCount > 0).length;

  return (
    <header className="sticky top-0 z-30 border-b border-[#E2E8F0] bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#0B1220] text-white shadow-xs">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="font-display text-base font-bold text-[#0B1220]">
              CrediDesk
            </h1>
            <p className="hidden text-xs text-[#475569] sm:block">
              Operaciones y ventas de tarjetas
            </p>
          </div>
        </div>

        <nav
          aria-label="Vistas principales"
          className="flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-1"
        >
          <button
            type="button"
            onClick={() => onTabChange("live")}
            className={`inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-md px-3 text-sm font-medium transition-colors ${
              activeTab === "live"
                ? "bg-white text-[#0F172A] shadow-xs ring-1 ring-[#CBD5E1]"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <Activity className="h-4 w-4" aria-hidden="true" />
            <span>Operación en vivo</span>
          </button>
          <button
            type="button"
            onClick={() => onTabChange("evals")}
            className={`inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-md px-3 text-sm font-medium transition-colors ${
              activeTab === "evals"
                ? "bg-white text-[#0F172A] shadow-xs ring-1 ring-[#CBD5E1]"
                : "text-[#475569] hover:text-[#0F172A]"
            }`}
          >
            <FlaskConical className="h-4 w-4" aria-hidden="true" />
            <span>
              Evaluación{evalTotal ? ` (${evalTotal})` : ""}
            </span>
          </button>
        </nav>

        <div className="hidden items-center gap-2 lg:flex">
          <div
            className="flex items-center gap-2 rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 font-mono text-xs text-[#334155]"
            title="Límite por IP y tope diario de consumo"
          >
            <span>
              IP {ipUsed}/{ipLimit}
            </span>
            <span className="text-[#CBD5E1]">|</span>
            <span>
              ${usdSpent.toFixed(3)} / ${usdLimit.toFixed(2)}
            </span>
          </div>

          <a
            href="https://github.com/tiagoccepp/credidesk"
            target="_blank"
            rel="noreferrer"
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-white px-2.5 text-xs font-medium text-[#334155] transition-colors hover:border-[#0B1220] hover:text-[#0B1220]"
            title="Ver código fuente y especificaciones en GitHub"
          >
            <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Código</span>
          </a>

          <div ref={menuRef} className="relative">
            <button
              type="button"
              onClick={() => setHistoryOpen((prev) => !prev)}
              className="inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-md border border-[#CBD5E1] bg-white px-2.5 text-xs font-medium text-[#334155] transition-colors hover:bg-[#F1F5F9]"
              aria-expanded={historyOpen}
              title="Cambiar entre conversaciones guardadas"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Hilos{nonEmptyCount > 0 ? ` (${nonEmptyCount})` : ""}</span>
            </button>

            {historyOpen && (
              <div className="cd-menu-enter absolute right-0 mt-1.5 w-72 rounded-xl border border-[#CBD5E1] bg-white p-1.5 shadow-[0_12px_32px_-12px_rgba(10,16,29,0.22)]">
                <div className="flex items-center justify-between border-b border-[#E2E8F0] px-2.5 py-1.5">
                  <span className="text-[11px] font-semibold text-[#0F172A]">
                    Conversaciones en memoria
                  </span>
                  <span className="font-mono text-[10px] text-[#64748B]">
                    Dual-TTL
                  </span>
                </div>
                <div className="mt-1 max-h-64 space-y-0.5 overflow-y-auto">
                  {conversations.map((conv) => {
                    const isActive = conv.id === activeConversationId;
                    return (
                      <div
                        key={conv.id}
                        className={`flex items-center justify-between gap-1 rounded-lg px-2 py-1.5 text-xs transition-colors ${
                          isActive
                            ? "bg-[#EFF6FF] text-[#1D4ED8]"
                            : "text-[#334155] hover:bg-[#F8FAFC]"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => {
                            onSelectConversation(conv.id);
                            setHistoryOpen(false);
                          }}
                          className="min-w-0 flex-1 cursor-pointer text-left"
                        >
                          <div className="truncate font-medium">
                            {conv.title}
                          </div>
                          <div className="font-mono text-[10px] text-[#64748B]">
                            {conv.turnCount} mensajes
                          </div>
                        </button>
                        {conversations.length > 1 && (
                          <button
                            type="button"
                            onClick={() => onDeleteConversation(conv.id)}
                            className="cursor-pointer rounded p-1 text-[#64748B] hover:bg-white hover:text-[#B91C1C]"
                            title="Eliminar conversación"
                            aria-label="Eliminar conversación"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onNewConversation}
            disabled={busy}
            className="inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-md bg-[#0A101D] px-3 text-xs font-medium text-white shadow-xs transition-[background-color,transform] duration-150 hover:bg-[#1E293B] active:translate-y-px disabled:opacity-50"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Nueva conversación</span>
          </button>
        </div>
      </div>
    </header>
  );
}
