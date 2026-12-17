import type { Analysis, Evaluation, EvaluationMode, Gate, Scenario } from "./types";

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(status === 404 ? "This run or saved report is unavailable."
      : status === 403 ? "Enter a valid demo access code to run an analysis."
      : status === 422 ? "Select an available payment scenario."
      : "TestPilot could not reach the requested data. Check the backend and retry.");
  }
}

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api/testpilot/" + path, { cache: "no-store", ...init });
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export const getHealth = (signal?: AbortSignal) => api<{ status: string }>("health", { signal });
export const getScenarios = (signal?: AbortSignal) => api<Scenario[]>("scenarios", { signal });
export const startRun = (scenario_id: string, signal: AbortSignal, accessCode?: string) =>
  api<{ run_id: string; status: string }>("analyses", {
    method: "POST", signal, headers: accessCode ? { "X-TestPilot-Access-Code": accessCode } : undefined,
    body: JSON.stringify({ scenario_id }),
  });
export const getRun = (id: string, signal: AbortSignal) =>
  api<Analysis>("analyses/" + encodeURIComponent(id), { signal });
export const getGate = (id: string, signal: AbortSignal) =>
  api<Gate>("analyses/" + encodeURIComponent(id) + "/quality", { signal });
export const getEvaluations = (signal?: AbortSignal) => api<Evaluation[]>("evaluations", { signal });
export const getRecorded = (mode: EvaluationMode, scenario: string, signal: AbortSignal) =>
  api<{ run: Analysis; gate: Gate }>("evaluations/" + mode + "/" + encodeURIComponent(scenario), { signal });
