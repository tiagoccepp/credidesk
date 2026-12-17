import { useEffect, useMemo, useRef, useState } from "react";
import { MessageSquarePlus } from "lucide-react";
import {
  fetchHealth,
  fetchIntents,
  fetchLatestEvals,
  resetSession,
  runEvalsLive,
  sendChatMessage,
} from "./api/client";
import { ChatPane, type ChatTurn } from "./components/ChatPane";
import { EvalDashboard } from "./components/EvalDashboard";
import { InspectorPane } from "./components/InspectorPane";
import { QuickScenarios } from "./components/QuickScenarios";
import { TopBar, type ConversationSummary } from "./components/TopBar";
import type {
  BenchmarkSummary,
  ChatResponse,
  HealthPayload,
  IntentsPayload,
} from "./types/api";

interface StoredConversation {
  id: string;
  sessionId: string;
  sessionCheckpoint: string | null;
  title: string;
  turns: ChatTurn[];
  updatedAt: number;
}

const STORAGE_KEY = "credidesk_conversations_v1";
const MAX_CONVERSATIONS = 12;

function createSessionId(): string {
  return `demo_${Math.random().toString(36).slice(2, 10)}`;
}

function createEmptyConversation(): StoredConversation {
  const sid = createSessionId();
  return {
    id: sid,
    sessionId: sid,
    sessionCheckpoint: null,
    title: "Nueva conversación",
    turns: [],
    updatedAt: Date.now(),
  };
}

function loadStoredConversations(): StoredConversation[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [createEmptyConversation()];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed) || parsed.length === 0) {
      return [createEmptyConversation()];
    }
    const valid = parsed.filter(
      (item): item is StoredConversation =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as StoredConversation).id === "string" &&
        typeof (item as StoredConversation).sessionId === "string" &&
        Array.isArray((item as StoredConversation).turns),
    );
    return valid.length > 0 ? valid.slice(0, MAX_CONVERSATIONS) : [createEmptyConversation()];
  } catch {
    return [createEmptyConversation()];
  }
}

function deriveTitle(message: string): string {
  const clean = message.trim().replace(/\s+/g, " ");
  if (clean.length <= 36) return clean;
  return `${clean.slice(0, 35)}…`;
}

export default function App() {
  const [activeTab, setActiveTab] = useState<"live" | "evals">("live");
  const [mobilePane, setMobilePane] = useState<"chat" | "inspector">("chat");

  const [conversations, setConversations] = useState<StoredConversation[]>(() =>
    loadStoredConversations(),
  );
  const [activeConvId, setActiveConvId] = useState<string>(
    () => conversations[0]?.id ?? "",
  );

  const [health, setHealth] = useState<HealthPayload | null>(null);
  const [catalog, setCatalog] = useState<IntentsPayload | null>(null);
  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(null);

  const [selectedTurnId, setSelectedTurnId] = useState<string | null>(null);
  const [simulateIndirect, setSimulateIndirect] = useState(false);

  const [loadingChat, setLoadingChat] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [runningEvals, setRunningEvals] = useState(false);
  const turnSeq = useRef(Date.now());

  const activeConv = useMemo(
    () => conversations.find((c) => c.id === activeConvId) ?? conversations[0],
    [conversations, activeConvId],
  );

  // Persist conversation threads + signed checkpoints across browser reloads
  useEffect(() => {
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(conversations.slice(0, MAX_CONVERSATIONS)),
      );
    } catch {
      // Ignore storage quota errors cleanly
    }
  }, [conversations]);

  useEffect(() => {
    void Promise.all([
      fetchHealth().then(setHealth).catch(() => null),
      fetchIntents().then(setCatalog).catch(() => null),
      fetchLatestEvals().then(setBenchmark).catch(() => null),
    ]);
  }, []);

  const nextTurnId = (prefix: "u" | "a") => {
    turnSeq.current += 1;
    return `${prefix}_${turnSeq.current}`;
  };

  const turns = activeConv.turns;

  const latestAssistantTurn = useMemo(
    () => [...turns].reverse().find((t) => t.role === "assistant" && t.response) ?? null,
    [turns],
  );

  const selectedTurn = useMemo(() => {
    if (selectedTurnId) {
      const explicit = turns.find((t) => t.id === selectedTurnId && t.response);
      if (explicit) return explicit;
    }
    return latestAssistantTurn;
  }, [turns, selectedTurnId, latestAssistantTurn]);

  const selectedResponse: ChatResponse | null = selectedTurn?.response ?? null;

  const conversationSummaries: ConversationSummary[] = useMemo(
    () =>
      conversations.map((c) => ({
        id: c.id,
        title: c.title,
        turnCount: c.turns.length,
        updatedAt: c.updatedAt,
      })),
    [conversations],
  );

  const handleSend = async (message: string, forceIndirect?: boolean) => {
    setChatError(null);
    const targetConvId = activeConv.id;
    const targetSessionId = activeConv.sessionId;
    const targetCheckpoint = activeConv.sessionCheckpoint;
    const userTurnId = nextTurnId("u");

    setConversations((prev) =>
      prev.map((c) =>
        c.id === targetConvId
          ? {
              ...c,
              title: c.turns.length === 0 ? deriveTitle(message) : c.title,
              turns: [...c.turns, { id: userTurnId, role: "user", text: message }],
              updatedAt: Date.now(),
            }
          : c,
      ),
    );
    setLoadingChat(true);

    try {
      const resp = await sendChatMessage({
        session_id: targetSessionId,
        message,
        simulate_indirect_injection: forceIndirect ?? simulateIndirect,
        session_checkpoint: targetCheckpoint,
      });
      const botTurnId = nextTurnId("a");
      setConversations((prev) =>
        prev.map((c) =>
          c.id === targetConvId
            ? {
                ...c,
                sessionCheckpoint: resp.session_checkpoint ?? c.sessionCheckpoint,
                turns: [
                  ...c.turns,
                  { id: botTurnId, role: "assistant", text: resp.reply, response: resp },
                ],
                updatedAt: Date.now(),
              }
            : c,
        ),
      );
      setSelectedTurnId(botTurnId);
    } catch (err) {
      setChatError(
        err instanceof Error ? err.message : "No se pudo completar la consulta.",
      );
    } finally {
      setLoadingChat(false);
    }
  };

  const handleNewConversation = () => {
    // If current conversation is already empty, simply reset focus cleanly.
    if (activeConv.turns.length === 0) {
      setActiveTab("live");
      setMobilePane("chat");
      setChatError(null);
      return;
    }
    const fresh = createEmptyConversation();
    setConversations((prev) => [fresh, ...prev].slice(0, MAX_CONVERSATIONS));
    setActiveConvId(fresh.id);
    setSelectedTurnId(null);
    setChatError(null);
    setActiveTab("live");
    setMobilePane("chat");
  };

  const handleSelectConversation = (id: string) => {
    setActiveConvId(id);
    setSelectedTurnId(null);
    setChatError(null);
    setActiveTab("live");
    setMobilePane("chat");
  };

  const handleDeleteConversation = (id: string) => {
    const target = conversations.find((c) => c.id === id);
    if (target) {
      void resetSession(target.sessionId).catch(() => null);
    }
    setConversations((prev) => {
      const remaining = prev.filter((c) => c.id !== id);
      if (remaining.length === 0) {
        const fresh = createEmptyConversation();
        setActiveConvId(fresh.id);
        return [fresh];
      }
      if (id === activeConvId) {
        setActiveConvId(remaining[0].id);
      }
      return remaining;
    });
    setSelectedTurnId(null);
    setChatError(null);
  };

  const handleRunEvals = async () => {
    setRunningEvals(true);
    try {
      const updated = await runEvalsLive();
      setBenchmark(updated);
    } finally {
      setRunningEvals(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#F6F8FB] text-[#0B1220]">
      <TopBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        health={health}
        latestQuota={latestAssistantTurn?.response?.quota ?? null}
        evalTotal={benchmark?.total_cases ?? null}
        conversations={conversationSummaries}
        activeConversationId={activeConv.id}
        onNewConversation={handleNewConversation}
        onSelectConversation={handleSelectConversation}
        onDeleteConversation={handleDeleteConversation}
        busy={loadingChat}
      />

      {activeTab === "live" ? (
        <div className="mx-auto flex w-full max-w-[1440px] flex-1 flex-col lg:h-[calc(100vh-57px)] lg:overflow-hidden">
          {/* Mobile pane toggle + New Conversation button */}
          <div className="flex items-center justify-between gap-2 border-b border-[#E2E8F0] bg-white px-4 py-2 lg:hidden">
            <div className="grid flex-1 grid-cols-2 gap-1 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-1">
              <button
                type="button"
                onClick={() => setMobilePane("chat")}
                className={`min-h-[38px] cursor-pointer rounded-md text-xs font-medium ${
                  mobilePane === "chat"
                    ? "bg-white text-[#0F172A] shadow-xs ring-1 ring-[#CBD5E1]"
                    : "text-[#475569]"
                }`}
              >
                Canal cliente
              </button>
              <button
                type="button"
                onClick={() => setMobilePane("inspector")}
                className={`min-h-[38px] cursor-pointer rounded-md text-xs font-medium ${
                  mobilePane === "inspector"
                    ? "bg-white text-[#0F172A] shadow-xs ring-1 ring-[#CBD5E1]"
                    : "text-[#475569]"
                }`}
              >
                Radiografía
                {selectedResponse
                  ? ` (${selectedResponse.total_latency_ms.toFixed(0)}ms)`
                  : ""}
              </button>
            </div>
            <button
              type="button"
              onClick={handleNewConversation}
              disabled={loadingChat}
              className="inline-flex min-h-[40px] cursor-pointer items-center gap-1 rounded-md bg-[#0F172A] px-2.5 text-xs font-medium text-white disabled:opacity-50"
              title="Iniciar nueva conversación"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nueva</span>
            </button>
          </div>

          <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)]">
            <div
              className={`min-h-0 flex-col border-[#E2E8F0] lg:flex lg:border-r ${
                mobilePane === "chat" ? "flex" : "hidden"
              }`}
            >
              <QuickScenarios
                quickScenarios={catalog?.quick_scenarios ?? []}
                intents={catalog?.intents ?? []}
                simulateIndirect={simulateIndirect}
                onToggleIndirect={setSimulateIndirect}
                onSelectMessage={handleSend}
                disabled={loadingChat}
              />
              <ChatPane
                turns={turns}
                latestResponse={latestAssistantTurn?.response ?? null}
                demoCustomer={catalog?.demo_customer ?? null}
                evalSummary={
                  benchmark
                    ? { passed: benchmark.passed_cases, total: benchmark.total_cases }
                    : null
                }
                intentCount={catalog?.intents.length ?? 11}
                loading={loadingChat}
                error={chatError}
                onSend={handleSend}
                onSelectTurn={(resp) => {
                  const found = turns.find((t) => t.response === resp);
                  if (found) setSelectedTurnId(found.id);
                }}
                selectedResponseId={selectedTurn?.id ?? null}
              />
            </div>

            <div
              className={`min-h-0 flex-col lg:flex ${
                mobilePane === "inspector" ? "flex" : "hidden"
              }`}
            >
              <InspectorPane response={selectedResponse} />
            </div>
          </div>
        </div>
      ) : (
        <EvalDashboard
          benchmark={benchmark}
          running={runningEvals}
          onRunEvals={handleRunEvals}
        />
      )}
    </div>
  );
}
