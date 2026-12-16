import type {
  BenchmarkSummary,
  ChatResponse,
  HealthPayload,
  IntentsPayload,
} from "../types/api";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`HTTP ${res.status}: ${text.slice(0, 180)}`);
  }
  return (await res.json()) as T;
}

export function fetchHealth(): Promise<HealthPayload> {
  return requestJson<HealthPayload>("/api/health");
}

export function fetchIntents(): Promise<IntentsPayload> {
  return requestJson<IntentsPayload>("/api/intents");
}

export function sendChatMessage(params: {
  session_id: string;
  message: string;
  simulate_indirect_injection: boolean;
  session_checkpoint?: string | null;
}): Promise<ChatResponse> {
  return requestJson<ChatResponse>("/api/chat", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export function resetSession(sessionId: string): Promise<{ reset: boolean }> {
  return requestJson<{ reset: boolean }>(
    `/api/session/${encodeURIComponent(sessionId)}/reset`,
    { method: "POST" },
  );
}

export function fetchLatestEvals(): Promise<BenchmarkSummary> {
  return requestJson<BenchmarkSummary>("/api/evals/latest");
}

export function runEvalsLive(): Promise<BenchmarkSummary> {
  return requestJson<BenchmarkSummary>("/api/evals/run", {
    method: "POST",
  });
}
