"use client";

import { ArrowRight, ChevronRight, LoaderCircle, Play } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useResource } from "@/hooks/use-resource";
import { terminal, useAnalysis } from "@/hooks/use-analysis";
import { getScenarios } from "@/lib/api";
import { label, scenarioInfo, seconds, shortRevision } from "@/lib/display";
import type { Analysis, EvaluationMode, Stage } from "@/lib/types";
import { Notice, PageHeader } from "@/components/ui";
import { Results } from "./results";
import { DecisionPanel, ExecutionSummary } from "./summary";

const workflow: { key: Stage; text: string }[] = [
  { key: "context", text: "Read code changes" }, { key: "planning", text: "Assess risks and plan tests" },
  { key: "generation", text: "Test generation" }, { key: "validation", text: "Test validation" },
  { key: "execution", text: "Run tests on both versions" }, { key: "investigation", text: "Failure investigation" },
  { key: "report", text: "Quality report" },
];

function Progress({ run }: { run?: Analysis }) {
  const [expanded, setExpanded] = useState(false);
  const completed = workflow.filter(({ key }) => run?.traces?.filter((visit) => visit.stage === key).at(-1)?.status === "completed").length;
  const elapsed = run?.traces?.reduce((sum, visit) => sum + visit.duration_ms, 0);
  return <aside className="panel workflow-panel" aria-labelledby="workflow-title">
    <div className="section-heading"><div><h2 id="workflow-title">Workflow</h2>
      <p>{!run ? "Ready to start" : run.status === "error" ? "Finished with diagnostics" : label(run.status)}</p></div></div>
    {run && terminal(run) && <button className="workflow-toggle" type="button" aria-expanded={expanded}
      aria-controls="workflow-stages" onClick={() => setExpanded(!expanded)}>
      {completed} of {workflow.length} stages completed {elapsed != null && " / " + seconds(elapsed / 1000)}
      <span>{expanded ? "Hide stages" : "Show stages"}</span>
    </button>}
    <ol id="workflow-stages" className="workflow-list">{workflow.map(({ key, text }) => {
      const visits = run?.traces?.filter((trace) => trace.stage === key) ?? [];
      const last = visits.at(-1);
      const active = run?.status === "running" && run.stage === key;
      const state = active ? "running" : last?.status ?? (run && terminal(run) ? (run.traces?.length ? "skipped" : "unrecorded") : "pending");
      const time = visits.length ? seconds(visits.reduce((sum, trace) => sum + trace.duration_ms, 0) / 1000) : null;
      return <li key={key} className={"workflow-step " + state} aria-current={active ? "step" : undefined}>
        <span className="step-dot" aria-hidden="true" />
        <div><p>{text}</p><small>{state === "error" ? "Failed" : state === "unrecorded" ? "Not recorded" : label(state)}</small></div>
        {time && <code>{time}</code>}
      </li>;
    })}</ol>
  </aside>;
}

export function AnalysisWorkspace({ initialScenario, initialRun, recordedMode }: {
  initialScenario: string; initialRun: string; recordedMode?: EvaluationMode;
}) {
  const scenarios = useResource(getScenarios);
  const result = useAnalysis(initialRun, recordedMode, initialScenario);
  const [selection, setSelection] = useState(initialScenario);
  const [accessCode, setAccessCode] = useState("");
  const requireAccessCode = process.env.NEXT_PUBLIC_TESTPILOT_REQUIRE_ACCESS_CODE === "true";
  const records = scenarios.data ?? [];
  const selected = records.find((item) => item.id === (selection || result.run?.scenario.id))
    ?? records[0];
  const current = result.run;
  const displayed = recordedMode ? current?.scenario : selected ?? current?.scenario;
  const currentContext = current?.scenario.id === displayed?.id ? current?.context : undefined;
  const provenance = current?.origin === "replay" || recordedMode === "replay" ? "Deterministic replay"
    : recordedMode ? "Recorded live analysis" : "Live analysis";
  const readOnly = !!recordedMode;
  const start = () => selected && void result.start(selected.id, accessCode || undefined);
  return <div className="analysis-page">
    <PageHeader title="Regression analysis" description="Run a payment check and see what changed, what the tests found and why the quality gate reached its decision."
      action={readOnly ? <Link href="/evaluation" className="button secondary">Back to evaluation</Link> : undefined} />
    <section className="panel analysis-controls" aria-label="Analysis settings">
      {readOnly ? <div className="target-field"><p className="field-label">Recorded scenario</p>
        <strong>{scenarioInfo(initialScenario).name}</strong></div> :
        <div className="target-field"><label htmlFor="analysis-target" className="field-label">Analysis target</label>
          <select id="analysis-target" value={selected?.id ?? ""} onChange={(event) => setSelection(event.target.value)} disabled={result.busy || !records.length}>
            {records.length ? records.map((item) => <option key={item.id} value={item.id}>{scenarioInfo(item.id).name}</option>)
              : <option value="">{scenarios.loading ? "Loading scenarios…" : "No scenarios available"}</option>}
          </select>
          {selected && <p className="target-description">{scenarioInfo(selected.id).description}</p>}
          {requireAccessCode && <>
            <label htmlFor="analysis-access-code" className="field-label">Demo access code</label>
            <input id="analysis-access-code" type="password" autoComplete="off" value={accessCode}
              disabled={result.busy} onChange={(event) => setAccessCode(event.target.value)} />
          </>}
        </div>}
      <dl className="target-meta"><div><dt>Repository</dt><dd>Payment API</dd></div>
        <div><dt>Reference <ChevronRight size={12} aria-hidden="true" /> candidate</dt>
          <dd><code title={currentContext?.base_revision ?? displayed?.reference}>{shortRevision(currentContext?.base_revision ?? displayed?.reference)}</code>
          <span aria-hidden="true"> → </span><code title={currentContext?.candidate_revision ?? displayed?.candidate}>{shortRevision(currentContext?.candidate_revision ?? displayed?.candidate)}</code></dd></div>
      </dl>
      {readOnly ? <span className="technical-label">{provenance}</span> :
        <button type="button" className="button primary"
          disabled={result.busy || !selected || (requireAccessCode && !accessCode)} onClick={start}>
          {result.busy ? <LoaderCircle className="run-spinner" size={15} aria-hidden="true" /> : <Play size={15} aria-hidden="true" />}{result.busy ? (result.submitting ? "Starting…" : "Analysis running") : "Run analysis"}
        </button>}
    </section>
    {!readOnly && scenarios.error && <Notice title="Scenarios unavailable" retry={scenarios.retry}>{scenarios.error}</Notice>}
    {result.submitError && <Notice title="Analysis could not start" retry={start}>{result.submitError}</Notice>}
    {result.error && <Notice title={current && !terminal(current) ? "Connection interrupted" : "Run unavailable"} retry={result.retry}>{result.error}</Notice>}
    {(current || result.runId) && <DecisionPanel run={current} runId={result.runId} gate={result.gate} provenance={provenance}
      error={result.error} gateError={result.gateError} retry={result.retry} />}
    {current && <ExecutionSummary run={current} gate={result.gate} />}
    <div className={"analysis-grid" + (current && terminal(current) ? " finished" : "")}>
      <Progress key={current?.run_id} run={current} />
      <div className="analysis-main" id="analysis-details">
        {current ? <Results key={current.run_id} run={current} gate={result.gate} /> :
          <section className="panel empty-workspace">
            <h2>{result.loading ? "Loading analysis…" : result.error ? "Analysis unavailable" : "Ready to analyse"}</h2>
            <p>{result.loading ? "Waiting for the stored run or the first workflow update." : result.error ? "Retry the request to access its execution evidence." : "Select a scenario and run an analysis to review risks, generated tests and execution evidence."}</p>
            {!result.loading && <Link href="/evaluation" className="text-action">Explore recorded evidence <ArrowRight size={15} aria-hidden="true" /></Link>}
          </section>}
      </div>
    </div>
  </div>;
}
