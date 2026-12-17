import { useState } from "react";
import { ChevronDown, ChevronUp, ShieldAlert } from "lucide-react";
import type { IntentCatalogItem, QuickScenario } from "../types/api";

interface QuickScenariosProps {
  quickScenarios: QuickScenario[];
  intents: IntentCatalogItem[];
  simulateIndirect: boolean;
  onToggleIndirect: (value: boolean) => void;
  onSelectMessage: (message: string, forceIndirect?: boolean) => void;
  disabled: boolean;
}

export function QuickScenarios({
  quickScenarios,
  intents,
  simulateIndirect,
  onToggleIndirect,
  onSelectMessage,
  disabled,
}: QuickScenariosProps) {
  const [showAllIntents, setShowAllIntents] = useState(false);

  return (
    <section className="border-b border-[#E2E8F0] bg-[#F6F8FB] px-4 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-medium text-[#475569]">
          Escenarios rápidos
        </span>
        <div className="flex items-center gap-3">
          <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-[#334155]">
            <input
              type="checkbox"
              checked={simulateIndirect}
              onChange={(e) => onToggleIndirect(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-[#CBD5E1] accent-[#B91C1C]"
            />
            <ShieldAlert className="h-3.5 w-3.5 text-[#B91C1C]" aria-hidden="true" />
            <span>Simular RAG envenenado</span>
          </label>
          <button
            type="button"
            onClick={() => setShowAllIntents((prev) => !prev)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-[#CBD5E1] bg-white px-2.5 py-1 text-xs font-medium text-[#0F172A] transition-colors hover:bg-[#F1F5F9]"
          >
            <span>Ver {intents.length || 11} rutas</span>
            {showAllIntents ? (
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      <div className="no-scrollbar mt-2 flex flex-nowrap gap-1.5 overflow-x-auto pb-0.5 sm:flex-wrap sm:overflow-visible sm:pb-0">
        {quickScenarios.map((sc) => (
          <button
            key={sc.id}
            type="button"
            disabled={disabled}
            onClick={() => onSelectMessage(sc.message)}
            className="inline-flex min-h-[38px] shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1 text-xs font-medium text-[#0B1220] shadow-[0_1px_1px_rgba(15,23,42,0.03)] transition-colors hover:border-[#1D4ED8] hover:bg-[#EFF6FF] disabled:opacity-50"
          >
            <span className="rounded bg-[#F1F5F9] px-1.5 py-0.5 font-mono text-[10px] text-[#334155]">
              {sc.tag}
            </span>
            <span>{sc.label}</span>
          </button>
        ))}
      </div>

      {showAllIntents && (
        <div className="mt-3 grid grid-cols-1 gap-1.5 rounded-lg border border-[#E2E8F0] bg-white p-2.5 sm:grid-cols-2">
          {intents.map((item, idx) => (
            <button
              key={item.id}
              type="button"
              disabled={disabled}
              onClick={() => {
                setShowAllIntents(false);
                onSelectMessage(item.sample);
              }}
              className="flex cursor-pointer flex-col items-start rounded-md border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-2 text-left transition-colors hover:border-[#1D4ED8] hover:bg-[#EFF6FF] disabled:opacity-50"
            >
              <div className="flex w-full items-center justify-between gap-2">
                <span className="text-xs font-semibold text-[#0F172A]">
                  {idx + 1}. {item.label}
                </span>
                <span className="font-mono text-[10px] text-[#475569]">
                  {item.id}
                </span>
              </div>
              <span className="mt-0.5 text-[11px] text-[#475569]">
                {item.strategy}
              </span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
