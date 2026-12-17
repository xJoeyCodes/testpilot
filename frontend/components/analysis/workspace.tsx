"use client";

import { ArrowRight, ChevronRight, Play } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useResource } from "@/hooks/use-resource";
import { terminal, useAnalysis } from "@/hooks/use-analysis";
import { getScenarios } from "@/lib/api";
import { percent, scenarioInfo, seconds, shortRevision } from "@/lib/display";
import type { Analysis, EvaluationMode, Stage } from "@/lib/types";
import { Metric, Notice, PageHeader, Status } from "@/components/ui";
import { Results } from "./results";

const workflow: { key: Stage; text: string }[] = [
  { key: "context", text: "Repository context" }, { key: "planning", text: "Risk and test planning" },
  { key: "generation", text: "Test generation" }, { key: "validation", text: "Test validation" },
  { key: "execution", text: "Test execution" }, { key: "investigation", text: "Failure investigation" },
  { key: "report", text: "Quality report" },
];

function Progress({ run }: { run?: Analysis }) {
  return <aside className="panel workflow-panel" aria-labelledby="workflow-title">
    <div className="section-heading"><div><h2 id="workflow-title">Workflow</h2></div></div>
    <ol className="workflow-list">{workflow.map(({ key, text }) => {
      const visits = run?.traces?.filter((trace) => trace.stage === key) ?? [];
      const last = visits.at(-1);
      const active = run?.status === "running" && run.stage === key;
      const state = active ? "running" : last?.status ?? (run && terminal(run) ? (run.traces?.length ? "skipped" : "unrecorded") : "pending");
      const time = visits.length ? seconds(visits.reduce((sum, trace) => sum + trace.duration_ms, 0) / 1000) : null;
      return <li key={key} className={"workflow-step " + state} aria-current={active ? "step" : undefined}>
        <span className="step-dot" aria-hidden="true" />
        <div><p>{text}</p><small>{state === "error" ? "Failed" : state === "unrecorded" ? "Not recorded" : state[0].toUpperCase() + state.slice(1)}</small></div>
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
  const attempt = current?.attempts?.at(-1);
  const displayed = recordedMode ? current?.scenario : selected ?? current?.scenario;
  const currentContext = current?.scenario.id === displayed?.id ? current?.context : undefined;
  const provenance = current?.origin === "replay" || recordedMode === "replay" ? "Deterministic replay"
    : recordedMode ? "Recorded live analysis" : "Live analysis";
  const readOnly = !!recordedMode;
  const baseline = current?.baseline_candidate;
  const generated = attempt?.candidate;
  const start = () => selected && void result.start(selected.id, accessCode || undefined);
  const duration = [current?.baseline_reference, baseline,
    ...(current?.attempts ?? []).flatMap((entry) => [entry.reference, entry.candidate])]
    .filter((value) => value != null);
  return <>
    <PageHeader title="Regression analysis" description="Compare payment revisions and inspect the evidence behind a quality decision."
      action={readOnly ? <Link href="/evaluation" className="button secondary">Back to evaluation</Link> : undefined} />
    <section className="panel analysis-controls" aria-label="Analysis settings">
      {readOnly ? <div className="target-field"><p className="field-label">Recorded scenario</p>
        <strong>{scenarioInfo(initialScenario).name}</strong></div> :
        <div className="target-field"><label htmlFor="analysis-target" className="field-label">Analysis target</label>
          <select id="analysis-target" value={selected?.id ?? ""} onChange={(event) => setSelection(event.target.value)} disabled={result.busy || !records.length}>
            {records.length ? records.map((item) => <option key={item.id} value={item.id}>{scenarioInfo(item.id).name}</option>)
              : <option value="">{scenarios.loading ? "Loading scenarios…" : "No scenarios available"}</option>}
          </select>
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
          <Play size={15} aria-hidden="true" />{result.busy ? (result.submitting ? "Starting…" : "Analysis running") : "Run analysis"}
        </button>}
    </section>
    {!readOnly && scenarios.error && <div className="mt-4"><Notice title="Scenarios unavailable" retry={scenarios.retry}>{scenarios.error}</Notice></div>}
    {result.submitError && <div className="mt-4"><Notice title="Analysis could not start" retry={start}>{result.submitError}</Notice></div>}
    {result.error && <div className="mt-4"><Notice title={current && !terminal(current) ? "Connection interrupted" : "Run unavailable"} retry={result.retry}>{result.error}</Notice></div>}
    <dl aria-label="Execution summary" className="panel metrics analysis-metrics">
      <Metric name="Baseline tests" value={baseline?.total} detail="Candidate revision" />
      <Metric name="Generated tests" value={generated?.total} detail="Candidate revision" />
      <Metric name="Verified failures" value={result.gate?.verified_failures.length} detail="Quality gate evidence" />
      <Metric name="Execution duration" value={duration.length ? seconds(duration.reduce((sum, item) => sum + item.duration_seconds, 0)) : null} detail={generated?.coverage ? percent(generated.coverage.percent_covered) + " generated coverage" : "All recorded suites"} />
    </dl>
    <div className="analysis-grid">
      <Progress run={current} />
      <div className="analysis-main">
        {current || result.runId ? <section className="panel decision-panel" aria-labelledby="decision-title">
          <div className="section-heading">
            <div><h2 id="decision-title">Quality gate</h2><p><span>{current ? scenarioInfo(current.scenario.id).name + " · " : ""}{provenance}</span> <span aria-hidden="true">·</span> <code title={result.runId}>{result.runId?.slice(0, 8)}</code></p></div>
            <Status value={result.gate?.decision ?? current?.status ?? "queued"} text={result.gate?.decision} />
          </div>
          <div className="panel-body" aria-live="polite">
            {result.gate ? <>{result.gate.reasons.map((reason, index) => <p key={index}>{reason}</p>)}
              {!!result.gate.verified_failures.length && <ul className="gate-evidence">{result.gate.verified_failures.map((item) => <li key={item}><code>{item}</code></li>)}</ul>}</>
              : result.gateError ? <Notice title="Quality decision unavailable" retry={result.retry}>{result.gateError}</Notice>
              : result.error ? <p className="muted">Waiting to reconnect to the run.</p>
              : <p className="muted">{current && terminal(current) ? "Loading the backend decision…" : "The decision will appear after execution and reporting."}</p>}
          </div>
        </section> : null}
        {current ? <Results key={current.run_id} run={current} gate={result.gate} /> :
          <section className="panel empty-workspace">
            <h2>{result.loading ? "Loading analysis…" : result.error ? "Analysis unavailable" : "Ready to analyse"}</h2>
            <p>{result.loading ? "Waiting for the stored run or the first workflow update." : result.error ? "Retry the request to access its execution evidence." : "Select a scenario and run an analysis to review risks, generated tests and execution evidence."}</p>
            {!result.loading && <Link href="/evaluation" className="text-action">Explore recorded evidence <ArrowRight size={15} aria-hidden="true" /></Link>}
          </section>}
      </div>
    </div>
  </>;
}
