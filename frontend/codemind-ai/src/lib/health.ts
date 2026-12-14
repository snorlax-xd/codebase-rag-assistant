// Backend readiness from GET /health (CM-045), shown in the sidebar and the Chat status bar
// instead of fixed labels (CM-096, decision D2).

export type Health = {
  status: "ok" | "degraded";
  problems: string[];
  qdrant: { reachable: boolean; collection_exists: boolean };
  gemini: { key_configured: boolean; generation_model: string; embedding_model: string };
};

/** null while the first request is pending; `error` when the backend could not be reached. */
export type HealthState = { health: Health | null; error: string | null; checkedAt: number | null };

export type HealthSummary = {
  label: string;
  variant: "secondary" | "primary" | "tertiary"; // SystemIndicator colours: ok / pending / problem
  detail: string;
};

export function summarizeHealth(state: HealthState): HealthSummary {
  if (state.error) {
    return { label: "Backend offline", variant: "tertiary", detail: state.error };
  }
  if (!state.health) {
    return { label: "Checking backend...", variant: "primary", detail: "" };
  }
  if (state.health.status === "ok") {
    return { label: "Ready", variant: "secondary", detail: "Qdrant reachable, Gemini key configured." };
  }
  const problems = Array.isArray(state.health.problems) ? state.health.problems : [];
  return {
    label: "Degraded",
    variant: "tertiary",
    detail: problems.join(" ") || "The backend reported a problem.",
  };
}

/** Model names as the backend reports them; "" until /health has answered. */
export function modelNames(state: HealthState): { generation: string; embedding: string } {
  return {
    generation: state.health?.gemini?.generation_model ?? "",
    embedding: state.health?.gemini?.embedding_model ?? "",
  };
}
