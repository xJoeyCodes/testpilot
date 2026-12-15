export type Stage = "queued" | "context" | "planning" | "generation" | "validation" | "execution" | "investigation" | "report";
export type RunStatus = "queued" | "running" | "completed" | "error";
export type Origin = "live" | "replay" | "unspecified";
export interface Scenario { id: string; target: string; reference: string; candidate: string }
export interface Reference { path: string; line: number }
export interface PlannedCase {
  test_name: string; regression_risk: string; severity: "low" | "medium" | "high" | "critical";
  missing_scenario: string; expected_behaviour: string; requirement_line: number; supporting_source: Reference;
}
export interface Coverage { percent_covered: number; covered_lines: number; total_lines: number }
export interface PaymentObservation {
  source: string; destination: string; currency: string; amount: string; key: string;
  status_code: number; payment_id: string | null; balance_before: string | null; balance_after: string | null;
}
export interface TestCase {
  name: string; class_name: string; status: "passed" | "failed" | "skipped" | "error";
  duration_seconds: number; message: string | null; detail: string | null; payments: PaymentObservation[];
}
export type ExecutionStatus = "passed" | "failed" | "collection_error" | "test_error" | "infrastructure_error" | "timeout" | "invalid_input" | "no_tests";
export interface Execution {
  status: ExecutionStatus; revision: string | null; duration_seconds: number; exit_code: number | null;
  docker_exit_code: number | null; total: number; passed: number; failed: number; skipped: number;
  errors: number; coverage: Coverage | null; tests: TestCase[]; stdout: string; stderr: string;
  collection_errors: string[]; infrastructure_errors: string[];
}
export interface Attempt {
  source: string; executable_source: string | null; validation_error: string | null;
  syntax_error: boolean; reference: Execution | null; candidate: Execution | null;
}
export interface Trace { stage: Stage; status: "completed" | "error"; duration_ms: number; errors: string[] }
export interface Analysis {
  run_id: string; scenario: Scenario; origin: Origin; stage: Stage; status: RunStatus;
  context: {
    base_revision: string; candidate_revision: string; requirements: { path: string } | null;
    diff: string; truncated: boolean;
    changed_files: { path: string; symbols: { kind: string; name: string; start_line: number }[] }[];
  } | null;
  plan: { change_summary: string; affected_functions: string[]; scenarios: PlannedCase[] } | null;
  attempts: Attempt[]; baseline_candidate: Execution | null; baseline_reference: Execution | null;
  investigation: {
    classification: string; summary: string; likely_root_cause: string; evidence_ids: string[];
    source_locations: Reference[]; corrective_action: string; uncertainty: string;
  } | null;
  traces: Trace[]; calls: { stage: Stage; status: string; model: string; latency_ms: number;
    input_tokens: number | null; output_tokens: number | null; total_tokens: number | null }[];
  errors: string[]; report: { outcome: string; reason: string; failing_tests: string[]; attempts: number } | null;
}
export interface Gate {
  run_id: string; scenario: string; origin: Origin; decision: "PASS" | "BLOCK" | "REVIEW";
  reasons: string[]; verified_failures: string[];
}
export interface Detection { detected: number; assessed: number; rate: number | null }
export type EvaluationMode = "live" | "replay";
export interface Evaluation {
  mode: EvaluationMode; scenario_count: number; baseline: Detection; combined: Detection;
  valid_generated_tests: number; invalid_generated_tests: number; false_positives_on_reference: number;
  generated_tests_unassessed: number; duration_seconds: number; model_tokens: Record<string, number | null>;
  scenarios: {
    scenario: string; run_id: string; baseline_detected: boolean; baseline_assessed: boolean;
    combined_detected: boolean; combined_assessed: boolean; duration_seconds: number; gate: Gate;
    execution: Record<string, Pick<Execution, "status" | "duration_seconds" | "coverage"> | null>;
  }[];
}
